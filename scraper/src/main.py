# Stage 1: fetch once, cache once.

import sys
from pathlib import Path

import requests

USER_AGENT = (
    "FlyRankInternshipA9/1.0 "
    "(+https://github.com/WisdomAnalyst/Politescrapper)"
)
TIMEOUT_SECONDS = 10

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "cache"

CATALOGUE_URL = "https://books.toscrape.com/catalogue/page-1.html"
CACHE_FILE = CACHE_DIR / "catalogue-page-1.html"


def fetch_catalogue_page(url: str, cache_file: Path) -> str:
    # Cache first: if we already have the page, never ask the site again.
    if cache_file.exists():
        html = cache_file.read_text(encoding="utf-8")
        print(f"CACHE HIT  {cache_file.name}  ({len(html):,} chars)")
        return html

    # Live request: identified, time-limited.
    response = requests.get(
        url,
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT_SECONDS,
    )

    # Only 200 counts as a page. Anything else is a failed fetch.
    if response.status_code != 200:
        raise RuntimeError(f"Fetch failed: {url} returned {response.status_code}")

    html = response.text
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(html, encoding="utf-8")
    print(f"FETCH      {url}  ({len(html):,} chars saved)")
    return html


if __name__ == "__main__":
    try:
        fetch_catalogue_page(CATALOGUE_URL, CACHE_FILE)
    except requests.RequestException as exc:
        print(f"Network error: {exc}", file=sys.stderr)
        sys.exit(1)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)