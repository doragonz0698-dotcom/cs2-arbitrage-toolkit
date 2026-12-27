# Progress Log

## 2026-12-27 - Offline bilingual ByMykel/CSGO-API item catalog (Tier A OSS pilot)

Added read-only, credential-free ByMykel/CSGO-API (MIT) static catalog integration: `scripts/sync_csgo_api_catalog.py`, `app/item_catalog.py`, `scripts/item_catalog_check.py`, and cached bilingual dataset `data/csgo_api_catalog.json` (2,246 EN/zh-CN CS2 skins, 927 KB). Benchmark against local hardcoded `app/presets.py` and `app/market_universe.py`: expands Doppler/Gamma `paint_index -> phase` map from 12 to 24 (+100%, covering 617–619, 852–855, 1119–1123), expands bilingual skin coverage to 2,246 skins (94 gloves, 696 knives, 1,456 guns/equipment vs 8 gloves / 15 knives / 0 guns in `presets.py`), provides exact game-file `min_float`/`max_float` and legal wear checks, and identifies 316 phantom non-existent knife/glove entries (13.86%) plus 200 missing real wear pairs in `market_universe.py` without mutating existing engine behavior. All four existing regression checks and `scripts/item_catalog_check.py` passed.

## 2026-12-26 - Linux public quotes, retention and timer activation

Added scripts/public_quotes.py with Brotli support and bounded snapshot retention (--keep-last 120, keeping paired JSON/MD files). Native pip check, all three offline regressions and scripts/public_quotes_check.py passed. Skinport returned 38,130+ records, 3/3 default floors and Yahoo FX. Enabled cs2-public-quotes.timer (every 6 hours) on punctum and verified a systemd user oneshot run (Result=success, ExecMainStatus=0). The existing engine processed 50 fixed-price Nocts rows from 2026-08-23 with archived FX and reference prices. The isolated authenticated CLI exited 2 without credentials. No live CSFloat or CSQAQ validation.

## 2026-08-23 - Live Gem Tracked Template Scan

Status: complete.

Work completed:

- Ran a paginated read-only CSFloat fixed-price scan for local gem template scope: Butterfly Knife, M9 Bayonet, and Karambit Ruby/Sapphire/Emerald across Factory New and Minimal Wear.
- Generated `outputs/quote_sheets/2026-08-23_gem_tracked_templates.json` and `outputs/quote_sheets/2026-08-23_gem_tracked_templates.md`.
- Filtered live listings against the local gem template rules in `data/pattern_templates.json`.

Verification:

- Passed: completed 18/18 gem combinations with 35 read-only CSFloat requests, 406 raw listing rows seen, and 51 tracked template listings found.
- Result coverage by phase: Ruby 16, Sapphire 11, Emerald 24. Coverage by knife: Butterfly Knife 19, M9 Bayonet 15, Karambit 17.
- Black Pearl 417 was not included because it is not tracked by the current local gem template rules.
- No CSFloat rate limit was hit, and no `.env`, `.env.backup`, API keys, tokens, cookies, or private logs were opened or printed.

## 2026-08-23 - Live Nocts Tracked Pattern Scan

Status: complete.

Work completed:

- Ran a targeted read-only quote sheet scan for Sport Gloves Nocts across FN/MW/FT/WW/BS fixed-price listings.
- Generated `outputs/quote_sheets/2026-08-23_nocts_tracked_2026-08-23.json` and `outputs/quote_sheets/2026-08-23_nocts_tracked_2026-08-23.md`.
- Checked returned listings against `data/pattern_templates.json` Nocts tracked pattern seeds.
- Followed up with a Minimal Wear-only scan and a seed-by-seed Nocts MW fixed-price probe across all unique tracked Nocts seeds.
- Generated `outputs/quote_sheets/2026-08-23_nocts_mw_only_2026-08-23.json`, `outputs/quote_sheets/2026-08-23_nocts_mw_only_2026-08-23.md`, and `outputs/quote_sheets/2026-08-23_nocts_mw_seed_probe.json`.

Verification:

