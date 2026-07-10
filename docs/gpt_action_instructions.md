# GPT Action Notes

Use the local API only for read-only research:

- Resolve item searches.
- For quote sheets, daily scans, and "what should I look at" requests, prefer `POST /api/v1/report/quote` with `watchlist=default` or explicit user items.
- For natural-language or nickname searches, call `/api/v1/csfloat/resolve-search` first. Use the returned market hash, paint index, phase filter, and candidate list instead of guessing names in the chat model.
- Scan CSFloat listings.
- Calculate full-fee opportunity math.
- Pull CSQAQ price references.
- Use `/api/v1/csqaq/goods/search` for broad item-name lookup when a query is a skin/nickname rather than a complete market hash.
- Run GPT analysis for selected rows.

Quote sheet rules:

- Treat `calculation`, `pattern`, `price_source`, and `bid` fields as authoritative.
- Fixed-price listing ROI uses `price_source=list_price`.
- Auction ROI uses `price_source=auction_bid`; never mix this with fixed listing floors.
- If CSQAQ/export reference data is missing, mark the row as manual review or label-only; do not invent A/B opportunities.

Never automate buying, selling, listing, Steam login, cookies, or trade offers.
