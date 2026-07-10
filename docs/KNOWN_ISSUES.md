# Known Issues

Last updated: 2026-07-02

## Intentional Limits

- The toolkit is read-only and does not perform marketplace actions.
- Codex Bridge is a guarded stub and is disabled by default.
- API-backed features depend on local secrets in `.env`; those secrets must not be read, printed, copied into prompts, or committed.
- Screenshots are intended to be handled in-memory for request processing and not written to disk by the app.

## Data and Pricing Limits

- CSQAQ full-cache endpoints may require account permission or IP whitelist.
- Missing CSQAQ/export reference data produces manual-review or label-only rows.
- Generic rows without CSQAQ/export references are diagnostics only and should not be displayed as quote candidates.
- Gem phase and template pricing often needs specific reference data; generic Doppler/Gamma floors are not reliable exits for gem rows.
- Pattern/template labels cover only explicitly tracked seeds/rules.

## Local Environment Notes

- WSL is available and the project venv is at `.venv/bin/python`.
- Windows `python` is not usable in the current shell; it resolves to the Microsoft Store placeholder.
- `git` is not available in the current shell, so worktree status could not be checked during memory initialization.
- Some non-ASCII resolver fixtures may display poorly in certain terminal views. Preserve source encoding and verify behavior with regression scripts before changing them.

## Operational Risks

- If a live quote sheet run reports `CSFLOAT_API_KEY` missing or produces `0 scanned` because CSFloat rejects unauthenticated requests, it was probably run in offline/safe mode with `CS2_SKIP_DOTENV=1`. Re-run the quote sheet command without that variable so the script can load `.env` at runtime without exposing secret contents.
- Quote sheet output should be treated as a research aid, not an execution signal.
- Full knife/glove scans cover a large programmatic universe and can be slow or rate-limit sensitive. Run auction bid windows with `--bids` only when explicitly needed.
- CSFloat `429 Too Many Requests` or Cloudflare `1015` during full-market sweeps means the scan pressure is too high or the client is temporarily rate-limited; stop scanning and wait before retrying. Repeated short-interval retries can extend the block.
- The UI AI panel is still a single request/response surface. Full-market scans now run with bounded concurrency, but they may still take noticeably longer than targeted item scans because the default universe has thousands of market names. A future background job/progress UI would be better for long full-market sweeps.
- External API availability, rate limits, auth state, and FX feeds can affect live scans.
- Generated files under `outputs/quote_sheets/` may contain market observations and should be reviewed before sharing.
- Do not inspect private logs while debugging unless the user explicitly approves and the contents are known to be secret-free.