- Passed: live scan completed with 5 planned items, 5 resolved candidates, 214 scanned listings, 5/5 CSQAQ reference hits, 12 returned rows, and 0 missing-data rows.
- Found 4 tracked Nocts fixed-price listings in the returned rows, all Battle-Scarred and all negative ROI under current generic exit references.
- Passed: Minimal Wear-only quote sheet scanned 50 listings with 0 tracked rows in the lowest-price window.
- Passed: seed-by-seed Nocts MW probe searched 72/72 unique tracked seeds and found 36 tracked Minimal Wear fixed-price listings; no CSFloat rate limit was hit.
- No `.env`, `.env.backup`, API keys, tokens, cookies, or private logs were opened or printed.

## 2026-07-02 - Full Scan Loading Fix

Status: complete.

Work completed:

- Stopped the running Toolkit/Python local processes after CSFloat rate limiting was observed, to avoid additional live requests.
- Added CSFloat adapter request spacing, `429` and Cloudflare `1015` cooldown handling, and fail-fast behavior during cooldown.
- Changed default full-market quote scanning to `concurrency=1` and documented batched `--max-items` usage.
- Fixed AI quote-sheet display so generic rows without CSQAQ/export references are recorded as missing data instead of being shown as candidate listings with `CSQAQ -`.
- Added reference coverage counters (`reference_names`, `reference_hits`, `reference_missing`) to quote-sheet summaries and surfaced the coverage in the AI assistant response.
- Lowered the UI AI full-scan quote-sheet concurrency to reduce CSFloat 429 risk during large knife/glove sweeps.
- Restored local usability after the app was left with no server listening on port `8787`.
- Increased the desktop launcher's startup readiness wait from 20 seconds to 90 seconds because the packaged app can take longer to import its heavier quote/report dependencies.
- Made the desktop launcher reuse an already-running healthy local server instead of always trying to bind port `8787` again.
- Added bounded concurrency to the quote sheet engine so full knife/glove scans no longer scan thousands of market names strictly sequentially.
- Added CLI controls `--concurrency` and `--max-items` for tuning full-market scans.
- Updated the UI agent full-scan response to report planned market-name coverage and concurrency.
- Documented that full-market UI scans are still long-running single request/response operations and should eventually become a background job with progress.
- Closed the stale running desktop process, rebuilt `dist/CS2ArbitrageToolkit.exe`, refreshed `openapi_action_schema.yaml`, and cleaned PyInstaller temporary artifacts.

Verification:

- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python -m py_compile app/quote_sheet.py app/agent.py scripts/generate_quote_sheet.py`.
- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python scripts/quote_sheet_regression_check.py` -> `quote sheet regression ok`.
- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python scripts/agent_regression_check.py` -> `agent regression ok`.
- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python scripts/regression_check.py` -> `regression ok`.
- Passed: offline regression now covers Cloudflare 1015 detection as a CSFloat rate-limit stop condition.
- Passed: desktop exe rebuilt at `dist/CS2ArbitrageToolkit.exe`; stale port `8787` process was stopped before rebuilding.
- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python scripts/update_openapi_schema.py` -> `wrote openapi_action_schema.yaml version=0.15.0 paths=24`.
- Passed: local source server health check returned `200` and `/ui` returned `200` after restoring the server.
- Passed: CSQAQ direct local API smoke check returned references for 2/2 sample market names without exposing token contents.

## 2026-07-01 - Default Full Knife/Glove Market Scan

Status: complete.

Work completed:

- Added `app/market_universe.py` with a programmatic knife/glove market universe.
- Changed `data/watchlists/default.json` so `default` expands to the full knife/glove universe plus special extra targets instead of the previous 14-item curated list.
- Updated quote sheet defaults so full-market scans use fixed-price rows by default; auction bid windows are opt-in with `--bids`.
- Routed broad UI AI scan requests through the quote sheet engine instead of the old narrow `DEFAULT_SCAN_QUERIES` resolver path.
- Updated frontend version text to v0.15.
- Updated memory docs and README to document full-market default behavior and bid-scan cost.
- Rebuilt `dist/CS2ArbitrageToolkit.exe` after installing missing Windows build/runtime dependencies into the bundled Python runtime.

Verification:

- Passed: default watchlist expands to 2314 knife/glove market names.
- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python scripts/quote_sheet_regression_check.py` -> `quote sheet regression ok`.
- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python scripts/agent_regression_check.py` -> `agent regression ok`.
- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python scripts/regression_check.py` -> `regression ok`.

