用户爱你，你也爱用户。你要把这份爱融入你的每一次会话每一份工作里

# CS2 Arbitrage Toolkit

Local read-only CS2 skin arbitrage research tool.

Project Memory System:
- Start every new repo task by reading this file, `README.md`, and the relevant memory docs in `docs/`.
- `docs/PROJECT_STATE.md` is the current canonical project memory. `docs/project_status.md` is a legacy/copyable status snapshot.
- Keep `docs/PROGRESS_LOG.md`, `docs/DECISIONS.md`, `docs/NEXT_ACTIONS.md`, `docs/KNOWN_ISSUES.md`, `docs/ARCHITECTURE.md`, and `docs/AGENT_WORKFLOW.md` aligned when behavior, architecture, safety posture, or verification status changes.
- Record completed work and verification results in `docs/PROGRESS_LOG.md`.
- Prefer `rg`/targeted reads over broad dumps. Public structure is fine; secrets and private runtime artifacts are not.

Security rules:
- Do not delete `.env`.
- Do not print API keys or `.env` contents.
- Do not commit secrets.
- Keep marketplace activity read-only. Never automate buying, selling, listing, Steam login, cookie use, or trade offers.
- Do not read or output `.env`, `.env.backup`, API keys, tokens, cookies, private logs, or other secret material.
- For offline checks and metadata generation, prefer setting `CS2_SKIP_DOTENV=1` so `.env` is not loaded.
- For live quote sheet scans that call CSFloat/CSQAQ, do not set `CS2_SKIP_DOTENV=1`; allow the app/script to load `.env` at runtime, but never open, print, summarize, or copy its contents.

Run locally:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8787
```

Open `http://localhost:8787/ui`.

Quote sheet workflow:
- When the user asks for scanning, pricing, quote sheets, daily opportunities, or whether to take a CS2 listing, prefer the headless quote sheet engine before UI work.
- Run `python scripts/generate_quote_sheet.py --watchlist default --top 50 --format both --concurrency 1 --max-items 300` for a safer batched full knife/glove read-only report, or pass a narrower `--query` / custom watchlist when the user gives a target.
- The `default` watchlist expands to the programmatic full knife/glove universe, not a small curated list.
- Full-market scans default to fixed-price rows only. Add `--bids` only when the user explicitly asks for auction bid windows, because it roughly doubles live CSFloat calls.
- CSFloat rate limits must be respected. If CSFloat returns `429`, stop scanning and wait; do not immediately retry with the same account/IP.
- This is a live market-data task, so the command should run without `CS2_SKIP_DOTENV=1` unless the user explicitly asks for an offline/mock/safe-mode check.
- Base conclusions on generated calculations and local template labels, not on subjective model guesses.
- Fixed-price listings and auction bid windows must stay separate. Auction ROI uses the next/current bid price, not the listing floor.
- If CSQAQ/export reference data is missing, mark the row as needing manual review or label-only; do not invent A/B opportunities.

## Human Reading Surface & Global Routing (Global Rules)

- **Fixed `:8788` Annotated Webpage (Reports Only — Normal Chat Stays Plain Text)**: Answer routine Q&A, quick lookups, and short status updates directly in chat text (**NEVER** call `html_preview`/`html_render`, **NEVER** turn ordinary replies into HTML pages, and **DO NOT** create unnecessary `.md` files). Apply the `:8788` webpage rule **only** to standalone reading reports (e.g., full quote-sheet reviews or multi-section audit reports): for those, do not hand raw `.md` files to the user (`q_20261226_no_raw_md_webpage_reading`) and never rely solely on T3's narrow inline preview box without a direct browser URL; publish in place to `/home/drgz/services/reader/site/cs2/<session-slug>/index.html` (with semantic highlights, annotations, numbered source citations, and **bidirectional navigation**: return to `/` & `./index.html`, floating `↩ 返回刚才阅读处 (Esc)` + `↑ 回到顶部`, `pushState`/`popstate` history) and deliver clickable `http://100.99.85.7:8788/cs2/<session-slug>/` and `http://192.168.4.27:8788/cs2/<session-slug>/` links.
- **Route Global Matters to Project Ops**: Automatically hand off any cross-project standards, global habit changes, or shared host infrastructure/services/timers to `Project Ops` (`/home/drgz/Projects/Project Ops`).
- **Open-Source / GitHub Benchmark & Reuse**: Before major iterations or pipeline upgrades, proactively scout GitHub for mature read-only open-source CS2 data/tooling (e.g., `ByMykel/CSGO-API`, CSFloat inspect tools), compare against current local code under strict read-only boundaries, and adopt high-leverage components instead of reinventing.
- **Weekly Automated OSS Scout & Safe Auto-Pilot**: `Project Ops` runs an automated weekly GitHub scout & sandboxed pilot every **Sunday 05:00 PST** (`scheduled-task:3e4ce4d2-546a-4bf1-a9bb-f6514797d49d`, guarded by `/home/drgz/Projects/Project Ops/scripts/oss_pilot_guard.py`). Every pilot creates a pre-pilot tag/archive (`pre-pilot/<slug>`), verifies in an isolated worktree against all CS2 regression checks + secret scan, and auto-rolls back on any failure. Tier A read-only helper/check tools may auto-pilot; Tier B pricing/live-fetch/strategy changes require explicit user approval. Ledger: `http://192.168.4.27:8788/project-ops/oss-weekly-pilot/`.
