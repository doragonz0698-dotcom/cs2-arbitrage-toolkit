from __future__ import annotations

import json
import os
from typing import Any

from .adapters.brave_search import BraveSearchClient
from .calc import evaluate_opportunity
from .models import AIAnalyzeInput, AIAnalyzeResponse, SearchMode, WebSearchResult


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _build_search_query(inp: AIAnalyzeInput) -> str:
    if inp.search_query:
        return inp.search_query.strip()
    name = inp.opportunity.item_name
    parts = [name]
    if inp.listing:
        raw_item = (inp.listing.raw or {}).get("item") or {}
        phase = raw_item.get("phase")
        if phase:
            parts.append(str(phase))
        if inp.listing.paint_seed is not None:
            parts.append(f"seed {inp.listing.paint_seed}")
        if inp.listing.paint_index is not None:
            parts.append(f"paint index {inp.listing.paint_index}")
        if inp.listing.float_value is not None:
            parts.append(f"float {inp.listing.float_value:.5f}")
    parts.extend(["SteamCommunity guide", "template", "pattern", "CS2 skin"])
    if inp.allowed_domains:
        parts.append("(" + " OR ".join(f"site:{domain}" for domain in inp.allowed_domains) + ")")
    return " ".join(parts)


def _compact_listing(listing: Any) -> dict[str, Any] | None:
    if listing is None:
        return None
    raw_item = (listing.raw or {}).get("item") or {}
    return {
        "listing_id": listing.listing_id,
        "url": listing.url,
        "type": listing.type,
        "price_usd": listing.price_usd,
        "market_hash_name": listing.market_hash_name,
        "float": listing.float_value,
        "paint_seed": listing.paint_seed,
        "paint_index": listing.paint_index,
        "phase": raw_item.get("phase"),
        "watchers": listing.watchers,
        "seller_total_trades": listing.seller_total_trades,
        "description": raw_item.get("description"),
    }


def _format_search_results(results: list[WebSearchResult]) -> list[dict[str, Any]]:
    return [r.model_dump() for r in results]


def _openai_tools(inp: AIAnalyzeInput) -> list[dict[str, Any]]:
    if inp.search_mode not in (SearchMode.openai_web, SearchMode.hybrid):
        return []
    tool: dict[str, Any] = {"type": "web_search", "search_context_size": inp.openai_search_context_size}
    if inp.allowed_domains:
        tool["filters"] = {"allowed_domains": inp.allowed_domains}
    return [tool]


def _extract_response_text(response: Any) -> str:
    txt = getattr(response, "output_text", None)
    if isinstance(txt, str) and txt.strip():
        return txt.strip()

    chunks: list[str] = []

    def add(value: Any) -> None:
        if isinstance(value, str) and value.strip():
            chunks.append(value.strip())

    for item in getattr(response, "output", []) or []:
        for content in getattr(item, "content", []) or []:
            add(getattr(content, "text", None))
            add(getattr(content, "output_text", None))
            add(getattr(content, "value", None))
    if chunks:
        return "\n\n".join(chunks).strip()

    try:
        data = response.model_dump()
    except Exception:
        data = None
    if isinstance(data, dict):
        for item in data.get("output", []) or []:
            for content in item.get("content", []) or []:
                if isinstance(content, dict):
                    add(content.get("text"))
                    add(content.get("output_text"))
                    add(content.get("value"))
        if chunks:
            return "\n\n".join(chunks).strip()
        return "未能从 OpenAI 响应提取可见文本。状态摘要：\n" + json.dumps(
            {
                "id": data.get("id"),
                "status": data.get("status"),
                "model": data.get("model"),
                "output_types": [x.get("type") for x in data.get("output", []) if isinstance(x, dict)],
                "usage": data.get("usage"),
            },
            ensure_ascii=False,
            indent=2,
        )
    return "未能从 OpenAI 响应提取可见文本；请检查服务端日志。"


async def analyze_with_gpt(inp: AIAnalyzeInput) -> AIAnalyzeResponse:
    warnings: list[str] = []
    calculation = evaluate_opportunity(inp.opportunity)

    search_query: str | None = None
    search_results: list[WebSearchResult] = []
    needs_search = inp.force_search or inp.search_mode != SearchMode.none
    if needs_search:
        search_query = _build_search_query(inp)

    if inp.search_mode in (SearchMode.brave, SearchMode.hybrid) and search_query:
        try:
            brave = BraveSearchClient()
            search_results = await brave.search(
                search_query,
                count=inp.brave_count,
                allowed_domains=inp.allowed_domains,
            )
            if not search_results:
                warnings.append("Brave search returned no results after filtering.")
        except Exception as exc:
            warnings.append(f"Brave search failed: {exc}")
            if inp.search_mode == SearchMode.brave:
                warnings.append("Continuing GPT analysis without web results.")

    model = inp.model or os.getenv("OPENAI_MODEL") or "gpt-5.5"
    max_tokens = inp.max_output_tokens or _env_int("OPENAI_MAX_OUTPUT_TOKENS", 5000)
    reasoning_effort = os.getenv("OPENAI_REASONING_EFFORT", "low").strip() or None

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("No OpenAI API key configured. Set OPENAI_API_KEY in .env, then fully restart uvicorn.")

    instructions = """
你是少主的 CS2 饰品套利分析 agent。你只做只读研究和判断，不自动交易。

硬规则：
- 数字以 calculation 为准，不要重新发明 BUFF/UU 价格。
- 先看全费用净利润、ROI、资金占用和持有周期；不要把标价差当利润。
- Brave/OpenAI 搜索结果只用于模板、seed、phase、公开 guide sanity check，不能替代 BUFF/UU 实时盘口。
- 高价货如果只赚几百人民币或 ROI 低于 2%，默认不接。
- 中文输出，直接给结论。不要输出原始 JSON，不要输出 SDK 对象，不要长篇泛泛风险提示。

必须严格按这个格式输出：
结论：接 / 不接 / 只低价接 + 一句话
最高可接价：$X
建议挂价：¥X
急出价：¥X
核心利润：¥X / ROI X%
模板/特殊点：...
主要风险：...
撤退条件：...
""".strip()

    payload = {
        "user_question": inp.user_question,
        "extra_context": inp.extra_context,
        "listing": _compact_listing(inp.listing),
        "opportunity_input": inp.opportunity.model_dump(),
        "calculation": calculation.model_dump(),
        "search_mode": inp.search_mode.value,
        "search_query": search_query,
        "brave_search_results": _format_search_results(search_results),
        "warnings": warnings,
    }

    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("OpenAI SDK is not installed. Run: pip install -r requirements.txt") from exc

    client = OpenAI()
    tools = _openai_tools(inp)
    request_kwargs: dict[str, Any] = {
        "model": model,
        "instructions": instructions,
        "input": "Analyze this CS2 skin arbitrage candidate. JSON follows:\n"
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        "max_output_tokens": max_tokens,
    }
    if reasoning_effort:
        request_kwargs["reasoning"] = {"effort": reasoning_effort}
    if tools:
        request_kwargs["tools"] = tools
        request_kwargs["include"] = ["web_search_call.action.sources"]

    response = client.responses.create(**request_kwargs)
    analysis = _extract_response_text(response)

    return AIAnalyzeResponse(
        item_name=inp.opportunity.item_name,
        calculation=calculation,
        search_query_used=search_query,
        search_results=search_results,
        analysis=analysis,
        model=model,
        warnings=warnings,
    )
