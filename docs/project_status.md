# CS2 Arbitrage Toolkit v0.15.0 Status

Local, read-only CS2 skin arbitrage research tool.

This document is the current copyable project summary. It intentionally does not include `.env`, API keys, cookies, Steam credentials, or any secret values.

## Scope

The tool turns natural-language item queries into CSFloat-ready search parameters, scans read-only CSFloat listings, enriches rows with CSQAQ references, calculates full-fee opportunity math, exports headless quote sheets, and can send selected rows or context to GPT analysis.

It does not automate buying, selling, listing, Steam login, cookies, trade offers, or marketplace actions.

## Current Capabilities

1. Local FastAPI service
   - Entry point: `app.main:app`
   - UI: `/ui`
   - Health: `/health`
   - API key guard: `X-Tool-Key` is enforced only when `APP_API_KEY` is configured to a non-default value.

2. Frontend UI
   - File: `app/static/index.html`
   - Main views:
     - Manual search: natural-language resolve, candidate selection, CSFloat scan, 4-hour Bid scan, CSQAQ pricing, bulk calculation, sorting, row/Top N GPT analysis.
     - AI assistant: text/image input, context follow-up, screenshot extraction, scan result display, feedback, and explicit import into the manual list.
   - Manual-page rows and AI-page rows are intentionally isolated. Manual results do not become AI context unless a row is explicitly sent to AI analysis or imported by user action.

3. Market data
   - CSFloat: read-only listing search by market hash, listing type, sort, price, float, paint index, paint seed; normalizes price, float, seed, index, phase, fade, seller trades, images, URL, and auction fields.
   - CSQAQ: by-market-hash pricing, memory cache, optional full goods cache, cache lookup, name-library search through `info/get_good_id`, and suggest fallback.
   - FX: USD/CNY cache with Yahoo Finance first and open.er-api fallback.
   - Brave Search: optional public research for GPT analysis with domain allowlist and cache.

4. Calculation
   - Funding modes: `balance`, `credit_card`, `ach`, `custom`.
   - Calculates paid USD, CNY cost, sale fee, net receive, net profit, ROI, breakeven price, and profit/day.
   - Evaluates multiple exits: BUFF listing, BUFF buy order, YouPin listing, YouPin buy order.
   - Bulk calculation is wired into the UI.
   - 4-hour ending Bid calculation compares the bid price against the same exit model instead of mixing bid/list prices as a fake ROI.

5. Quote Sheet Mode
   - Script: `scripts/generate_quote_sheet.py`
   - API: `POST /api/v1/report/quote`
   - Default watchlist: `data/watchlists/default.json`
   - Outputs: Markdown and JSON under `outputs/quote_sheets/`
   - Fixed-price ROI uses listing price. Auction ROI uses next/current bid price and records `price_source=auction_bid`.
   - Missing CSQAQ/export references fail closed as manual-review or label-only rows.

6. Natural-language resolver
   - Local hard rules run before OpenAI for high-confidence gem/phase queries.
   - `绿爪` -> Karambit Gamma Doppler Emerald, `paint_index=568`, phase `Emerald`.
   - `红爪` -> Karambit Doppler Ruby, `paint_index=415`, phase `Ruby`.
   - `蓝爪` -> Karambit Doppler Sapphire, `paint_index=416`, phase `Sapphire`.
   - `p1/p2/p3/p4` are normal Doppler phases unless `伽马/Gamma` is present, then they become Gamma Doppler phases.
   - Broad skin or nickname queries such as `紫外狂潮` use CSQAQ item name search instead of guessing default knives.
   - The AI resolver uses the same local rules and CSQAQ fallback when OpenAI is unavailable.

7. Pattern/template database
   - File: `data/pattern_templates.json`
   - Version: `0.2.0`
   - Updated: `2026-07-01`
   - Current scale: 5 rules, 630 listed seeds.
   - Rules:
     - Butterfly Knife gem reference patterns
     - M9 Bayonet gem reference patterns
     - Karambit gem reference patterns
     - Sport Gloves Nocts tracked patterns
     - Crimson Kimono guide tiers
   - Seeds outside listed tiers are untracked. They are not automatically labeled `T3+`.
   - Premium labels:
     - `<= 20%`: instant alert / large underpricing
     - `<= 50%`: watch alert
     - Higher: label only

8. AI/GPT analysis
   - `/api/v1/ai/analyze` runs local calculation first, then passes listing, calculation, and optional public research to OpenAI.
   - `/api/v1/agent/chat` supports screenshot extraction, query resolving, scanning, CSQAQ enrichment, sorting, summary, context follow-ups, and feedback.
   - Codex Bridge is a guarded stub. It is intentionally not an active automation bridge.

9. Desktop EXE
   - Build script: `build_exe.ps1`
   - Output: `dist/CS2ArbitrageToolkit.exe`
   - Current build size: about 55.8 MB.
   - The app should be run from the project folder or with `.env` next to the exe if API-backed features are needed.

## API Schema

`openapi_action_schema.yaml` is generated from the current FastAPI app by:

```powershell
wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit .venv/bin/python scripts/update_openapi_schema.py
```

Current schema status:

- Version: `0.15.0`
- Paths: 24
- Includes quote sheet, pattern, CSQAQ cache/status/name search, agent chat/feedback, AI resolver, CSFloat, FX, and calculation endpoints.

The schema generation script sets `CS2_SKIP_DOTENV=1`, so it does not need to load `.env` just to export endpoint metadata.

## Verification

Current automated checks:

```powershell
wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit .venv/bin/python scripts/regression_check.py
wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit .venv/bin/python scripts/agent_regression_check.py
wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit .venv/bin/python scripts/quote_sheet_regression_check.py
```

Covered by regression:

- Manual and AI page state isolation markers.
- Gem and phase resolver behavior for green/red/blue/P1-P4 queries.
- AI resolver local-rule and CSQAQ-library fallback consistency.
- Pattern database rule behavior, including untracked table-out seeds.
- Quote sheet fixed-price calculation, auction-bid calculation, fail-closed missing reference handling, and clean Markdown/JSON output.
- OpenAPI schema version and key endpoint coverage.
- Agent context follow-up, credit-card repricing, broad scan routing, and feedback learning.

Last verified results:

- `scripts/regression_check.py`: passed.
- `scripts/agent_regression_check.py`: passed.
- `scripts/quote_sheet_regression_check.py`: passed.
- Temporary `/ui` launch: HTTP 200.
- `绿爪` resolver and AI resolver: `paint_index=568`, phase `Emerald`.

## Known Intentional Limits

- The tool is read-only and will not perform marketplace actions.
- Codex Bridge is not active; it is kept disabled until a safe bridge design exists.
- CSQAQ full-cache endpoints may require account permission or IP whitelist. Direct by-name and name-library lookup are the safer default path.
- Gem classes often need phase/template-aware reference pricing; generic Doppler/Gamma bottom prices should not be treated as reliable exit references.
- Keep `.env`, `.env.backup`, logs, and any secrets out of external prompts or uploads.
