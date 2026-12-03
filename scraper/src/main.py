# FlyRank A9 — The Polite Scraper
# Stages 1–3: fetch, discover, extract raw book records.

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

USER_AGENT = (
    "FlyRankInternshipA9/1.0 "
    "(+https://github.com/WisdomAnalyst/Politescrapper)"
)
TIMEOUT_SECONDS = 10
DELAY_SECONDS = 0.5
MAX_CATALOGUE_PAGES = 3
START_URL = "https://books.toscrape.com/catalogue/page-1.html"

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "cache"

_last_live_request = None  # monotonic time of the last real request


def fetch_html(url: str, cache_file: Path) -> str:
    global _last_live_request

    # Cache first: a saved page never leaves your computer.
    if cache_file.exists():
        print(f"CACHE HIT  {cache_file.relative_to(ROOT)}")
        return cache_file.read_text(encoding="utf-8")

    # Politeness: wait between live requests, not cached reads.
    if _last_live_request is not None:
        wait = DELAY_SECONDS - (time.monotonic() - _last_live_request)
        if wait > 0:
            time.sleep(wait)

    response = requests.get(
        url,
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT_SECONDS,
    )
    _last_live_request = time.monotonic()

    if response.status_code != 200:
        raise RuntimeError(f"Fetch failed: {url} returned {response.status_code}")

    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(response.text, encoding="utf-8")
    print(f"FETCH      {url}  ({len(response.text):,} chars)")
    return response.text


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


def collect_raw_records(books: list[tuple[str, str]]) -> list[dict]:
    records: list[dict] = []
    failed = 0

    for product_url, source_page in books:
        try:
            html = fetch_html(product_url, book_cache_file(product_url))
            records.append(extract_book(html, product_url, source_page))
        except (requests.RequestException, RuntimeError, ValueError) as exc:
            # One bad page is logged and skipped; the loop continues.
            failed += 1
            print(f"SKIP       {product_url}  ({exc})", file=sys.stderr)

    print(f"detail_pages={len(records)}")
    print(f"detail_failures={failed}")
    return records


# ---- Stage 4: normalize, validate, store -----------------------------------

from schema import build_record  # noqa: E402

OUTPUT_DIR = ROOT / "output"


def write_json(path: Path, data) -> None:
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def store_records(raw_records: list[dict]) -> None:
    valid: dict[str, dict] = {}   # keyed by product_url: the record's identity
    errors: list[dict] = []
    duplicates = 0

    for raw in raw_records:
        try:
            record = build_record(raw)
        except ValueError as exc:  # pydantic's ValidationError is a ValueError
            errors.append({
                "product_url": raw.get("product_url"),
                "reason": str(exc),
                "raw": raw,
            })
            continue

        if record["product_url"] in valid:
            duplicates += 1  # the same book counts once
            continue
        valid[record["product_url"]] = record

    books = sorted(valid.values(), key=lambda r: r["product_url"])

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    write_json(OUTPUT_DIR / "books.json", books)
    write_json(OUTPUT_DIR / "errors.json", errors)

    print(f"valid_records={len(books)}")
    print(f"invalid_records={len(errors)}")
    print(f"duplicate_records={duplicates}")


if __name__ == "__main__":
    try:
        books = discover_books(START_URL)
        raw_records = collect_raw_records(books)
        store_records(raw_records)
    except requests.RequestException as exc:
        print(f"Network error: {exc}", file=sys.stderr)
        sys.exit(1)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
