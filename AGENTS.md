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
- **Open-Source / GitHub Benchmark & Reuse**
  - **先搜全网顶尖现成方案，严禁走过场假对标。** 新立项、新增核心功能、重大迭代、解决质量或效率瓶颈、升级工具链时，写第一行自研代码前，必须联网搜索或用 `gh search repos` 实查 GitHub 与社区当前口碑领先、仍在活跃维护的开源项目、Agent Skills、插件和成熟工作流。记录检索日期、候选链接、社区评价和近期维护证据，严禁只列记忆中的库名。
  - **真拉源码、真装真测，默认复用组装。** 先核查安全边界，拉取入围方案源码，在隔离环境安装并用同一组脱敏样例与本地基线实测，记录版本、命令、结果和取舍。默认直接引入、组合或二次改造最佳方案，自研只做差异化衔接与私域适配。仅在明确违反安全红线（私密数据外传、自动交易、凭据暴露等）或平台硬不兼容时才可排除候选，须记录证据并继续找替代。严禁仅凭纸面对比或以“轻量、零依赖”为由退回手搓。遵守项目只读、凭据隔离和审批要求。
  - **能力水位只准向上叠加，严禁降级自造。** 体检、评审、生成等管线须先确定跨项目同类最高基线（如 Punctum 三方盲审深度），保留其全部能力，再叠加实测最佳方案。逐项验证并记录增益，任何能力退化均不得替换或上线。
- **Weekly Automated OSS Scout & Safe Auto-Pilot**: `Project Ops` runs an automated weekly GitHub scout & sandboxed pilot every **Sunday 05:00 PST** (`scheduled-task:3e4ce4d2-546a-4bf1-a9bb-f6514797d49d`, guarded by `/home/drgz/Projects/Project Ops/scripts/oss_pilot_guard.py`). Every pilot creates a pre-pilot tag/archive (`pre-pilot/<slug>`), verifies in an isolated worktree against all CS2 regression checks + secret scan, and auto-rolls back on any failure. Tier A read-only helper/check tools may auto-pilot; Tier B pricing/live-fetch/strategy changes require explicit user approval. Ledger: `http://192.168.4.27:8788/project-ops/oss-weekly-pilot/`.

## RULE #03 · 控制面路由

业务会话或 chat 遇到全局治理、跨项目规则、公共基础设施或新项目纳管，必须通过 t3_thread_launch 新建或 t3_thread_send 发送至 Project Ops 真实项目（projectId a96c0210-700b-4818-b355-e1923f187753）的独立线程，核对目标项目并保留线程链接。严禁在业务项目或 chat 内用 delegate_task 挂“Project Ops”假标题冒充转交。

Project Ops 每周日 05:00 PST 巡检全部 8 个项目（Project Ops、Alter Orbis、CS2、AShare Copilot、Punctum、亡命之计、punctum-telemetry、lingua-nova）。
