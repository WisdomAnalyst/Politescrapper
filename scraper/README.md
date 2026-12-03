# Polite Scraper (FlyRank A9)

## Target classification

- **Site:** books.toscrape.com (parent: toscrape.com)
- **Why this site:** toscrape.com describes itself as a sandbox built for
  practising web scraping. It is not a real bookstore.
- **Scope:** only the first 3 catalogue pages (page-1 to page-3) and the
  60 book detail pages linked from them. No other pages or domains.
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

## Known data quirks
- Most descriptions (58 of 60 in the sandbox) contain the opening sentence
  twice and end with "...more". The duplication is in the source HTML, so the
  scraper stores the text verbatim. Stage 4 removes only the trailing "...more"
  marker. Repeated sentences are never removed automatically.
- No book in the sandbox lacks a description paragraph, so the `null` path is
  covered by tests only, not by live data.
