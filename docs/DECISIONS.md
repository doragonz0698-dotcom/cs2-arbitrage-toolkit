# Decisions

## 2026-12-26 · Separate public floors from listing economics

Use the public CLI on punctum when credentials are out of scope. Never feed aggregate floors into CSFloat listings as synthetic opportunities.

Last updated: 2026-12-26

## Durable Decisions

### D-001: The toolkit remains read-only

The project is a research and analysis tool only. It must not automate buying, selling, listing, Steam login, cookie use, trade offers, or other marketplace actions.

### D-002: Quote sheet mode is the preferred scanning workflow

For scanning, pricing, daily opportunities, quote sheets, or "should I take this listing" requests, use the headless quote sheet engine before UI work:

```bash
python scripts/generate_quote_sheet.py --watchlist default --top 50 --format both --concurrency 1 --max-items 300
```

The `default` watchlist expands to the full programmatic knife/glove universe. Use a narrower `--query` or custom watchlist only when the user gives a target. Full-market scans default to fixed-price rows; add `--bids` only when auction bid windows are explicitly requested.

### D-003: Fixed-price listings and auction bid windows stay separate

Fixed-price ROI uses listing price. Auction ROI uses the next/current bid price and records `price_source=auction_bid`. Do not compare auction rows against fixed listing floors as if they were the same entry price.

### D-004: Missing reference data fails closed

If CSQAQ/export reference data is missing, rows must be marked manual-review or label-only. Do not invent A/B opportunities or subjective price references.

### D-005: Local pattern labels are explicit only

`data/pattern_templates.json` labels only explicitly tracked seeds/rules. Seeds outside listed tiers remain untracked and must not be automatically treated as `T3+`.

### D-006: Local resolver rules run before AI

High-confidence gem/phase/nickname rules are resolved locally before OpenAI. Broad skin names should use CSQAQ goods/name lookup rather than guessed default knives.

### D-007: Codex Bridge remains disabled by default

The UI/backend boundary exists, but the bridge is intentionally guarded and inactive until a safe SDK/App Server design exists.

### D-008: Offline checks should skip dotenv loading

Use `CS2_SKIP_DOTENV=1` for checks and schema generation that do not need live API-backed behavior. This avoids reading `.env` for routine validation.

### D-009: OpenAPI schema must track the app version

`openapi_action_schema.yaml` should remain aligned with `app.main.VERSION` and the current FastAPI routes.

### D-010: CSFloat rate limits are a hard stop

If CSFloat returns `429 Too Many Requests` or Cloudflare `1015`, stop the current sweep and wait for cooldown instead of continuing through the full watchlist. Full-market scans should default to slow batched mode with `concurrency=1` and a bounded `max_scan_items` value.
