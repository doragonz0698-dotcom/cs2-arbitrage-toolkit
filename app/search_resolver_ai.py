from __future__ import annotations

import json
import os
import re
from typing import Any

from pydantic import ValidationError

from .adapters.csqaq import CSQAQClient
from .models import ResolverCandidate
from .presets import (
    candidates_from_csqaq_suggestions,
    infer_phase_from_text,
    paint_index_from_phase,
    phase_from_paint_index,
    resolve_csfloat_candidates,
)


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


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
        return json.dumps(
            {
                "status": data.get("status"),
                "output_types": [x.get("type") for x in data.get("output", []) if isinstance(x, dict)],
                "usage": data.get("usage"),
            },
            ensure_ascii=False,
        )
    return str(response)


def _json_from_text(text: str) -> dict[str, Any]:
    stripped = text.strip()
    stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
    stripped = re.sub(r"\s*```$", "", stripped)
    try:
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start >= 0 and end > start:
        parsed = json.loads(stripped[start : end + 1])
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("OpenAI resolver did not return valid JSON.")


def _candidate_to_query(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "label": candidate.get("label") or candidate.get("market_hash_name"),
        "market_hash_name": candidate.get("market_hash_name"),
        "listing_type": candidate.get("listing_type") or "any",
        "sort_by": candidate.get("sort_by") or "lowest_price",
        "limit": min(max(int(candidate.get("limit") or 50), 1), 50),
        "paint_index": candidate.get("paint_index"),
        "paint_seed": candidate.get("paint_seed"),
        "phase_filter": candidate.get("phase_contains") or "",
        "notes": candidate.get("reason") or "",
    }


def _clean_candidate(row: dict[str, Any]) -> dict[str, Any] | None:
    if not isinstance(row, dict):
        return None
    data = dict(row)
    if "phase_filter" in data and "phase_contains" not in data:
        data["phase_contains"] = data.pop("phase_filter")
    for key in ("paint_index", "paint_seed"):
        if data.get(key) in ("", "null"):
            data[key] = None
    if not data.get("phase_contains"):
        data["phase_contains"] = phase_from_paint_index(data.get("paint_index")) or infer_phase_from_text(
            " ".join(str(data.get(key) or "") for key in ("label", "market_hash_name", "reason"))
        )
    if data.get("paint_index") in (None, "") and data.get("phase_contains"):
        data["paint_index"] = paint_index_from_phase(data.get("market_hash_name"), data.get("phase_contains"))
    data.setdefault("listing_type", "any")
    data.setdefault("sort_by", "lowest_price")
    data.setdefault("limit", 50)
    data.setdefault("confidence", 0.0)
    try:
        candidate = ResolverCandidate(**data)
    except ValidationError:
        return None
    return candidate.model_dump()


def _normalize_result(data: dict[str, Any], *, input_text: str, resolver: str) -> dict[str, Any]:
    raw_candidates = data.get("candidates")
    if raw_candidates is None and isinstance(data.get("queries"), list):
        raw_candidates = data["queries"]
    if not isinstance(raw_candidates, list):
        raw_candidates = []

    candidates: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for row in raw_candidates:
        cleaned = _clean_candidate(row)
        if not cleaned:
            continue
        key = (
            cleaned.get("market_hash_name"),
            cleaned.get("paint_index"),
            cleaned.get("paint_seed"),
            cleaned.get("phase_contains"),
            cleaned.get("wear"),
        )
        if key in seen:
            continue
        seen.add(key)
        candidates.append(cleaned)
        if len(candidates) >= 8:
            break

    warning = data.get("warning")
    if not warning and isinstance(data.get("warnings"), list) and data["warnings"]:
        warning = "; ".join(str(x) for x in data["warnings"] if x)
    needs_clarification = bool(data.get("needs_clarification"))
    if candidates and max(float(c.get("confidence") or 0) for c in candidates) < 0.65:
        needs_clarification = True
    if not candidates:
        needs_clarification = True

    first = candidates[0] if candidates else {}
    return {
        "query": data.get("query") or input_text,
        "input": input_text,
        "resolver": resolver,
        "candidates": candidates,
        "queries": [_candidate_to_query(c) for c in candidates],
        "needs_clarification": needs_clarification,
        "warning": warning,
        "warnings": [warning] if warning else [],
        "confidence": first.get("confidence"),
        "display": data.get("display") or data.get("explain") or first.get("label") or "",
        "market_hash_name": first.get("market_hash_name"),
        "paint_index": first.get("paint_index"),
        "paint_seed": first.get("paint_seed"),
        "phase_filter": first.get("phase_contains") or "",
        "listing_type": first.get("listing_type") or "any",
        "sort_by": first.get("sort_by") or "lowest_price",
        "limit": first.get("limit") or 50,
    }


