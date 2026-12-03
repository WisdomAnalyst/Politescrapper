# FlyRank A9 — The Polite Scraper
# Stages 1–5: fetch, discover, extract, validate, store, survive failures, report.

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from schema import build_record

USER_AGENT = (
    "FlyRankInternshipA9/1.0 "
    "(+https://github.com/WisdomAnalyst/Politescrapper)"
)
TIMEOUT_SECONDS = 10
DELAY_SECONDS = 0.5
RETRY_WAIT_SECONDS = 2
MAX_CATALOGUE_PAGES = 3
START_URL = "https://books.toscrape.com/catalogue/page-1.html"

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "cache"
OUTPUT_DIR = ROOT / "output"

_last_live_request = None  # monotonic time of the last real request
stats = {"live_requests": 0, "cache_hits": 0, "retries": 0}


class FetchError(Exception):
    """A page could not be fetched. `retryable` says whether trying again might help."""

    def __init__(self, url: str, reason: str, retryable: bool):
        super().__init__(f"{reason} for {url}")
        self.url = url
        self.retryable = retryable


def wait_politely() -> None:
    global _last_live_request
    if _last_live_request is not None:
        wait = DELAY_SECONDS - (time.monotonic() - _last_live_request)
        if wait > 0:
            time.sleep(wait)
    _last_live_request = time.monotonic()


def fetch_html(url: str, cache_file: Path) -> str:
    # Cache first: a saved page never leaves your computer.
    if cache_file.exists():
        stats["cache_hits"] += 1
        print(f"CACHE HIT  {cache_file.relative_to(ROOT)}")
        return cache_file.read_text(encoding="utf-8")

    last_error = None
    for attempt in (1, 2):  # one retry, and only for timeouts, connection errors, 5xx
        wait_politely()
        stats["live_requests"] += 1
        try:
            response = requests.get(
                url,
                headers={"User-Agent": USER_AGENT},
                timeout=TIMEOUT_SECONDS,
            )
        except requests.Timeout:
            last_error = FetchError(url, "timeout", retryable=True)
        except requests.RequestException as exc:
            last_error = FetchError(url, f"network error ({type(exc).__name__})", retryable=True)
        else:
            if response.status_code == 200:
                response.encoding = "utf-8"  # no charset in headers; requests would guess latin-1
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                cache_file.write_text(response.text, encoding="utf-8")
                print(f"FETCH      {url}  ({len(response.text):,} chars)")
                return response.text
            last_error = FetchError(
                url,
                f"HTTP {response.status_code}",
                retryable=response.status_code >= 500,
            )

        # 404 and 403 are never retried: asking again won't help.
        if not last_error.retryable or attempt == 2:
            raise last_error
        stats["retries"] += 1
        print(f"RETRY      {url}  ({last_error})")
        time.sleep(RETRY_WAIT_SECONDS)


def discover_books(start_url: str) -> list[tuple[str, str]]:
    """Return (book_url, source_page) pairs, deduplicated by book_url."""
    page_url = start_url
    found: list[tuple[str, str]] = []
    pages_visited = 0

    for page_number in range(1, MAX_CATALOGUE_PAGES + 1):
        cache_file = CACHE_DIR / f"catalogue-page-{page_number}.html"
        html = fetch_html(page_url, cache_file)
        pages_visited += 1

        soup = BeautifulSoup(html, "html.parser")
        for link in soup.select("article.product_pod h3 a"):
            href = link.get("href")
            if href:
                found.append((urljoin(page_url, href), page_url))

        next_link = soup.select_one("li.next a")
        if page_number == MAX_CATALOGUE_PAGES or next_link is None:
            break
        page_url = urljoin(page_url, next_link["href"])

    seen: set[str] = set()
    unique: list[tuple[str, str]] = []
    for book_url, source in found:
        if book_url not in seen:
            seen.add(book_url)
            unique.append((book_url, source))

    print(f"catalogue_pages={pages_visited}")
    print(f"discovered={len(found)}")
    print(f"unique_urls={len(unique)}")
    return unique


def text_or_none(soup_node) -> str | None:
    if soup_node is None:
        return None
    text = " ".join(soup_node.get_text(separator=" ").split())
    return text or None


