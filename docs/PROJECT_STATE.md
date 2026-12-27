# Project State

Stage: v0.15.0 · Linux public quotes
punctum runs Python 3.14 in .venv. Public floors are written separately from item-level quote sheets. See README.md.

Last updated: 2026-12-27

## Summary

CS2 Arbitrage Toolkit is a local, read-only CS2 skin arbitrage research tool. The current application version in `app/main.py` is `0.15.0`.

The project resolves natural-language item queries into CSFloat search parameters, scans read-only CSFloat listings, enriches listings with CSQAQ reference prices, calculates full-fee opportunity math, labels local pattern/template matches, exports quote sheets, and can send selected context to GPT analysis.

The tool must not automate buying, selling, listing, Steam login, cookie use, trade offers, or any other marketplace action.

## Canonical Memory Files

- `AGENTS.md`: repo rules, safety boundaries, and Project Memory entrypoint.
- `docs/PROJECT_STATE.md`: current project state and component inventory.
- `docs/PROGRESS_LOG.md`: completed work and verification history.
- `docs/DECISIONS.md`: durable product and engineering decisions.
- `docs/NEXT_ACTIONS.md`: prioritized follow-up work.
- `docs/KNOWN_ISSUES.md`: known risks, limits, and local environment notes.
- `docs/ARCHITECTURE.md`: component map and data flow.
- `docs/AGENT_WORKFLOW.md`: operating guide for future agents.
- `docs/project_status.md`: legacy/copyable project snapshot; useful context, but not the canonical memory file.

## Main Entry Points

- Local API/UI: `uvicorn app.main:app --reload --host 0.0.0.0 --port 8787`
- UI route: `http://localhost:8787/ui`
- Health route: `GET /health`
- Quote sheet CLI: `python scripts/generate_quote_sheet.py --watchlist default --top 30 --format both --concurrency 1 --max-items 300`
- Quote sheet API: `POST /api/v1/report/quote`
- Desktop launcher: `launcher.py`
- EXE build script: `build_exe.ps1`
- OpenAPI schema: `openapi_action_schema.yaml`
- Desktop launcher waits up to 90 seconds for the local server to become ready and reuses an already-running healthy local server on the configured port.

## Current Capabilities

### Backend and UI

- FastAPI app in `app/main.py`.
- Static single-page UI in `app/static/index.html`.
- Conditional `X-Tool-Key` guard: enforced only when `APP_API_KEY` is configured to a non-default value.
- `/ui` supports manual search and an AI assistant panel.
- Manual rows and AI assistant rows are intentionally isolated unless the user explicitly imports or sends selected rows.

### Quote Sheet Mode

- Implementation: `app/quote_sheet.py`.
- CLI wrapper: `scripts/generate_quote_sheet.py`.
- Default watchlist: `data/watchlists/default.json`, backed by the programmatic full knife/glove universe in `app/market_universe.py`.
- Outputs: Markdown and JSON under `outputs/quote_sheets/`.
- Default watchlist settings: top 50, scan depth 2, minimum net profit CNY 1000, minimum ROI 3%, fixed-price scan by default.
- Current default watchlist expands to the full programmatic knife/glove universe, currently 2314 market names, plus special extra targets such as gem phases and tracked glove patterns.
- Quote sheet scans use bounded concurrency and CSFloat adapter-level request spacing/cooldown to avoid hammering the listings API.
- Default full-market quote scans should use `concurrency=1` and a batch budget such as `max_scan_items=300`; if CSFloat returns `429`, scanning should stop and wait.
- Add `--bids` only when the user explicitly asks for auction bid windows, because full-market bid scans roughly double live CSFloat calls.
- Watchlist loading refuses env-like paths and only accepts JSON watchlists.

### Market Data

- CSFloat adapter: `app/adapters/csfloat.py`; read-only listing search and listing normalization.
- CSQAQ adapter: `app/adapters/csqaq.py`; by-name pricing, goods/name lookup, optional cache refresh/lookup, and normalized reference fields.
- FX adapter: `app/adapters/fx.py`; USD/CNY from Yahoo Finance first, then open.er-api fallback.
- Brave Search adapter: `app/adapters/brave_search.py`; optional public research for GPT analysis with allowed-domain filtering and cache behavior.

### Calculation and Analysis

- Calculation core: `app/calc.py`.
- Models: `app/models.py`.
- Funding modes include balance, credit card, ACH, and custom.
- Exit math calculates paid USD, CNY cost, sale fee, net receive, net profit, ROI, breakeven, and profit/day.
- Bulk opportunity evaluation supports multiple exits such as BUFF listing, BUFF buy order, YouPin listing, and YouPin buy order.
- GPT analysis in `app/ai.py` runs local calculation before calling OpenAI.
- Agent chat in `app/agent.py` supports screenshot/text analysis, local tool routing, context follow-up, feedback, and a guarded Codex Bridge stub.

### Resolver and Pattern Data

- Natural-language resolver: `app/presets.py` and `app/search_resolver_ai.py`.
- Strong local rules run before OpenAI for high-confidence gem/phase queries.
- Broad names and nicknames use CSQAQ goods/name search rather than guessed default knives.
- Pattern/template database: `data/pattern_templates.json`.
- Pattern DB version in README/status: `0.2.0`.
- Offline bilingual CS2 item catalog (MIT, sourced from `ByMykel/CSGO-API`): `data/csgo_api_catalog.json` (2,246 EN/zh-CN skins, 24 Doppler/Gamma phase paint indexes, exact float bounds & legal wears), accessed read-only via `app/item_catalog.py` and refreshed via `scripts/sync_csgo_api_catalog.py`.
- Seeds outside explicitly listed tiers remain untracked; they are not automatically assigned `T3+`.

### Generated and Runtime Artifacts

- Quote sheet outputs belong under `outputs/quote_sheets/`.
- CSQAQ cache path defaults to `data/csqaq_prices_cache.json` when used.
- Agent feedback/rules default under `data/` unless `AGENT_DATA_DIR` overrides.
- `.env`, `.env.backup`, logs, keys, tokens, cookies, and private runtime data must not be read into memory docs or printed.

## Verification Inventory

Primary checks:

- `scripts/regression_check.py`
- `scripts/agent_regression_check.py`
- `scripts/quote_sheet_regression_check.py`
- `scripts/public_quotes_check.py`
- `scripts/item_catalog_check.py`

Useful metadata/schema check:

- `scripts/update_openapi_schema.py`

On punctum, Git and the native Python virtual environment at `.venv/bin/python` are available.
See `docs/PROGRESS_LOG.md` for the latest verification result.
