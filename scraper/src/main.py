# The Polite Scraper
# Stage 2: discover the book URLs across the first three catalogue pages.

import sys
import time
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

_last_live_request = None  # time of the last real request to the site


def fetch_html(url: str, cache_file: Path) -> str:
    global _last_live_request

    # Cache first: a saved page never leaves your computer.
    if cache_file.exists():
        print(f"CACHE HIT  {cache_file.name}")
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

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(response.text, encoding="utf-8")
    print(f"FETCH      {url}  ({len(response.text):,} chars)")
    return response.text


def discover_book_urls(start_url: str) -> tuple[int, list[str]]:
    page_url = start_url
    discovered: list[str] = []
    pages_visited = 0

    for page_number in range(1, MAX_CATALOGUE_PAGES + 1):
        cache_file = CACHE_DIR / f"catalogue-page-{page_number}.html"
        html = fetch_html(page_url, cache_file)
        pages_visited += 1

        soup = BeautifulSoup(html, "html.parser")

        # Each book on a catalogue page sits in an <article class="product_pod">.
        for link in soup.select("article.product_pod h3 a"):
            href = link.get("href")
            if href:
                # Relative links like "../a-light-in-the-attic_1000/index.html"
                # are resolved against the page they came from.
                discovered.append(urljoin(page_url, href))

        # Stop at the page limit, or when the site has no "next" link.
        next_link = soup.select_one("li.next a")
        if page_number == MAX_CATALOGUE_PAGES or next_link is None:
            break
        page_url = urljoin(page_url, next_link["href"])

    unique_urls = list(dict.fromkeys(discovered))  # dedupe, keep order
    print(f"catalogue_pages={pages_visited}")
    print(f"discovered={len(discovered)}")
    print(f"unique_urls={len(unique_urls)}")
    return pages_visited, unique_urls


if __name__ == "__main__":
    try:
        discover_book_urls(START_URL)
    except requests.RequestException as exc:
        print(f"Network error: {exc}", file=sys.stderr)
        sys.exit(1)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)