def _local_fallback(input_text: str, reason: str | None = None) -> dict[str, Any]:
    local = resolve_csfloat_candidates(input_text)
    if reason:
        prior = local.get("warning")
        local["warning"] = f"OpenAI resolver unavailable; used local resolver: {reason}" + (f" | {prior}" if prior else "")
    result = _normalize_result(local, input_text=input_text, resolver="local_fallback")
    return result


def _has_strong_local_candidate(result: dict[str, Any]) -> bool:
    candidates = result.get("candidates") or []
    if not candidates or result.get("needs_clarification"):
        return False
    return max(float(candidate.get("confidence") or 0) for candidate in candidates) >= 0.9


async def _library_fallback(input_text: str, reason: str | None = None) -> dict[str, Any]:
    local = resolve_csfloat_candidates(input_text)
    if local.get("candidates"):
        if reason:
            prior = local.get("warning")
            local["warning"] = f"OpenAI resolver unavailable; used local resolver: {reason}" + (f" | {prior}" if prior else "")
        return _normalize_result(local, input_text=input_text, resolver="local_fallback")

    warnings: list[str] = []
    candidates: list[dict[str, Any]] = []
    resolver = "local_fallback"
    try:
        goods = await CSQAQClient().search_good_ids(input_text, limit=8)
        candidates = candidates_from_csqaq_suggestions(input_text, goods.get("suggestions") or [])
        resolver = goods.get("source") or "csqaq_good_id"
    except Exception as exc:
        warnings.append(f"CSQAQ goods search unavailable: {exc}")

    if not candidates:
        try:
            suggestions = await CSQAQClient().search_suggest(input_text, limit=8)
            candidates = candidates_from_csqaq_suggestions(input_text, suggestions.get("suggestions") or [])
            resolver = suggestions.get("source") or "csqaq_suggest"
        except Exception as exc:
            warnings.append(f"CSQAQ suggest unavailable: {exc}")

    if candidates:
        data = {
            "query": input_text,
            "candidates": candidates,
            "needs_clarification": len(candidates) > 1,
            "warning": None,
        }
        result = _normalize_result(data, input_text=input_text, resolver=resolver)
        if reason:
            result["warnings"] = [f"OpenAI resolver unavailable; used item library: {reason}"]
            result["warning"] = result["warnings"][0]
        return result

    if reason:
        prior = local.get("warning")
        local["warning"] = f"OpenAI resolver unavailable; used local resolver: {reason}" + (f" | {prior}" if prior else "")
    if warnings:
        local["warnings"] = [*(local.get("warnings") or []), *warnings]
        local["warning"] = local.get("warning") or "; ".join(warnings)
    return _normalize_result(local, input_text=input_text, resolver="local_fallback")


