from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from .adapters.csfloat import CSFloatClient
from .adapters.csqaq import CSQAQClient
from .adapters.fx import FXClient
from .calc import evaluate_opportunity, paid_usd_for_input, verdict_for
from .models import AgentAction, AgentChatInput, AgentChatResponse, AgentFeedbackInput, AgentMode, ExitQuote, FundingMode, OpportunityInput
from .patterns import classify_pattern, evaluate_template_listing
from .quote_sheet import QuoteSheetRequest, generate_quote_sheet
from .search_resolver_ai import resolve_search_with_ai


if os.getenv("CS2_SKIP_DOTENV") != "1":
    load_dotenv()

DATA_DIR = Path(os.getenv("AGENT_DATA_DIR", "data"))
FEEDBACK_PATH = DATA_DIR / "agent_feedback.jsonl"
LEARNED_RULES_PATH = DATA_DIR / "agent_learned_rules.json"

DEFAULT_SCAN_QUERIES = [
    "夜行衣",
    "和服",
    "潘多拉略磨",
    "m9传说",
    "m9蓝宝石",
    "蓝蝴蝶",
    "蓝爪",
    "爪子伽马p2",
]
KNOWN_QUERY_ALIASES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("夜行衣", "nocts"), "夜行衣"),
    (("和服", "kimono"), "和服"),
    (("潘多拉", "pandora"), "潘多拉"),
    (("m9蓝宝石", "m9 sapphire", "蓝9"), "m9蓝宝石"),
    (("蓝蝴蝶", "butterfly sapphire", "蝴蝶蓝宝石"), "蓝蝴蝶"),
    (("蓝爪", "karambit sapphire", "爪子蓝宝石"), "蓝爪"),
    (("m9传说", "m9 lore"), "m9传说"),
    (("爪子传说", "karambit lore"), "爪子传说"),
    (("紫外狂潮", "紫外线", "ultraviolet"), "紫外狂潮"),
    (("爪子伽马p2", "伽马p2", "gamma p2"), "爪子伽马p2"),
    (("蝶刀翡翠", "蝴蝶翡翠", "butterfly emerald"), "蝶刀翡翠"),
    (("渐变爪", "爪子渐变", "karambit fade"), "渐变爪"),
)


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _as_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, str):
        value = re.sub(r"[^0-9.\-]", "", value.replace(",", ""))
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _as_int(value: Any) -> int | None:
    number = _as_float(value)
    if number is None:
        return None
    return int(number)


def _clean_text(value: Any) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    return text or None


