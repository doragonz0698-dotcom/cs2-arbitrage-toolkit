# Next Actions

P0: Check timestamps and coverage before using public quotes.
P1: Extend phase-specific reference coverage for gems.

Last updated: 2026-12-26

## Highest Priority

1. Keep memory docs current after behavior, architecture, safety, or verification changes.
2. Run the three regression scripts after meaningful backend, resolver, agent, pattern, quote sheet, or UI state changes.
3. Regenerate and verify `openapi_action_schema.yaml` whenever endpoints or `app.main.VERSION` change.
4. Continue using quote sheet mode as the first path for scanning/pricing/opportunity questions.
5. Treat missing CSQAQ/export references as manual-review or label-only until reliable reference data exists.

## Product/Data Follow-Ups

1. Expand gem/template-specific reference data so gem phase rows are not compared to generic Doppler/Gamma floors.
2. Maintain `data/pattern_templates.json` with explicit source-backed seeds and avoid automatic tier guesses.
3. Improve watchlists only with targets that can be evaluated safely in read-only mode.
4. Keep manual UI rows and AI assistant rows isolated unless the user explicitly imports or sends rows.

## Engineering Follow-Ups

1. Check source timestamps and the public floor response before scheduling observations.
2. Prefer native Linux project venv commands for checks in this environment: `.venv/bin/python`.
3. Keep `CS2_SKIP_DOTENV=1` on routine offline checks.
4. Verify Chinese/nickname resolver fixtures carefully before editing; preserve existing behavior and encoding.
5. Do not enable Codex Bridge until there is a reviewed, guarded, read-only-safe bridge design.