async def resolve_search_with_ai(input_text: str, *, allow_fallback: bool = True) -> dict[str, Any]:
    local = resolve_csfloat_candidates(input_text)
    if _has_strong_local_candidate(local):
        return _normalize_result(local, input_text=input_text, resolver="local_rule")

    if not os.getenv("OPENAI_API_KEY"):
        if allow_fallback:
            return await _library_fallback(input_text, "OPENAI_API_KEY not configured")
        raise RuntimeError("No OPENAI_API_KEY configured")

    try:
        from openai import OpenAI
    except ImportError as exc:
        if allow_fallback:
            return await _library_fallback(input_text, "OpenAI SDK not installed")
        raise RuntimeError("OpenAI SDK is not installed. Run: pip install -r requirements.txt") from exc

    model = os.getenv("OPENAI_RESOLVER_MODEL") or os.getenv("OPENAI_MODEL") or "gpt-5.5"
    max_tokens = _env_int("OPENAI_RESOLVER_MAX_OUTPUT_TOKENS", 1800)
    reasoning_effort = os.getenv("OPENAI_REASONING_EFFORT", "low").strip() or None

    instructions = """
You are a CS2 Steam market name resolver for a read-only CSFloat search tool.
Return ONLY valid JSON. No markdown. Do not browse.

Output shape:
{
  "query": "original user query",
  "candidates": [
    {
      "label": "short label",
      "market_hash_name": "exact Steam market hash name",
      "item_family": "knife | gloves | weapon | sticker | unknown",
      "wear": "Factory New | Minimal Wear | Field-Tested | Well-Worn | Battle-Scarred | null",
      "paint_index": null,
      "paint_seed": null,
      "phase_contains": null,
      "listing_type": "any",
      "sort_by": "lowest_price",
      "limit": 50,
      "confidence": 0.0,
      "reason": "short reason"
    }
  ],
  "needs_clarification": false,
  "warning": null
}

Rules:
- Never default unknown items to Butterfly Knife or Gamma Doppler.
- If confidence is low, return plausible candidates with needs_clarification=true.
- If user does not specify glove wear, include common wear candidates: Field-Tested, Minimal Wear, Well-Worn, Battle-Scarred, Factory New.
- Wear aliases: 略磨/MW=Minimal Wear; 久经/FT=Field-Tested; 破损/WW=Well-Worn; 战痕/BS=Battle-Scarred; 崭新/FN/全新=Factory New.
- Do not invent exact float for low-float language.
- 渐变 means Fade, not Gamma Doppler, unless the user explicitly says Gamma/伽马.
- 传说 means Lore, not Doppler.
- 紫外狂潮/紫外线 means Ultraviolet.
- 蓝爪 is common Chinese shorthand for Karambit Doppler Sapphire. Do not treat it as Case Hardened/blue gem unless the user explicitly says 淬火/Case Hardened.
- 绿爪/绿M9/绿蝴蝶 mean Gamma Doppler Emerald for that knife type; return one candidate with paint_index 568 and phase_contains Emerald.
- 红爪/红M9/红蝴蝶 mean Doppler Ruby for that knife type; return one candidate with paint_index 415 and phase_contains Ruby.
- 蓝爪/蓝M9/蓝蝴蝶 mean Doppler Sapphire for that knife type; return one candidate with paint_index 416 and phase_contains Sapphire.
- P1/P2/P3/P4 are separate phase searches. If Gamma/伽马 is present use Gamma Doppler paint indexes 569-572; otherwise use Doppler paint indexes 418-421.
- 淬火/表面淬火 means Case Hardened. Chinese users usually say 淬火 for Case Hardened and 蓝宝石/蓝爪 for Sapphire.
- 蝶刀翡翠 => ★ Butterfly Knife | Gamma Doppler (Factory New), paint_index 568, phase_contains Emerald.
- 爪子伽马p2 => ★ Karambit | Gamma Doppler (Factory New), paint_index 570, phase_contains Phase 2.
- m9蓝宝石 => ★ M9 Bayonet | Doppler (Factory New), paint_index 416, phase_contains Sapphire.
- 蓝9 => ★ M9 Bayonet | Doppler (Factory New), paint_index 416, phase_contains Sapphire.
- 蓝爪 => ★ Karambit | Doppler (Factory New), paint_index 416, phase_contains Sapphire.
- 和服/kimono => ★ Specialist Gloves | Crimson Kimono.
- 潘多拉/pandora => ★ Sport Gloves | Pandora's Box.
- 夜行衣/nocts => ★ Sport Gloves | Nocts.
- Gamma Doppler paint indexes: Emerald 568; Phase 1 569; Phase 2 570; Phase 3 571; Phase 4 572.
- Doppler paint indexes: Ruby 415; Sapphire 416; Black Pearl 417; Phase 1 418; Phase 2 419; Phase 3 420; Phase 4 421.
""".strip()

    client = OpenAI()
    kwargs: dict[str, Any] = {
        "model": model,
        "instructions": instructions,
        "input": f"Resolve this CSFloat search query: {input_text!r}",
        "max_output_tokens": max_tokens,
    }
    if reasoning_effort:
        kwargs["reasoning"] = {"effort": reasoning_effort}

    try:
        response = client.responses.create(**kwargs)
        text = _extract_response_text(response)
        data = _json_from_text(text)
        result = _normalize_result(data, input_text=input_text, resolver="openai")
        if not result["candidates"]:
            raise ValueError("AI resolver returned no usable candidates")
        return result
    except Exception as exc:
        if allow_fallback:
            return await _library_fallback(input_text, str(exc))
        raise