def extract_book(html: str, product_url: str, source_page: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    # Aim at the product area, not the whole document.
    product = soup.select_one("div.product_main")
    if product is None:
        raise ValueError("no div.product_main on page")

    title = text_or_none(product.select_one("h1"))
    price_text = text_or_none(product.select_one("p.price_color"))
    availability_text = text_or_none(product.select_one("p.availability"))

    rating_node = product.select_one("p.star-rating")
    rating_text = None
    if rating_node is not None:
        classes = rating_node.get("class", [])
        # class="star-rating Three" -> "Three"
        rating_text = next((c for c in classes if c != "star-rating"), None)

    # The description paragraph sits right after #product_description.
    description = text_or_none(soup.select_one("#product_description ~ p"))

    return {
        "title": title,
        "product_url": product_url,
        "price_text": price_text,
        "availability_text": availability_text,
        "rating_text": rating_text,
        "description": description,
        "source_page": source_page,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def book_cache_file(product_url: str) -> Path:
    # https://.../a-light-in-the-attic_1000/index.html -> a-light-in-the-attic_1000
    slug = product_url.rstrip("/").split("/")[-2]
    return CACHE_DIR / "books" / f"{slug}.html"


def collect_raw_records(books: list[tuple[str, str]], failed_pages: list[dict]) -> list[dict]:
    records: list[dict] = []
    for product_url, source_page in books:
        try:
            html = fetch_html(product_url, book_cache_file(product_url))
            records.append(extract_book(html, product_url, source_page))
        except (FetchError, ValueError) as exc:
            # One bad page is logged and skipped; the loop continues.
            failed_pages.append({"url": product_url, "reason": str(exc)})
            print(f"SKIP       {product_url}  ({exc})", file=sys.stderr)

    print(f"detail_pages={len(records)}")
    print(f"detail_failures={len(failed_pages)}")
    return records


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def store_records(raw_records: list[dict], summary: dict) -> None:
    valid: dict[str, dict] = {}  # keyed by product_url: the record's identity
    errors: list[dict] = []
    duplicates = 0

    for raw in raw_records:
        try:
            record = build_record(raw)
        except ValueError as exc:  # pydantic's ValidationError is a ValueError
            errors.append({"product_url": raw.get("product_url"), "reason": str(exc), "raw": raw})
            continue

        if record["product_url"] in valid:
            duplicates += 1  # the same book counts once
            continue
        valid[record["product_url"]] = record

    books = sorted(valid.values(), key=lambda r: r["product_url"])
    write_json(OUTPUT_DIR / "books.json", books)
    write_json(OUTPUT_DIR / "errors.json", errors)

    summary["valid"] = len(books)
    summary["invalid"] = len(errors)
    summary["duplicates"] = duplicates
    print(f"valid_records={len(books)}")
    print(f"invalid_records={len(errors)}")
    print(f"duplicate_records={duplicates}")


def write_run_report(started_at: datetime, t0: float, summary: dict) -> None:
    report = {
        "started_at": started_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "duration_seconds": round(time.monotonic() - t0, 2),
        "discovered_urls": summary["discovered"],
        "live_requests": stats["live_requests"],
        "cache_hits": stats["cache_hits"],
        "retries": stats["retries"],
        "valid_records": summary["valid"],
        "invalid_records": summary["invalid"],
        "duplicate_records": summary["duplicates"],
        "failed_pages": len(summary["failed_pages"]),
        "failed_page_details": summary["failed_pages"],
    }
    write_json(OUTPUT_DIR / "run-report.json", report)
    print("report written: output/run-report.json")


def parse_args():
    parser = argparse.ArgumentParser(description="Polite Books to Scrape pipeline")
    parser.add_argument(
        "--add-url",
        action="append",
        default=[],
        help="extra book URL to include, for testing failures",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    started_at = datetime.now(timezone.utc)
    t0 = time.monotonic()
    summary = {"discovered": 0, "failed_pages": [], "valid": 0, "invalid": 0, "duplicates": 0}
    exit_code = 0

    try:
        books = discover_books(START_URL)
        summary["discovered"] = len(books)
        books += [(url, "--add-url") for url in args.add_url]
        raw_records = collect_raw_records(books, summary["failed_pages"])
        store_records(raw_records, summary)
    except (FetchError, requests.RequestException) as exc:
        # Catalogue failures are fatal: without the book list there is nothing to scrape.
        print(f"Run aborted: {exc}", file=sys.stderr)
        exit_code = 1
    finally:
        write_run_report(started_at, t0, summary)

    sys.exit(exit_code)
