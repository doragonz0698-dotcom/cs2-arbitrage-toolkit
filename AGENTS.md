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