def _extract_response_text(response: Any) -> str:
    text = getattr(response, "output_text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()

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
        return str(response)
    for item in data.get("output", []) or []:
        for content in item.get("content", []) or []:
            if isinstance(content, dict):
                add(content.get("text"))
                add(content.get("output_text"))
                add(content.get("value"))
    return "\n\n".join(chunks).strip() if chunks else ""


def _json_from_text(text: str) -> dict[str, Any]:
    stripped = text.strip()
    stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
    stripped = re.sub(r"\s*```$", "", stripped)
    try:
        data = json.loads(stripped)
    except Exception:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("model did not return JSON")
        data = json.loads(stripped[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("model JSON was not an object")
    return data


def _append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _safe_rows_for_log(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows[:10]:
        if not isinstance(row, dict):
            continue
        calc = ((row.get("_calc") or {}).get("best") or {}) if isinstance(row.get("_calc"), dict) else {}
        out.append(
            {
                "market_hash_name": row.get("market_hash_name"),
                "type": row.get("type"),
                "price_usd": row.get("price_usd"),
                "float_value": row.get("float_value"),
                "paint_seed": row.get("paint_seed"),
                "paint_index": row.get("paint_index"),
                "phase": row.get("phase") or ((row.get("raw") or {}).get("item") or {}).get("phase"),
                "pattern": ((row.get("pattern") or {}).get("best") or {}) if isinstance(row.get("pattern"), dict) else {},
                "profit_cny": calc.get("net_profit_cny"),
                "roi": calc.get("roi_on_cost"),
                "verdict": calc.get("verdict"),
                "is_uploaded_target": bool(row.get("_is_uploaded_target")),
            }
        )
    return out


def _load_learned_rules() -> dict[str, Any]:
    if not LEARNED_RULES_PATH.exists():
        return {"context_phrases": []}
    try:
        data = json.loads(LEARNED_RULES_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"context_phrases": []}
    if not isinstance(data, dict):
        return {"context_phrases": []}
    phrases = data.get("context_phrases")
    if not isinstance(phrases, list):
        data["context_phrases"] = []
    return data


def _learned_context_phrases() -> list[str]:
    data = _load_learned_rules()
    phrases = []
    for phrase in data.get("context_phrases") or []:
        text = str(phrase or "").strip().lower()
        if 2 <= len(text) <= 80:
            phrases.append(text)
    return phrases[-200:]


def _remember_context_phrase(message: str) -> None:
    phrase = (message or "").strip().lower()
    if not (2 <= len(phrase) <= 80):
        return
    data = _load_learned_rules()
    phrases = [str(item) for item in data.get("context_phrases") or [] if str(item).strip()]
    if phrase not in phrases:
        phrases.append(phrase)
    data["context_phrases"] = phrases[-200:]
    LEARNED_RULES_PATH.parent.mkdir(parents=True, exist_ok=True)
    LEARNED_RULES_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def save_agent_feedback(inp: AgentFeedbackInput) -> dict[str, Any]:
    record = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "rating": inp.rating,
        "user_message": inp.user_message,
        "assistant_answer": inp.assistant_answer,
        "expected": inp.expected,
        "history": [
            {"role": str(item.get("role") or "")[:16], "text": str(item.get("text") or "")[:1200]}
            for item in (inp.history or [])[-8:]
            if isinstance(item, dict)
        ],
        "context_rows": _safe_rows_for_log(inp.context_rows or []),
        "context_settings": {
            key: inp.context_settings.get(key)
            for key in ("usd_cny", "funding_mode", "deposit_fee_rate", "deposit_fixed_usd", "buff_fee", "yyyp_fee", "hold_days")
            if isinstance(inp.context_settings, dict)
        },
    }
    _append_jsonl(FEEDBACK_PATH, record)
    learned = False
    if inp.rating in {"wrong_route", "bad_search"} and inp.user_message:
        _remember_context_phrase(inp.user_message)
        learned = True
    return {
        "ok": True,
        "stored": str(FEEDBACK_PATH),
        "learned_context_phrase": learned,
    }


def _validate_image_data_url(image_data_url: str | None) -> str | None:
    if not image_data_url:
        return None
    limit = _env_int("AGENT_MAX_IMAGE_DATA_URL_CHARS", 12_000_000)
    if len(image_data_url) > limit:
        raise ValueError("图片太大，请裁剪到只包含 CSFloat listing 区域后再上传。")
    if not re.match(r"^data:image/(png|jpe?g|webp);base64,", image_data_url, flags=re.IGNORECASE):
        raise ValueError("只支持 png/jpg/webp 截图上传。")
    return image_data_url


async def _extract_listing_from_image(inp: AgentChatInput, warnings: list[str]) -> tuple[dict[str, Any], str | None]:
    image_data_url = _validate_image_data_url(inp.image_data_url)
    if not image_data_url:
        return {}, None
    if not os.getenv("OPENAI_API_KEY"):
        warnings.append("OPENAI_API_KEY 未配置，无法识别截图；你仍然可以直接输入饰品名扫描。")
        return {}, None

    try:
        from openai import OpenAI
    except ImportError:
        warnings.append("OpenAI SDK 未安装，无法识别截图。")
        return {}, None

    model = inp.model or os.getenv("OPENAI_AGENT_MODEL") or os.getenv("OPENAI_VISION_MODEL") or os.getenv("OPENAI_MODEL") or "gpt-5.5"
    max_tokens = _env_int("OPENAI_AGENT_MAX_OUTPUT_TOKENS", 1400)
    reasoning_effort = os.getenv("OPENAI_REASONING_EFFORT", "low").strip() or None

    instructions = """
You extract the visible CS2/CSFloat listing that the user wants evaluated.
Return ONLY valid JSON. Do not browse. Do not infer hidden values.
Use null when a field is not visible.
Price, float, paint seed, paint index, phase, and listing URL are important because this visible listing will be evaluated against scanned market alternatives.

JSON shape:
{
  "market_hash_name": null,
  "item_name_query": null,
  "price_usd": null,
  "float_value": null,
  "paint_seed": null,
  "paint_index": null,
  "phase": null,
  "listing_type": null,
  "listing_url": null,
  "visible_notes": []
}
""".strip()
    user_text = (inp.message or "").strip()
    prior_text = _recent_text_context(inp)
    context_text = "\n".join(part for part in (prior_text, "current: " + user_text if user_text else "") if part)
    content = [{"type": "input_text", "text": "Extract the listing fields. Conversation context:\n" + context_text}]
    content.append({"type": "input_image", "image_url": image_data_url})

    kwargs: dict[str, Any] = {
        "model": model,
        "instructions": instructions,
        "input": [{"role": "user", "content": content}],
        "max_output_tokens": max_tokens,
    }
    if reasoning_effort:
        kwargs["reasoning"] = {"effort": reasoning_effort}

    response = OpenAI().responses.create(**kwargs)
    data = _json_from_text(_extract_response_text(response))
    extracted = {
        "market_hash_name": _clean_text(data.get("market_hash_name")),
        "item_name_query": _clean_text(data.get("item_name_query")),
        "price_usd": _as_float(data.get("price_usd")),
        "float_value": _as_float(data.get("float_value")),
        "paint_seed": _as_int(data.get("paint_seed")),
        "paint_index": _as_int(data.get("paint_index")),
        "phase": _clean_text(data.get("phase")),
        "listing_type": _clean_text(data.get("listing_type")),
        "listing_url": _clean_text(data.get("listing_url")),
        "visible_notes": data.get("visible_notes") if isinstance(data.get("visible_notes"), list) else [],
    }
    return {k: v for k, v in extracted.items() if v not in (None, [], "")}, model


def _query_terms_from_message(message: str) -> list[str]:
    lowered = (message or "").lower()
    queries: list[str] = []
    for aliases, query in KNOWN_QUERY_ALIASES:
        if any(alias.lower() in lowered for alias in aliases):
            queries.append(query)
    seen: set[str] = set()
    return [q for q in queries if not (q in seen or seen.add(q))]


def _context_rows(inp: AgentChatInput) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for raw in (inp.context_rows or [])[:10]:
        if not isinstance(raw, dict):
            continue
        rows.append(
            {
                "listing_id": _clean_text(raw.get("listing_id")),
                "type": _clean_text(raw.get("type")),
                "market_hash_name": _clean_text(raw.get("market_hash_name")),
                "price_usd": _as_float(raw.get("price_usd")),
                "float_value": _as_float(raw.get("float_value")),
                "paint_seed": _as_int(raw.get("paint_seed")),
                "paint_index": _as_int(raw.get("paint_index")),
                "phase": _clean_text(raw.get("phase") or ((raw.get("raw") or {}).get("item") or {}).get("phase")),
                "image_url": _clean_text(raw.get("image_url")),
                "url": _clean_text(raw.get("url")),
                "raw": raw.get("raw") if isinstance(raw.get("raw"), dict) else {},
                "pattern": raw.get("pattern") if isinstance(raw.get("pattern"), dict) else None,
                "_calc": raw.get("_calc") if isinstance(raw.get("_calc"), dict) else None,
                "_is_uploaded_target": bool(raw.get("_is_uploaded_target")),
            }
        )
    return rows


def _recent_text_context(inp: AgentChatInput) -> str:
    parts: list[str] = []
    for item in (inp.history or [])[-8:]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "message")[:16]
        text = str(item.get("text") or "").strip()
        if text:
            parts.append(f"{role}: {text[:600]}")
    return "\n".join(parts)


def _context_settings(inp: AgentChatInput) -> dict[str, Any]:
    raw = inp.context_settings if isinstance(inp.context_settings, dict) else {}
    return {
        "usd_cny": _as_float(raw.get("usd_cny")) or 6.8,
        "funding_mode": _clean_text(raw.get("funding_mode")) or "balance",
        "deposit_fee_rate": _as_float(raw.get("deposit_fee_rate")),
        "deposit_fixed_usd": _as_float(raw.get("deposit_fixed_usd")),
        "buff_fee": _as_float(raw.get("buff_fee")) or 0.01,
        "yyyp_fee": _as_float(raw.get("yyyp_fee")) or 0.01,
        "hold_days": _as_float(raw.get("hold_days")) or 7,
    }


def _requested_funding_mode(message: str) -> FundingMode | None:
    text = (message or "").strip().lower()
    if any(token in text for token in ("信用卡", "card", "credit", "visa", "master", "充值")):
        return FundingMode.credit_card
    if any(token in text for token in ("ach", "银行", "bank")):
        return FundingMode.ach
    if any(token in text for token in ("余额", "balance")):
        return FundingMode.balance
    return None


def _is_followup(message: str) -> bool:
    text = (message or "").strip().lower()
    return bool(text) and any(
        token in text
        for token in (
            "这",
            "它",
            "刚刚",
            "上面",
            "前面",
            "这把",
            "这个",
            "那把",
            "那不",
            "都很",
            "是不是",
            "为什么",
            "怎么",
            "多少",
            "bid",
            "接",
            "能不能",
            "值不值",
            "值吗",
            "差",
            "太薄",
            "贵",
            "便宜",
            "亏",
            "利润",
            "roi",
            "回本",
            "蓝宝石",
            "红宝石",
            "绿宝石",
        )
    )


def _wants_context_refresh(message: str) -> bool:
    text = (message or "").strip().lower()
    return any(token in text for token in ("搜索", "搜", "扫描", "扫", "刷新", "再扫", "重新扫", "找", "同款", "清单", "候选", "列表", "scan"))


def _should_answer_from_context(inp: AgentChatInput) -> bool:
    if not _context_rows(inp):
        return False
    message = (inp.message or "").strip()
    if inp.context_only:
        return True
    if not message:
        return False
    lowered = message.lower()
    if any(phrase and phrase in lowered for phrase in _learned_context_phrases()):
        return True
    if _wants_context_refresh(message):
        return False
    return True


def _is_broad_scan_request(message: str) -> bool:
    lowered = (message or "").lower()
    return any(
        token in lowered
        for token in (
            "扫描",
            "扫货",
            "扫一遍",
            "今天",
            "合适",
            "清单",
            "推荐",
            "利润率",
            "利润",
            "收益",
            "roi",
            "高 roi",
            "大漏",
            "捡漏",
            "漏",
            "提醒",
            "找一些",
            "找点",
            "找货",
            "找一下",
            "看一下",
        )
    )


def _queries_for_request(inp: AgentChatInput, extracted: dict[str, Any]) -> list[str]:
    direct = extracted.get("market_hash_name") or extracted.get("item_name_query")
    if direct:
        return [str(direct)]

    explicit = _query_terms_from_message(inp.message)
    if explicit:
        return explicit

    context = _context_rows(inp)
    if context and _is_followup(inp.message):
        names = []
        for row in context:
            name = row.get("market_hash_name")
            if name and name not in names:
                names.append(str(name))
        if names:
            return names[:3]

    message = (inp.message or "").strip()
    if _is_broad_scan_request(message):
        return DEFAULT_SCAN_QUERIES
    return [message] if message else []


async def _resolve_candidates(queries: list[str], warnings: list[str]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    per_query = 1 if len(queries) > 1 else 3
    for query in queries[:6]:
        if not query:
            continue
        try:
            resolved = await resolve_search_with_ai(query, allow_fallback=True)
            warning = resolved.get("warning")
            if warning:
                warnings.append(str(warning))
            for candidate in (resolved.get("candidates") or [])[:per_query]:
                key = (
                    candidate.get("market_hash_name"),
                    candidate.get("paint_index"),
                    candidate.get("paint_seed"),
                    candidate.get("phase_contains"),
                )
                if key in seen:
                    continue
                seen.add(key)
                candidates.append(candidate)
        except Exception as exc:
            warnings.append(f"{query} 识别失败：{exc}")
    return candidates


def _phase_matches(row: dict[str, Any], phase: str | None) -> bool:
    if not phase:
        return True
    actual = str(((row.get("raw") or {}).get("item") or {}).get("phase") or "").lower()
    return phase.lower() in actual


async def _scan_candidates(candidates: list[dict[str, Any]], depth: int, warnings: list[str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    client = CSFloatClient(timeout=18.0)
    for candidate in candidates[:8]:
        market_hash_name = candidate.get("market_hash_name")
        if not market_hash_name:
            continue
        try:
            listings = await client.get_listings(
                market_hash_name=market_hash_name,
                listing_type=None if candidate.get("listing_type") in (None, "any") else candidate.get("listing_type"),
                sort_by=candidate.get("sort_by") or "lowest_price",
                limit=depth,
                paint_index=candidate.get("paint_index"),
                paint_seed=candidate.get("paint_seed"),
            )
        except Exception as exc:
            warnings.append(f"{market_hash_name} 扫描失败：{exc}")
            continue
        for listing in listings:
            row = listing.model_dump()
            if not _phase_matches(row, candidate.get("phase_contains")):
                continue
            row["_source_query"] = candidate.get("label") or market_hash_name
            rows.append(row)
    return rows


def _screenshot_row(extracted: dict[str, Any]) -> dict[str, Any] | None:
    name = extracted.get("market_hash_name") or extracted.get("item_name_query")
    price = _as_float(extracted.get("price_usd"))
    if not name or price is None:
        return None
    return {
        "listing_id": "uploaded-screenshot",
        "type": extracted.get("listing_type") or "screenshot",
        "price_usd": round(price, 2),
        "market_hash_name": name,
        "float_value": extracted.get("float_value"),
        "paint_seed": extracted.get("paint_seed"),
        "paint_index": extracted.get("paint_index"),
        "tradable": None,
        "watchers": None,
        "seller_total_trades": None,
        "url": extracted.get("listing_url"),
        "raw": {"item": {"phase": extracted.get("phase"), "description": "uploaded screenshot"}},
        "_source_query": "uploaded screenshot",
        "_is_uploaded_target": True,
    }


def _reference_price(row: dict[str, Any]) -> float | None:
    if _is_gem_phase(row):
        return None
    ref = row.get("_csqaq_price") or {}
    values = [
        _as_float(ref.get("buff_sell_price")),
        _as_float(ref.get("yyyp_sell_price")),
    ]
    usable = [value for value in values if value and value > 0]
    return min(usable) if usable else None


def _is_gem_phase(row: dict[str, Any]) -> bool:
    paint_index = row.get("paint_index")
    try:
        if int(paint_index) in {415, 416, 568}:
            return True
    except (TypeError, ValueError):
        pass
    item = (row.get("raw") or {}).get("item") or {}
    phase = str(item.get("phase") or "").lower()
    return any(name in phase for name in ("ruby", "sapphire", "emerald"))


def _is_fixed_price_listing(row: dict[str, Any]) -> bool:
    listing_type = str(row.get("type") or "").strip().lower()
    if listing_type == "auction":
        return False
    return listing_type in ("", "buy_now", "screenshot")


def _build_exits(price_row: dict[str, Any]) -> list[ExitQuote]:
    exits: list[ExitQuote] = []
    for venue, key, fee, days, is_buy in (
        ("BUFF挂单", "buff_sell_price", 0.01, 7, False),
        ("BUFF求购", "buff_buy_price", 0.01, 0, True),
        ("悠悠挂单", "yyyp_sell_price", 0.01, 7, False),
        ("悠悠求购", "yyyp_buy_price", 0.01, 0, True),
    ):
        value = _as_float(price_row.get(key))
        if value:
            exits.append(ExitQuote(venue=venue, sell_price_cny=value, fee_rate=fee, is_buy_order=is_buy, expected_holding_days=days))
    return exits


async def _enrich_rows(rows: list[dict[str, Any]], inp: AgentChatInput, warnings: list[str]) -> tuple[list[dict[str, Any]], float]:
    if not rows:
        return [], 6.8

    try:
        fx_data = await FXClient().get_usd_cny()
        usd_cny = float(fx_data.get("rate") or 6.8)
    except Exception as exc:
        usd_cny = 6.8
        warnings.append(f"汇率获取失败，临时用 6.8 估算：{exc}")

    price_map: dict[str, Any] = {}
    if inp.use_csqaq:
        names = sorted({str(row.get("market_hash_name")) for row in rows if row.get("market_hash_name")})
        if names:
            try:
                prices = await CSQAQClient().prices_by_market_hash_names(names)
                price_map = prices.get("normalized") or {}
                missing = prices.get("missing") or []
                if missing:
                    warnings.append(f"CSQAQ 有 {len(missing)} 个名称未命中。")
            except Exception as exc:
                warnings.append(f"CSQAQ 补价失败：{exc}")

    seen: set[str] = set()
    enriched: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        listing_id = str(row.get("listing_id") or f"agent-{index}")
        if listing_id in seen:
            continue
        seen.add(listing_id)
        row["_rowId"] = listing_id
        name = str(row.get("market_hash_name") or "")
        is_gem = _is_gem_phase(row)
        fixed_price = _is_fixed_price_listing(row)
        price_usd = _as_float(row.get("price_usd"))
        if not fixed_price:
            row["_price_note"] = "拍卖当前价/出价不等于可买入价，已跳过利润和 ROI 计算。"
        if name in price_map and not is_gem:
            row["_csqaq_price"] = price_map[name]
        elif is_gem:
            row["_price_note"] = "宝石相位未使用普通 Doppler/Gamma 底价。"

        reference = _reference_price(row)
        if reference:
            row["pattern"] = evaluate_template_listing(
                market_hash_name=name,
                paint_seed=row.get("paint_seed"),
                paint_index=row.get("paint_index"),
                price_usd=price_usd if fixed_price else None,
                reference_price_cny=reference,
                usd_cny=usd_cny,
            )
        else:
            row["pattern"] = classify_pattern(
                market_hash_name=name,
                paint_seed=row.get("paint_seed"),
                paint_index=row.get("paint_index"),
            )

        exits = [] if is_gem or not fixed_price else _build_exits(row.get("_csqaq_price") or {})
        if exits and price_usd:
            try:
                opportunity = OpportunityInput(
                    item_name=name or "unknown listing",
                    csfloat_price_usd=price_usd,
                    usd_cny=usd_cny,
                    funding_mode=FundingMode.balance,
                    exits=exits,
                    target_min_profit_cny=2000,
                    target_min_roi=0.03,
                    max_holding_days=14,
                )
                row["_calc"] = evaluate_opportunity(opportunity).model_dump()
            except Exception as exc:
                row["_calcError"] = str(exc)
        enriched.append(row)

    uploaded = [row for row in enriched if row.get("_is_uploaded_target")]
    scanned = [row for row in enriched if not row.get("_is_uploaded_target")]
    scanned.sort(key=_row_sort_key, reverse=True)
    return (uploaded + scanned)[: inp.max_candidates], usd_cny


def _row_sort_key(row: dict[str, Any]) -> tuple[float, float, float]:
    calc = ((row.get("_calc") or {}).get("best") or {})
    profit = _as_float(calc.get("net_profit_cny")) or -999999.0
    roi = _as_float(calc.get("roi_on_cost")) or -999.0
    pattern = row.get("pattern") or {}
    premium = (pattern.get("premium") or {}).get("premium_rate")
    premium_score = -float(premium) if premium is not None else -999.0
    return profit, roi, premium_score


def _alert_label(row: dict[str, Any]) -> str:
    pattern = row.get("pattern") or {}
    premium = pattern.get("premium") or {}
    level = premium.get("alert_level")
    if level == "instant_alert":
        return "大漏"
    if level == "watch_alert":
        return "提醒"
    if level == "label_only":
        return "仅标注"
    if pattern.get("is_tracked"):
        return "模板入档"
    return "普通"


def _pattern_label(row: dict[str, Any]) -> str:
    best = ((row.get("pattern") or {}).get("best") or {})
    if not best:
        return "-"
    tier = best.get("tier") or "IN"
    if best.get("starred"):
        return f"{tier} star"
    return str(tier)


def _fmt_cny(value: Any) -> str:
    number = _as_float(value)
    return "-" if number is None else f"¥{number:,.0f}"


def _fmt_usd(value: Any) -> str:
    number = _as_float(value)
    return "-" if number is None else f"${number:,.2f}"


def _reprice_for_funding(row: dict[str, Any], mode: FundingMode, settings: dict[str, Any]) -> str | None:
    price_usd = _as_float(row.get("price_usd"))
    calc = ((row.get("_calc") or {}).get("best") or {})
    net_receive = _as_float(calc.get("net_receive_cny"))
    sell_price = _as_float(calc.get("sell_price_cny"))
    sale_fee = calc.get("sale_fee_rate")
    holding_days = calc.get("expected_holding_days")
    if not price_usd or not net_receive:
        return None
    usd_cny = _as_float(settings.get("usd_cny")) or _as_float(calc.get("usd_cny")) or 6.8
    fee_rate = settings.get("deposit_fee_rate")
    fixed_usd = settings.get("deposit_fixed_usd")
    paid_usd = paid_usd_for_input(price_usd, mode, fee_rate, fixed_usd)
    total_cost = paid_usd * usd_cny
    profit = net_receive - total_cost
    roi = profit / total_cost if total_cost else 0.0
    verdict, _ = verdict_for(
        profit,
        roi,
        float(holding_days or settings.get("hold_days") or 7),
        min_profit=2000,
        min_roi=0.03,
        max_days=14,
    )
    current_cost = _as_float(calc.get("total_cost_cny"))
    current_profit = _as_float(calc.get("net_profit_cny"))
    delta_cost = total_cost - current_cost if current_cost is not None else None
    delta_profit = profit - current_profit if current_profit is not None else None
    mode_name = "信用卡充值" if mode == FundingMode.credit_card else "ACH 充值" if mode == FundingMode.ach else "余额支付"
    parts = [
        f"按{mode_name}重算：",
        f"实际入金约 {_fmt_usd(paid_usd)}，成本约 {_fmt_cny(total_cost)}。",
        f"按当前最佳出口 {(_fmt_cny(sell_price) if sell_price else '-')}，净利润约 {_fmt_cny(profit)}，ROI {roi * 100:.2f}%。",
        f"判断：{verdict}",
    ]
    if delta_cost is not None and delta_profit is not None:
        parts.append(f"相对当前算法：成本 {delta_cost:+,.0f} CNY，利润 {delta_profit:+,.0f} CNY。")
    if mode == FundingMode.credit_card:
        parts.append("结论：信用卡会吃掉一截利润；这种本来就只有几百到一千利润的单子，要更保守，别按余额利润去接。")
    return "\n".join(parts)


def _context_followup_answer(inp: AgentChatInput, usd_cny: float) -> str | None:
    rows = _context_rows(inp)
    if not rows or not _should_answer_from_context(inp):
        return None
    row = next((item for item in rows if item.get("_is_uploaded_target")), rows[0])
    name = row.get("market_hash_name") or "上一条候选"
    price = _fmt_usd(row.get("price_usd"))
    seed = row.get("paint_seed")
    phase = row.get("phase") or "-"
    calc = ((row.get("_calc") or {}).get("best") or {})
    profit = _fmt_cny(calc.get("net_profit_cny"))
    roi_raw = _as_float(calc.get("roi_on_cost"))
    roi = "-" if roi_raw is None else f"{roi_raw * 100:.2f}%"
    pattern = _pattern_label(row)
    lines = [
        f"按刚才这条看：{name}",
        f"价格 {price} / seed {seed if seed is not None else '-'} / phase {phase} / 模板 {pattern}",
    ]
    if calc:
        lines.append(f"估算利润 {profit} / ROI {roi}。")
    msg = (inp.message or "").lower()
    requested_mode = _requested_funding_mode(inp.message)
    if requested_mode:
        funding_answer = _reprice_for_funding(row, requested_mode, _context_settings(inp))
        if funding_answer:
            lines.append(funding_answer)
    if any(token in msg for token in ("差", "太薄", "都很", "pass", "不接", "值吗", "值不值")):
        ranked: list[tuple[float, dict[str, Any]]] = []
        for item in rows:
            best = ((item.get("_calc") or {}).get("best") or {})
            profit_value = _as_float(best.get("net_profit_cny")) or 0.0
            roi_value = _as_float(best.get("roi_on_cost")) or 0.0
            score = profit_value + roi_value * 10000
            ranked.append((score, item))
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        positive = [
            item
            for _, item in ranked
            if _as_float(((item.get("_calc") or {}).get("best") or {}).get("net_profit_cny")) and _as_float(((item.get("_calc") or {}).get("best") or {}).get("net_profit_cny")) > 0
        ]
        if not positive:
            lines.append("结论：是，当前这批基本都不值得接；没有稳定正收益出口，先别硬上。")
        else:
            best_item = positive[0]
            best_calc = ((best_item.get("_calc") or {}).get("best") or {})
            best_profit = _fmt_cny(best_calc.get("net_profit_cny"))
            best_roi_raw = _as_float(best_calc.get("roi_on_cost"))
            best_roi = "-" if best_roi_raw is None else f"{best_roi_raw * 100:.2f}%"
            if len(positive) <= 2:
                lines.append(f"结论：整体偏差，只剩 {len(positive)} 条勉强为正；最好的是 {_fmt_usd(best_item.get('price_usd'))}，利润 {best_profit} / ROI {best_roi}，也不算舒服。")
            else:
                lines.append(f"结论：不是全烂，但利润很薄；最好一条约 {best_profit} / ROI {best_roi}，更适合标注观察，不适合重仓。")
    if "蓝宝石" in (inp.message or ""):
        is_sapphire = row.get("paint_index") == 416 or "sapphire" in str(phase).lower()
        lines.append("相位判断：" + ("是蓝宝石。" if is_sapphire else "不像蓝宝石；如果截图/CSFloat 标的是 Sapphire，建议再发完整卡片让我重新识别。"))
    lines.append(f"汇率按 {usd_cny:.4f} 估算。")
    return "\n".join(lines)


async def _openai_context_followup_answer(inp: AgentChatInput, warnings: list[str]) -> tuple[str | None, str | None]:
    rows = _context_rows(inp)
    if not rows or not _should_answer_from_context(inp):
        return None, None
    if _requested_funding_mode(inp.message):
        return _context_followup_answer(inp, (_context_settings(inp).get("usd_cny") or 6.8)), None
    if not os.getenv("OPENAI_API_KEY"):
        return _context_followup_answer(inp, 6.8), None
    try:
        from openai import OpenAI
    except ImportError:
        warnings.append("OpenAI SDK 未安装，已改用本地上下文估算。")
        return _context_followup_answer(inp, 6.8), None

    model = inp.model or os.getenv("OPENAI_AGENT_MODEL") or os.getenv("OPENAI_MODEL") or "gpt-5.5"
    row_summaries = []
    for row in rows[:8]:
        calc = ((row.get("_calc") or {}).get("best") or {})
        row_summaries.append(
            {
                "market_hash_name": row.get("market_hash_name"),
                "price_usd": row.get("price_usd"),
                "float_value": row.get("float_value"),
                "paint_seed": row.get("paint_seed"),
                "paint_index": row.get("paint_index"),
                "phase": row.get("phase"),
                "is_uploaded_target": row.get("_is_uploaded_target"),
                "pattern": ((row.get("pattern") or {}).get("best") or {}),
                "profit_cny": calc.get("net_profit_cny"),
                "roi": calc.get("roi_on_cost"),
                "verdict": calc.get("verdict"),
                "breakeven_sell_price_cny": calc.get("breakeven_sell_price_cny"),
            }
        )
    instructions = (
        "你是一个 CS2 找货分析助手。只根据提供的最近对话和候选摘要回答，不要假装看到了未提供的数据。"
        "如果用户追问 bid/接价/多少钱，给出保守区间和依据；如果信息不足，直接说缺什么。"
        "回答要短，优先针对用户当前这句话。"
    )
    payload = {
        "current_user_message": inp.message,
        "recent_chat": _recent_text_context(inp),
        "settings": _context_settings(inp),
        "current_candidates": row_summaries,
    }
    kwargs: dict[str, Any] = {
        "model": model,
        "instructions": instructions,
        "input": json.dumps(payload, ensure_ascii=False),
        "max_output_tokens": 800,
    }
    effort = os.getenv("OPENAI_REASONING_EFFORT", "low").strip()
    if effort:
        kwargs["reasoning"] = {"effort": effort}
    try:
        response = OpenAI().responses.create(**kwargs)
        return _extract_response_text(response) or _context_followup_answer(inp, 6.8), model
    except Exception as exc:
        warnings.append(f"上下文回答失败，已改用本地估算：{exc}")
        return _context_followup_answer(inp, 6.8), None


def _answer_for_rows(rows: list[dict[str, Any]], extracted: dict[str, Any], queries: list[str], warnings: list[str], usd_cny: float) -> str:
    lines: list[str] = []
    if extracted:
        name = extracted.get("market_hash_name") or extracted.get("item_name_query") or "未识别名称"
        price = _fmt_usd(extracted.get("price_usd")) if extracted.get("price_usd") else "未看到价格"
        seed = extracted.get("paint_seed")
        lines.append(f"识别：{name} / {price} / seed {seed if seed is not None else '-'}")
    lines.append(f"扫描：{', '.join(queries[:6]) if queries else '未指定'}，汇率按 {usd_cny:.4f} 估算。")

    if not rows:
        lines.append("结论：暂时没有拿到可分析 listing。可以换更完整的饰品名，或上传只包含 CSFloat 卡片的截图。")
        if warnings:
            lines.append("提示：" + "；".join(dict.fromkeys(warnings[-3:])))
        return "\n".join(lines)

    uploaded = next((row for row in rows if row.get("_is_uploaded_target")), None)
    market_rows = [row for row in rows if not row.get("_is_uploaded_target")]
    if uploaded:
        screenshot_price = _as_float(uploaded.get("price_usd"))
        floor_price = min((_as_float(row.get("price_usd")) for row in market_rows), default=None)
        calc = ((uploaded.get("_calc") or {}).get("best") or {})
        profit = _as_float(calc.get("net_profit_cny"))
        roi_raw = _as_float(calc.get("roi_on_cost"))
        roi_text = "-" if roi_raw is None else f"{roi_raw * 100:.2f}%"
        if floor_price and screenshot_price:
            diff = (screenshot_price - floor_price) / floor_price
            lines.append(f"截图这条：{_fmt_usd(screenshot_price)}；同款扫描最低约 {_fmt_usd(floor_price)}，差 {diff * 100:+.1f}%。")
        if profit is not None:
            lines.append(f"截图估算：利润 {_fmt_cny(profit)} / ROI {roi_text} / {_alert_label(uploaded)}。")
        else:
            lines.append(f"截图估算：{_alert_label(uploaded)}，暂时缺少稳定出口价。")

    top = (market_rows if uploaded else rows)[: min(5, len(market_rows if uploaded else rows))]
    if not top:
        if warnings:
            lines.append("提示：" + "；".join(dict.fromkeys(warnings[-4:])))
        return "\n".join(lines)

    best = top[0]
    best_calc = ((best.get("_calc") or {}).get("best") or {})
    best_profit = _as_float(best_calc.get("net_profit_cny"))
    best_alert = _alert_label(best)
    if uploaded:
        lines.append("同款候选：")
    elif best_profit is not None and best_profit > 0:
        lines.append(f"结论：优先看第 1 条，{best_alert}，估算净利润 {_fmt_cny(best_profit)}。")
    else:
        lines.append(f"结论：先标注观察，第 1 条是 {best_alert}，但当前没有稳定正收益出口价。")

    if not uploaded:
        lines.append("候选：")
    for idx, row in enumerate(top, 1):
        calc = ((row.get("_calc") or {}).get("best") or {})
        profit = _fmt_cny(calc.get("net_profit_cny"))
        roi_raw = _as_float(calc.get("roi_on_cost"))
        roi = "-" if roi_raw is None else f"{roi_raw * 100:.2f}%"
        premium = (((row.get("pattern") or {}).get("premium") or {}).get("premium_percent"))
        premium_text = "-" if premium is None else f"{float(premium):.1f}%"
        lines.append(
            f"{idx}. {_alert_label(row)} / 模板 {_pattern_label(row)} / {_fmt_usd(row.get('price_usd'))} / "
            f"利润 {profit} / ROI {roi} / 溢价 {premium_text} / seed {row.get('paint_seed') if row.get('paint_seed') is not None else '-'}"
        )

    if warnings:
        lines.append("提示：" + "；".join(dict.fromkeys(warnings[-4:])))
    return "\n".join(lines)


def _quote_sheet_row_for_agent(row: dict[str, Any]) -> dict[str, Any]:
    listing_type = row.get("listing_type")
    is_auction = str(listing_type or "").lower() == "auction"
    out = {
        "listing_id": row.get("listing_id") or f"quote-{row.get('rank')}",
        "type": listing_type,
        "price_usd": row.get("price_usd"),
        "market_hash_name": row.get("market_hash_name"),
        "float_value": row.get("float_value"),
        "paint_seed": row.get("paint_seed"),
        "paint_index": row.get("paint_index"),
        "phase": row.get("phase"),
        "image_url": row.get("image_url"),
        "url": row.get("listing_url"),
        "pattern": row.get("pattern"),
        "_rowId": row.get("listing_id") or f"quote-{row.get('rank')}",
        "_source_query": row.get("query") or "full knives/gloves",
        "_csqaq_price": row.get("reference"),
        "_quote_action": row.get("action"),
        "_quote_price_source": row.get("price_source"),
    }
    if is_auction:
        out["_bid"] = row.get("bid")
        out["_bidCalc"] = row.get("calculation")
    else:
        out["_calc"] = row.get("calculation")
    if row.get("missing_reason"):
        out["_calcError"] = row.get("missing_reason")
    return out


def _quote_sheet_answer(result: Any) -> str:
    summary = result.summary
    rows = result.opportunities[:5]
    lines = [
        "扫描：全盘刀和手套 default watchlist。",
        f"范围：{summary.get('items')} 个市场名，实际扫到 {summary.get('scanned_listings')} 条 listing，返回 {summary.get('returned_opportunities')} 条候选。",
        "说明：这是只读报价单扫描，普通 listing 和 auction bid 分开计算；缺出口价的行不会硬判 A/B。",
    ]
    counts = summary.get("action_counts") or {}
    lines.insert(
        1,
        f"Planned {summary.get('planned_items', summary.get('items'))}/{summary.get('items')} market names with concurrency {summary.get('concurrency')}.",
    )
    if counts:
        lines.append(f"分布：{', '.join(f'{k} {v}' for k, v in counts.items())}")
    if not rows:
        lines.append("结论：这次没有筛出可展示候选；优先检查 CSFloat/CSQAQ 权限、价格区间和 watchlist 设置。")
        return "\n".join(lines)
    lines.append("Top 候选：")
    for index, row in enumerate(rows, start=1):
        profit = row.get("best_profit_cny")
        roi = row.get("best_roi")
        profit_text = "-" if profit is None else f"¥{float(profit):,.0f}"
        roi_text = "-" if roi is None else f"{float(roi) * 100:.2f}%"
        lines.append(
            f"{index}. {row.get('action')} / {row.get('market_hash_name')} / ${row.get('price_usd')} / "
            f"利润 {profit_text} / ROI {roi_text} / {row.get('price_source')} / seed {row.get('paint_seed')}"
        )
    return "\n".join(lines)


def _quote_sheet_answer(result: Any) -> str:
    summary = result.summary
    rows = result.opportunities[:5]
    reference_hits = int(summary.get("reference_hits") or 0)
    reference_names = int(summary.get("reference_names") or 0)
    lines = [
        "Scan: full knife/glove default watchlist.",
        f"Planned {summary.get('planned_items', summary.get('items'))}/{summary.get('items')} market names with concurrency {summary.get('concurrency')}.",
        f"CSFloat: scanned {summary.get('scanned_listings')} listings, returned {summary.get('returned_opportunities')} display candidates.",
        f"CSQAQ reference: {reference_hits}/{reference_names} market names matched.",
        "Read-only: fixed listings and auction bids are calculated separately; rows without exit/reference prices are not forced into A/B.",
    ]
    counts = summary.get("action_counts") or {}
    if counts:
        lines.append(f"Actions: {', '.join(f'{k} {v}' for k, v in counts.items())}")
    if not rows:
        if reference_hits:
            lines.append("Result: references were available, but nothing reached the A/B/watch thresholds in this pass.")
        else:
            lines.append("Result: no display candidate. Check CSFloat rate limits and CSQAQ reference availability.")
        if result.warnings:
            lines.append("Warnings: " + " ; ".join(str(item) for item in result.warnings[:5]))
        return "\n".join(lines)
    lines.append("Top candidates:")
    for index, row in enumerate(rows, start=1):
        profit = row.get("best_profit_cny")
        roi = row.get("best_roi")
        profit_text = "-" if profit is None else f"CNY {float(profit):,.0f}"
        roi_text = "-" if roi is None else f"{float(roi) * 100:.2f}%"
        ref_state = "ref" if row.get("reference") else "no-ref"
        lines.append(
            f"{index}. {row.get('action')} / {row.get('market_hash_name')} / ${row.get('price_usd')} / "
            f"profit {profit_text} / ROI {roi_text} / {row.get('price_source')} / {ref_state} / seed {row.get('paint_seed')}"
        )
    return "\n".join(lines)


async def _quote_sheet_agent_response(inp: AgentChatInput, extracted: dict[str, Any], warnings: list[str], model_used: str | None) -> AgentChatResponse:
    result = await generate_quote_sheet(
        QuoteSheetRequest(
            watchlist="default",
            top_n=max(1, min(inp.max_candidates, 50)),
            scan_depth=max(1, min(inp.scan_depth, 50)),
            use_csqaq=inp.use_csqaq,
            include_bid_scan=False,
            concurrency=1,
        )
    )
    rows = [_quote_sheet_row_for_agent(row) for row in result.opportunities]
    if result.warnings:
        warnings.extend(str(item) for item in result.warnings[:8])
    return AgentChatResponse(
        mode=AgentMode.api,
        answer=_quote_sheet_answer(result),
        model=model_used,
        extracted=extracted,
        actions=[
            AgentAction(
                type="quote_sheet",
                label="Full knife/glove quote sheet",
                payload={"summary": result.summary, "watchlist": "default"},
            ),
            AgentAction(type="import_rows", label=f"Loaded {len(rows)} rows", payload={"count": len(rows)}),
        ],
        rows=rows,
        warnings=warnings,
    )


def _codex_bridge_response(inp: AgentChatInput) -> AgentChatResponse:
    enabled = os.getenv("CODEX_BRIDGE_ENABLED", "").strip() == "1"
    if not enabled:
        return AgentChatResponse(
            mode=AgentMode.codex_bridge,
            bridge_status="disabled",
            answer=(
                "Codex Bridge 入口先保留着，但现在还没接进来。\n"
                "当前先用 API 模式处理截图、搜索和模板分析；Bridge 真正接入时会单独做成可配置项。"
            ),
            actions=[
                AgentAction(
                    type="bridge_status",
                    label="Codex Bridge disabled",
                    detail="Set CODEX_BRIDGE_ENABLED=1 only after the guarded bridge implementation is configured.",
                )
            ],
        )
    return AgentChatResponse(
        mode=AgentMode.codex_bridge,
        bridge_status="guarded_stub",
        answer=(
            "Codex Bridge 开关已经打开，但网页到 Codex 的转交还没实现。\n"
            "先用 API 模式完成截图、搜索和模板分析。"
        ),
        actions=[AgentAction(type="bridge_status", label="Guarded stub")],
    )


async def run_agent_chat(inp: AgentChatInput) -> AgentChatResponse:
    if inp.mode == AgentMode.codex_bridge:
        return _codex_bridge_response(inp)

    warnings: list[str] = []
    model_used: str | None = None
    extracted: dict[str, Any] = {}
    if inp.image_data_url:
        try:
            extracted, model_used = await _extract_listing_from_image(inp, warnings)
        except Exception as exc:
            warnings.append(f"截图识别失败：{exc}")

    context_answer, context_model = await _openai_context_followup_answer(inp, warnings) if not extracted else (None, None)
    model_used = model_used or context_model
    queries = _queries_for_request(inp, extracted)
    if context_answer and not queries:
        return AgentChatResponse(
            mode=AgentMode.api,
            answer=context_answer,
            model=model_used,
            extracted=extracted,
            warnings=warnings,
        )
    if context_answer and not extracted and not _wants_context_refresh(inp.message):
        return AgentChatResponse(
            mode=AgentMode.api,
            answer=context_answer,
            model=model_used,
            extracted=extracted,
            warnings=warnings,
        )
    if not queries:
        return AgentChatResponse(
            mode=AgentMode.api,
            answer="先输入一个饰品名、扫描指令，或上传一张 CSFloat 截图。",
            model=model_used,
            extracted=extracted,
            warnings=warnings,
        )

    if not extracted and queries == DEFAULT_SCAN_QUERIES:
        return await _quote_sheet_agent_response(inp, extracted, warnings, model_used)

    candidates = await _resolve_candidates(queries, warnings)
    rows = await _scan_candidates(candidates, inp.scan_depth, warnings)
    context_targets = [row for row in _context_rows(inp) if row.get("_is_uploaded_target")]
    if context_targets:
        rows = context_targets + rows
    screenshot = _screenshot_row(extracted)
    if screenshot:
        rows.insert(0, screenshot)

    enriched, usd_cny = await _enrich_rows(rows, inp, warnings)
    answer = _answer_for_rows(enriched, extracted, queries, warnings, usd_cny)
    if context_answer and not extracted:
        answer = context_answer + "\n\n同款刷新：\n" + answer
    actions = [
        AgentAction(type="scan_queries", label="Scanned queries", payload={"queries": queries}),
        AgentAction(type="import_rows", label=f"Loaded {len(enriched)} rows", payload={"count": len(enriched)}),
    ]
    return AgentChatResponse(
        mode=AgentMode.api,
        answer=answer,
        model=model_used,
        extracted=extracted,
        actions=actions,
        rows=enriched,
        warnings=warnings,
    )
