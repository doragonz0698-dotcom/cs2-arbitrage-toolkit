# Agent Workflow

Last updated: 2026-12-26

## Startup Checklist

1. Read `AGENTS.md`, `README.md`, and `docs/PROJECT_STATE.md`.
2. Read `docs/NEXT_ACTIONS.md`, `docs/KNOWN_ISSUES.md`, `docs/DECISIONS.md`, and `docs/ARCHITECTURE.md` when the task touches behavior or design.
3. Read `docs/PROGRESS_LOG.md` for recent changes and verification status.
4. Do not read `.env`, `.env.backup`, keys, tokens, cookies, private logs, or other secret material.
5. Use targeted file reads and `rg` for discovery.

## Security Rules

- Keep marketplace activity read-only.
- Never automate buying, selling, listing, Steam login, cookie use, trade offers, or account actions.
- Do not print or commit secrets.
- Prefer `CS2_SKIP_DOTENV=1` for routine checks, metadata generation, and server smoke tests that do not need live API-backed features.
- If a task truly requires live API-backed behavior, let the app or script load `.env` at runtime without opening, printing, summarizing, or copying the file contents.

## Quote Sheet Tasks

For scanning, pricing, quote sheets, daily opportunities, or "should I take this listing" requests:

1. Prefer the headless quote sheet engine before UI work.
2. Default command:

```bash
python scripts/generate_quote_sheet.py --watchlist default --top 50 --format both --concurrency 1 --max-items 300
```

3. `default` expands to the full programmatic knife/glove universe. It is not a small curated list.
4. Use a narrower `--query` or custom watchlist only when the user provides a target.
5. Do not prefix this live scan command with `CS2_SKIP_DOTENV=1` unless the user explicitly asks for offline/mock/safe-mode behavior.
6. Full-market scans default to fixed-price rows. Add `--bids` only when the user explicitly asks for auction bid windows.
7. Use `--concurrency` to tune live scan pressure if needed. Full-market default concurrency is 1.
8. If CSFloat returns `429`, stop the scan and wait before retrying. Do not immediately re-run the same full-market sweep.
9. Keep fixed-price listings and auction bid windows separate.
10. Use generated calculations and local template labels as the basis for conclusions.
11. Mark missing CSQAQ/export references as manual-review or label-only.
12. When the user asks whether any matching listings exist or asks for a list, default to the full eligible list rather than a short sample. Clearly state the scan boundary, such as full tracked-seed coverage versus only the lowest-price window, and note any API limits that prevent proving full-market coverage.

## Code Change Workflow

1. Inspect current code and docs before editing.
2. Keep changes scoped to the requested behavior.
3. Preserve existing user changes and generated artifacts unless explicitly asked to update them.
4. Update memory docs when behavior, architecture, decisions, known issues, next actions, or verification status changes.
5. Update `openapi_action_schema.yaml` when API routes or `app.main.VERSION` change.
6. Run relevant checks and record results in `docs/PROGRESS_LOG.md`.

## Recommended Checks

On punctum run from the project root. Use `scripts/public_quotes.py` for credential-free floor observations only.

```bash
env -i PATH=/usr/bin:/bin CS2_SKIP_DOTENV=1 .venv/bin/python scripts/regression_check.py
env -i PATH=/usr/bin:/bin CS2_SKIP_DOTENV=1 .venv/bin/python scripts/agent_regression_check.py
env -i PATH=/usr/bin:/bin CS2_SKIP_DOTENV=1 .venv/bin/python scripts/quote_sheet_regression_check.py
```

For a local UI smoke test, start the app with dotenv skipped unless live API-backed behavior is required:

```bash
env -i PATH=/usr/bin:/bin CS2_SKIP_DOTENV=1 .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8787
```

Then check `http://localhost:8787/ui`.

## Progress Log Format

Each meaningful completed task should append:

- Date and short title.
- Files changed.
- Behavior or docs updated.
- Checks run and results.
- Any skipped checks and why.
