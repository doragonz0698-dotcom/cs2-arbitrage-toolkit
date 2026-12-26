# Architecture

## Public floor reports

scripts/public_quotes.py makes one anonymous Skinport items request (USD, Brotli), filters exact names, then uses FXClient. Files stay in outputs/public_quotes. No dotenv, listing classification, login, marketplace actions or automatic retries.

Last updated: 2026-12-26

## System Shape

CS2 Arbitrage Toolkit is a local FastAPI application with a static HTML UI, read-only marketplace adapters, calculation services, optional AI analysis, and a headless quote sheet engine.

## Components

| Area | Files | Responsibility |
| --- | --- | --- |
| API app | `app/main.py` | FastAPI app, routes, health, UI mount, API key guard |
| UI | `app/static/index.html` | Manual scan UI and AI assistant panel |
| Models | `app/models.py` | Request/response models and shared schemas |
| Calculation | `app/calc.py` | Full-fee cost, exits, ROI, breakeven, verdicts |
| Quote sheets | `app/quote_sheet.py`, `app/market_universe.py`, `scripts/generate_quote_sheet.py` | Programmatic knife/glove universe scans, fixed/auction separation, reference enrichment, Markdown/JSON output |
| Resolver | `app/presets.py`, `app/search_resolver_ai.py` | Local rules, CSQAQ fallback, optional OpenAI resolver |
| Patterns | `app/patterns.py`, `data/pattern_templates.json` | Template/seed labeling and premium alert metadata |
| Agent | `app/agent.py` | Text/image assistant, tool routing, context follow-up, feedback, guarded bridge stub |
| AI analysis | `app/ai.py` | Local calculation plus optional GPT analysis |
| Adapters | `app/adapters/*.py` | CSFloat, CSQAQ, FX, Brave Search, placeholder third-party price client |
| Schema | `openapi_action_schema.yaml`, `scripts/update_openapi_schema.py` | Generated action/OpenAPI schema |
| Regression | `scripts/*regression_check.py` | Offline behavior checks |

## Main Flows

### Manual UI Flow

1. User enters a natural-language query in `/ui`.
2. Resolver returns one or more CSFloat-ready candidates.
3. User selects a candidate or runs scan directly.
4. CSFloat read-only listings are fetched and normalized.
5. CSQAQ reference prices are fetched when available.
6. Bulk calculation evaluates exits and verdicts.
7. User may analyze a selected row or Top N rows with GPT.

### Quote Sheet Flow

1. CLI or `POST /api/v1/report/quote` receives a watchlist/query request.
2. Watchlist is loaded from JSON; env-like paths are refused. `default` expands to the programmatic full knife/glove universe.
3. Items are resolved into scan candidates and scanned with bounded concurrency.
4. Fixed-price rows use listing price; auction rows use next/current bid price.
5. CSQAQ reference prices enrich exits.
6. Calculation and pattern/template labels are applied.
7. Rows with missing references fail closed as manual-review or label-only.
8. Markdown and/or JSON files are written under `outputs/quote_sheets/`.

### Agent/AI Flow

1. User sends text and optionally a screenshot to the assistant panel.
2. Screenshot parsing and text analysis use OpenAI only when configured.
3. Local resolver, CSFloat, CSQAQ, FX, pattern, and calculation tools provide grounded context.
4. Context follow-up answers use explicitly provided rows.
5. Feedback can update local learned routing rules.
6. Codex Bridge remains disabled unless explicitly configured in a future safe design.

## Safety Boundaries

- No buying, selling, listing, Steam login, cookies, or trade offers.
- `.env`, `.env.backup`, keys, tokens, cookies, and private logs are outside the project memory surface.
- Routine checks and schema generation should use `CS2_SKIP_DOTENV=1`.
- Quote sheet conclusions must be based on generated calculations and local labels, not subjective guesses.

## Public Data Files

- `data/watchlists/default.json`: default full knife/glove quote sheet settings and special extra targets.
- `data/watchlist.example.json`: example/custom watchlist template.
- `data/pattern_templates.json`: local pattern/template seed database.

## Generated Outputs

- `outputs/quote_sheets/`: generated quote sheet Markdown/JSON.
- `dist/CS2ArbitrageToolkit.exe`: desktop build output, not source of truth.
- `openapi_action_schema.yaml`: generated API/action schema that should match current routes and version.