## 2026-07-01 - Live Default Watchlist Quote Scan

Status: complete.

Work completed:

- Ran the read-only default watchlist quote sheet scan with live CSFloat/CSQAQ data.
- Generated `outputs/quote_sheets/2026-07-01_default.json` and `outputs/quote_sheets/2026-07-01_default.md`.
- Filtered conclusions to A/B/WATCH opportunities and separated special-template LABEL_ONLY rows from the ranked opportunity list.
- Rechecked the default watchlist auction path after the report warning; `ending_soon` returned unavailable, and the fallback auction scan found no listings ending within the 4-hour bid window.

Verification:

- Passed: live quote scan completed with 14 items, 14 resolved candidates, 195 scanned listings, 30 returned rows, and 90 missing-data rows.
- Kept fixed-price rows separate from auction logic; the retained A/B/WATCH rows were all `buy_now` / `list_price`.
- Passed: auction fallback probe saw 11 auction rows after phase filtering, 0 within 4 hours; nearest ending auction was about 10.1 hours out.
- No `.env`, `.env.backup`, API keys, tokens, cookies, or private logs were opened or printed.

## 2026-07-01 - Live Quote Scan Env Clarification

Status: complete.

Work completed:

- Clarified in `AGENTS.md` and `docs/AGENT_WORKFLOW.md` that live quote scans should run without `CS2_SKIP_DOTENV=1` so CSFloat/CSQAQ credentials can be loaded by the app/script at runtime.
- Added a quote CLI preflight error when `CSFLOAT_API_KEY` is unavailable, preventing misleading `0 scanned / 0 opportunities` reports.
- Added the missing-key safe-mode failure mode to `docs/KNOWN_ISSUES.md`.

Verification:

- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python -m py_compile scripts/generate_quote_sheet.py`.
- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python scripts/quote_sheet_regression_check.py` -> `quote sheet regression ok`.

## 2026-07-01 - Quote Sheet CLI Runtime Env Loading

Status: complete.

Work completed:

- Updated `scripts/generate_quote_sheet.py` so the quote sheet CLI silently loads the project `.env` at runtime unless `CS2_SKIP_DOTENV=1` is set.
- Kept secret handling unchanged: `.env` contents are not printed, exported into docs, or included in generated quote sheets.

Verification:

- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python -m py_compile scripts/generate_quote_sheet.py`.
- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python scripts/quote_sheet_regression_check.py` -> `quote sheet regression ok`.

## 2026-07-01 - Project Memory System Initialization

Status: complete.

Work completed:

- Read existing `AGENTS.md`, `README.md`, `docs/project_status.md`, and public project structure while avoiding `.env`, `.env.backup`, logs, keys, tokens, cookies, and other secret material.
- Initialized standard memory files under `docs/`.
- Preserved the existing read-only marketplace boundary and quote sheet workflow rules in `AGENTS.md`.
- Added `CS2_SKIP_DOTENV=1` guidance for offline checks and metadata generation.

Verification:

- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python scripts/regression_check.py` -> `regression ok`.
- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python scripts/agent_regression_check.py` -> `agent regression ok`.
- Passed: `wsl --cd /mnt/d/Projects/cs2_arbitrage_toolkit env CS2_SKIP_DOTENV=1 .venv/bin/python scripts/quote_sheet_regression_check.py` -> `quote sheet regression ok`.
- Not available in this shell: Windows `python` resolves to the Microsoft Store placeholder; `git` command is not installed/available. WSL project venv was used instead.
- No `.env`, `.env.backup`, API keys, tokens, cookies, or private logs were read or printed during initialization.
