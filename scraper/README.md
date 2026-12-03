# Polite Scraper (FlyRank A9)

A small, polite pipeline that downloads the first three catalogue pages of
Books to Scrape, visits all 60 book pages, validates each record against a
schema, and writes `books.json` plus a run report.

## Target classification

- **Site:** books.toscrape.com (parent: toscrape.com)
- **Why this site:** toscrape.com describes its Books sandbox as: "A fictional
  bookstore that desperately wants to be scraped. It's a safe place for
  beginners learning web scraping and for developers validating their scraping
  technologies as well." It is not a real bookstore.
- **Scope:** only the first 3 catalogue pages (page-1 to page-3) and the
  60 book detail pages linked from them. Nothing else on books.toscrape.com.
  The site lists 1000 items at 20 per page, so the 3-page limit is what keeps
  the scope at 60 books.
- **Data collected:** title, product URL, price, availability text, star
  rating, description, and provenance (source page, fetch timestamp).
  No personal data, accounts, or logins.
- **robots.txt check:** requested `https://books.toscrape.com/robots.txt`
  once on 2026-12-03 with an identifying user-agent.
  Result: `HTTP/1.1 404 Not Found` (nginx/1.21.6). No robots file found.
  A missing file is not permission; permission rests on the site's
  statement that it is a practice sandbox.
- **Why this is appropriate:** the site exists for this purpose, the scope
  is small and fixed, and requests will be identified, slow, and cached.

I will not reuse this code on another site without checking its rules and terms first.

## Run it

Python 3.10+ required.

```bash
python -m pip install -r scraper/requirements.txt
python scraper/src/main.py
```

Outputs are written to `scraper/output/`:
`books.json` (valid records), `errors.json` (rejected records with reasons),
and `run-report.json` (counts for the run).

On the first run the scraper fetches about 63 pages, spaced 0.5 seconds
apart, so expect roughly 35 seconds. Later runs read from `scraper/cache/`.

## Record schema

Each raw record from the detail page has eight fields:
`title`, `product_url`, `price_text`, `availability_text`, `rating_text`,
`description`, `source_page`, `fetched_at`.

Each validated record in `books.json` adds `price_gbp` (a float) and keeps the
raw `price_text` beside it. Validation lives in `scraper/src/schema.py`
(Pydantic).

| Field | Type | Required | Notes |
|---|---|---|---|
| `title` | string | yes | non-empty |
| `product_url` | string | yes | absolute `https://`, used as identity |
| `price_text` | string | yes | raw, e.g. `£51.77` |
| `price_gbp` | float | yes | parsed from `price_text`, positive |
| `availability_text` | string | yes | non-empty |
| `rating_text` | enum | yes | One, Two, Three, Four, or Five |
| `description` | string or null | no | verbatim; trailing `...more` removed |
| `source_page` | string | yes | absolute `https://` catalogue page the book was found on |
| `fetched_at` | string | yes | UTC timestamp, ISO 8601 |

## Politeness rules

- **Identifying user-agent:** `FlyRankInternshipA9/1.0 (+https://github.com/WisdomAnalyst/Politescrapper)`
- **Timeout:** 10 seconds on every request.
- **Delay:** at least 0.5 seconds between live requests. Cached reads are not delayed.
- **Status check:** only HTTP 200 counts as a page.
- **Cache first:** pages are saved in `scraper/cache/` and read from there on later runs.

## Retry rules

- One retry, after 2 seconds, for timeouts, connection errors, and HTTP 5xx.
- 404 and 403 are never retried.
- A failed book page is logged, skipped, and recorded in `run-report.json`.
  The run continues.
- If the catalogue pages fail, the run stops, because there is no book list
  to work from. The report is still written.

## Known data quirks

- Most descriptions (58 of 60) contain the opening sentence twice and end with
  "...more". The duplication is in the source HTML, so the scraper keeps the
  text verbatim. Stage 4 removes only the trailing "...more" marker. Repeated
  sentences are never removed automatically.
- No book in the sandbox lacks a description paragraph, so the `null` path is
  covered by tests only, not by live data.

## Known limitations

- `fetched_at` is set during extraction, not when the page was downloaded.
  Cache hits also run extraction, so the timestamp changes on every run.
  `books.json` is therefore not byte-identical across reruns, although the
  record count stays at 60.
- The retry path (timeouts and 5xx) has not been exercised against the live
  site. Testing it would mean hammering a server, so it is left untested.
- On a normal run `live_requests` is 0. That means every page came from
  `cache/`, not that nothing was fetched. A clean clone shows the real count.
- `--add-url` is a testing aid. Its `source_page` is the first catalogue page,
  not the page where the URL was found.

## Sample run report

A clean run from the cache (`output/run-report.json`):

```json
{
  "started_at": "2026-12-03T14:18:42Z",
  "duration_seconds": 0.63,
  "discovered_urls": 60,
  "live_requests": 0,
  "cache_hits": 63,
  "retries": 0,
  "valid_records": 60,
  "invalid_records": 0,
  "duplicate_records": 0,
  "failed_pages": 0,
  "failed_page_details": []
}
```

## Why no browser

Every field this scraper needs is already in the HTML the server returns. A
headless browser would add install size, memory, and time without adding data.
The stretch goal compares the two costs on `quotes.toscrape.com/js`, where the
quotes are not in the initial HTML.

## Ethics

Use an official API when one exists. Never bypass logins, paywalls, or blocks.
Collect only the fields you need, and check a site's rules before reusing this
code anywhere else.