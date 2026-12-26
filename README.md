# CS2 Arbitrage Toolkit v0.15

## punctum · Linux
From this directory, run `python3 -m venv .venv` and `.venv/bin/python -m pip install -r requirements.txt`.
For a credential-free quote sheet, run `env -i PATH=/usr/bin:/bin CS2_SKIP_DOTENV=1 .venv/bin/python scripts/public_quotes.py`.
Repeat `--item "AK-47 | Redline (Field-Tested)"` with exact market names to customize.
Inspect timestamped Markdown/JSON under `outputs/public_quotes/`. The public Skinport floor and FX snapshot cannot establish CSFloat listing ROI or paint seed. Missing names return nonzero. Stop on rate limits.
For the existing item-level research workflow see Quote Sheet Mode below.

Local read-only CS2 skin arbitrage research tool.

## Run

```bash
pip install -r requirements.txt
CS2_SKIP_DOTENV=1 .venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8787
```

Open:

```text
http://localhost:8787/ui
```

## Main Flow

1. Resolve a natural language query into structured candidates.
2. Pick a candidate with `Use` or `Use & Scan`.
3. Scan CSFloat listings with `lowest_price` as the default sort.
4. Fill CSQAQ reference prices when available.
5. Run bulk full-fee calculation.
6. Analyze only a clicked row or the selected Top N rows with GPT.

## Quote Sheet Mode

The preferred daily workflow is now the headless quote sheet engine. It scans a watchlist, separates fixed-price listings from auction bid windows, enriches rows with CSQAQ reference prices, evaluates full-fee ROI, labels local template seeds, and writes Markdown/JSON outputs.

```bash
python scripts/generate_quote_sheet.py --watchlist default --top 50 --format both --concurrency 1 --max-items 300
```

Outputs are written to:

```text
outputs/quote_sheets/
```

The API equivalent is:

```text
POST /api/v1/report/quote
```

This mode is read-only. It does not buy, sell, list, log in, use cookies, or send trade offers.

`default` expands to the full programmatic knife/glove universe. Full-market scans default to fixed-price rows only; add `--bids` when you explicitly want 4-hour auction bid windows. Use slow batched scans for CSFloat: keep `--concurrency 1`, use `--max-items`, and wait if CSFloat returns `429`.

## Local AI Assistant

The `/ui` page includes an assistant panel with two modes:

- `API`: uses `OPENAI_API_KEY` from `.env` for screenshot parsing and text analysis, then calls the local read-only CSFloat/CSQAQ/pattern tools.
- `Codex Bridge`: UI and backend boundary are present, but the bridge is intentionally disabled by default until a guarded Codex SDK/App Server connection is configured.

Screenshots are sent in-memory for the request and are not written to disk by the app.

Default OpenAI model fallbacks use `gpt-5.5`, which can be overridden with `OPENAI_MODEL`, `OPENAI_AGENT_MODEL`, `OPENAI_VISION_MODEL`, or `OPENAI_RESOLVER_MODEL`.

## API Schema

`openapi_action_schema.yaml` is generated from the current FastAPI app and should stay aligned with `app.main.VERSION`. It includes quote sheet, resolver, CSFloat, CSQAQ, pattern, agent, AI analysis, FX, and calculation endpoints.

## Pattern Database

`data/pattern_templates.json` stores the local special-template seed database. Current version: `0.2.0`.

Seeds outside the listed tiers are not automatically assigned `T3+`; they remain untracked unless explicitly present in the database.

## Desktop EXE

The desktop launcher starts the same local web app and opens it in a native Windows WebView window.

```powershell
.\build_exe.ps1 -Python "C:\Path\To\python.exe"
```

The build outputs `dist\CS2ArbitrageToolkit.exe`. Keep `.env` outside the bundled code, next to the exe or in the working directory used to start it.

Set `APP_CLIENT_MODE=browser` before starting the exe only if you want the old browser behavior.

## Example Queries

- `蝶刀翡翠` -> `★ Butterfly Knife | Gamma Doppler (Factory New)`, `paint_index=568`
- `渐变爪` -> `★ Karambit | Fade (Factory New)`
- `和服` / `kimono` -> `★ Specialist Gloves | Crimson Kimono (...)` wear candidates
- `潘多拉略磨` -> `★ Sport Gloves | Pandora's Box (Minimal Wear)`
- `爪子伽马p2` -> `★ Karambit | Gamma Doppler (Factory New)`, `paint_index=570`
- `m9蓝宝石` -> `★ M9 Bayonet | Doppler (Factory New)`, `paint_index=416`
- `绿爪` / `红爪` / `蓝爪` -> Karambit Emerald / Ruby / Sapphire with the matching phase filter.
- `爪p1` ... `爪p4` -> normal Doppler Phase 1-4; add `伽马` to search Gamma Doppler Phase 1-4.
- `紫外狂潮` and other broad skin names are resolved through the CSQAQ item name library, not guessed as three default knives.

## Safety

The toolkit is read-only. It does not buy, sell, list, use marketplace cookies, use Steam login cookies, or send trade offers. Keep secrets in `.env`; never paste them into prompts or logs.
