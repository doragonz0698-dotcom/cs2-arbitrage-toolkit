from __future__ import annotations

import re
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


WEARS: dict[str, tuple[str, ...]] = {
    "Factory New": ("fn", "factory new", "崭新", "全新", "崭新出厂"),
    "Minimal Wear": ("mw", "minimal wear", "略磨", "略有磨损"),
    "Field-Tested": ("ft", "field-tested", "field tested", "久经", "久经沙场"),
    "Well-Worn": ("ww", "well-worn", "well worn", "破损", "破损不堪"),
    "Battle-Scarred": ("bs", "battle-scarred", "battle scarred", "战痕", "战痕累累"),
}

COMMON_GLOVE_WEAR_ORDER = ["Field-Tested", "Minimal Wear", "Well-Worn", "Battle-Scarred", "Factory New"]


@dataclass(frozen=True)
class FamilyAlias:
    canonical: str
    family: str
    aliases: tuple[str, ...]


KNIVES: tuple[FamilyAlias, ...] = (
    FamilyAlias("Butterfly Knife", "knife", ("butterfly", "bfk", "蝶刀", "蝴蝶刀", "蝴蝶")),
    FamilyAlias("Karambit", "knife", ("karambit", "kara", "爪子", "爪刀", "爪")),
    FamilyAlias("M9 Bayonet", "knife", ("m9 bayonet", "m9刺刀", "m9刀", "m9")),
    FamilyAlias("Bayonet", "knife", ("bayonet", "bayo", "刺刀")),
    FamilyAlias("Talon Knife", "knife", ("talon", "锯齿爪", "鲍伊爪", "弯爪")),
    FamilyAlias("Skeleton Knife", "knife", ("skeleton", "骷髅", "骷髅刀")),
    FamilyAlias("Nomad Knife", "knife", ("nomad", "流浪者", "流浪者匕首")),
    FamilyAlias("Stiletto Knife", "knife", ("stiletto", "短剑", "细剑")),
    FamilyAlias("Flip Knife", "knife", ("flip", "折叠", "折刀")),
    FamilyAlias("Huntsman Knife", "knife", ("huntsman", "猎杀者", "猎刀")),
    FamilyAlias("Falchion Knife", "knife", ("falchion", "弯刀")),
    FamilyAlias("Bowie Knife", "knife", ("bowie", "鲍伊")),
    FamilyAlias("Ursus Knife", "knife", ("ursus", "熊刀")),
    FamilyAlias("Classic Knife", "knife", ("classic", "经典")),
    FamilyAlias("Shadow Daggers", "knife", ("shadow daggers", "暗影双匕", "双匕")),
)

GLOVES: tuple[FamilyAlias, ...] = (
    FamilyAlias("Specialist Gloves | Crimson Kimono", "gloves", ("crimson kimono", "kimono", "和服", "深红和服")),
    FamilyAlias("Sport Gloves | Pandora's Box", "gloves", ("pandora's box", "pandora", "潘多拉")),
    FamilyAlias("Sport Gloves | Vice", "gloves", ("vice", "迈阿密", "迈阿密风云")),
    FamilyAlias("Sport Gloves | Hedge Maze", "gloves", ("hedge maze", "树篱", "迷宫")),
    FamilyAlias("Driver Gloves | King Snake", "gloves", ("king snake", "王蛇")),
    FamilyAlias("Sport Gloves | Omega", "gloves", ("omega", "欧米伽")),
    FamilyAlias("Sport Gloves | Superconductor", "gloves", ("superconductor", "超导")),
    FamilyAlias("Sport Gloves | Nocts", "gloves", ("nocts", "night", "\u591c\u884c\u8863")),
)

FINISHES: tuple[dict[str, Any], ...] = (
    {"kind": "marble_fade", "name": "Marble Fade", "phase": None, "paint_index": None, "aliases": ("marble fade", "大理石渐变", "大理石")},
    {"kind": "fade", "name": "Fade", "phase": None, "paint_index": None, "aliases": ("fade", "渐变", "渐变之色")},
    {"kind": "tiger_tooth", "name": "Tiger Tooth", "phase": None, "paint_index": None, "aliases": ("tiger tooth", "虎牙")},
    {"kind": "slaughter", "name": "Slaughter", "phase": None, "paint_index": None, "aliases": ("slaughter", "屠夫")},
    {"kind": "lore", "name": "Lore", "phase": None, "paint_index": None, "aliases": ("lore", "传说")},
    {"kind": "ultraviolet", "name": "Ultraviolet", "phase": None, "paint_index": None, "aliases": ("ultraviolet", "紫外线", "紫外狂潮", "紫外")},
    {"kind": "case_hardened", "name": "Case Hardened", "phase": None, "paint_index": None, "aliases": ("case hardened", "表面淬火", "淬火")},
    {"kind": "gamma", "name": "Gamma Doppler", "phase": "Emerald", "paint_index": 568, "aliases": ("emerald", "翡翠", "绿宝石", "满绿")},
    {"kind": "gamma", "name": "Gamma Doppler", "phase": "Phase 1", "paint_index": 569, "aliases": ("gamma p1", "伽马p1", "伽马1", "gamma phase 1")},
    {"kind": "gamma", "name": "Gamma Doppler", "phase": "Phase 2", "paint_index": 570, "aliases": ("gamma p2", "伽马p2", "伽马2", "gamma phase 2")},
    {"kind": "gamma", "name": "Gamma Doppler", "phase": "Phase 3", "paint_index": 571, "aliases": ("gamma p3", "伽马p3", "伽马3", "gamma phase 3")},
    {"kind": "gamma", "name": "Gamma Doppler", "phase": "Phase 4", "paint_index": 572, "aliases": ("gamma p4", "伽马p4", "伽马4", "gamma phase 4")},
    {"kind": "doppler", "name": "Doppler", "phase": "Ruby", "paint_index": 415, "aliases": ("ruby", "红宝石", "红宝")},
    {"kind": "doppler", "name": "Doppler", "phase": "Sapphire", "paint_index": 416, "aliases": ("sapphire", "蓝宝石", "蓝宝")},
    {"kind": "doppler", "name": "Doppler", "phase": "Black Pearl", "paint_index": 417, "aliases": ("black pearl", "黑珍珠", "黑珍")},
    {"kind": "doppler", "name": "Doppler", "phase": "Phase 1", "paint_index": 418, "aliases": ("doppler p1", "多普勒p1", "多普勒1", "phase 1")},
    {"kind": "doppler", "name": "Doppler", "phase": "Phase 2", "paint_index": 419, "aliases": ("doppler p2", "多普勒p2", "多普勒2", "phase 2")},
    {"kind": "doppler", "name": "Doppler", "phase": "Phase 3", "paint_index": 420, "aliases": ("doppler p3", "多普勒p3", "多普勒3", "phase 3")},
    {"kind": "doppler", "name": "Doppler", "phase": "Phase 4", "paint_index": 421, "aliases": ("doppler p4", "多普勒p4", "多普勒4", "phase 4")},
)

PHASE_BY_PAINT_INDEX: dict[int, str] = {
    415: "Ruby",
    416: "Sapphire",
    417: "Black Pearl",
    418: "Phase 1",
    419: "Phase 2",
    420: "Phase 3",
    421: "Phase 4",
    568: "Emerald",
    569: "Phase 1",
    570: "Phase 2",
    571: "Phase 3",
    572: "Phase 4",
}


def _norm(text: str) -> str:
    value = (text or "").lower().strip()
    value = value.replace("｜", "|")
    value = re.sub(r"[\s_\-]+", " ", value)
    return value


def _contains_alias(query: str, alias: str) -> bool:
    alias_n = _norm(alias)
    if re.search(r"[\u4e00-\u9fff]", alias_n):
        return alias_n in query
    return bool(re.search(r"(^|\W)" + re.escape(alias_n) + r"($|\W)", query)) or alias_n in query


def _compact(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", _norm(text), flags=re.UNICODE)


def phase_from_paint_index(paint_index: int | None) -> str | None:
    if paint_index is None:
        return None
    try:
        return PHASE_BY_PAINT_INDEX.get(int(paint_index))
    except (TypeError, ValueError):
        return None


def paint_index_from_phase(market_hash_name: str | None, phase: str | None) -> int | None:
    phase_key = _norm(phase or "")
    if not phase_key:
        return None
    market = _norm(market_hash_name or "")
    gamma = "gamma doppler" in market
    doppler = "doppler" in market and not gamma
    if phase_key in {"emerald"}:
        return 568
    if phase_key in {"ruby"}:
        return 415
    if phase_key in {"sapphire"}:
        return 416
    if phase_key in {"black pearl"}:
        return 417
    match = re.search(r"(?:phase|p)\s*([1-4])", phase_key)
    if not match:
        return None
    number = int(match.group(1))
    if gamma:
        return 568 + number
    if doppler:
        return 417 + number
    return None


def infer_phase_from_text(text: str) -> str | None:
    q = _norm(text)
    for finish in FINISHES:
        phase = finish.get("phase")
        if not phase:
            continue
        if any(_contains_alias(q, alias) for alias in finish["aliases"]):
            return str(phase)
    return None


def _infer_wear_from_market_hash(name: str) -> str | None:
    match = re.search(r"\((Factory New|Minimal Wear|Field-Tested|Well-Worn|Battle-Scarred)\)", name or "")
    return match.group(1) if match else infer_wear(name)


def _knife_alias_token(knife: FamilyAlias) -> str:
    if knife.canonical == "Karambit":
        return "爪"
    if knife.canonical == "M9 Bayonet":
        return "m9"
    if knife.canonical == "Butterfly Knife":
        return "蝴蝶"
    if knife.canonical == "Talon Knife":
        return "弯爪"
    return _compact(knife.canonical)


def _gem_finish_for_color(raw: str, knife: FamilyAlias | None) -> dict[str, Any] | None:
    q = _compact(raw)
    if not q or re.search(r"(?:^|[^a-z])p[1-4](?:$|[^a-z])", _norm(raw)):
        return None
    has_knife = knife is not None
    if any(token in q for token in ("绿宝石", "绿宝", "翡翠", "emerald")) or (has_knife and "绿" in q):
        return {"kind": "gamma", "name": "Gamma Doppler", "phase": "Emerald", "paint_index": 568, "aliases": ()}
    if any(token in q for token in ("红宝石", "红宝", "ruby")) or (has_knife and "红" in q):
        return {"kind": "doppler", "name": "Doppler", "phase": "Ruby", "paint_index": 415, "aliases": ()}
    if any(token in q for token in ("蓝宝石", "蓝宝", "sapphire")) or (has_knife and "蓝" in q):
        return {"kind": "doppler", "name": "Doppler", "phase": "Sapphire", "paint_index": 416, "aliases": ()}
    return None


def _special_short_query(raw: str) -> list[dict[str, Any]]:
    q = _compact(raw)
    specials: tuple[tuple[tuple[str, ...], str, str, int | None, str | None], ...] = (
        (("蓝9", "蓝m9", "m9蓝宝", "m9蓝宝石"), "M9 Bayonet Sapphire", "★ M9 Bayonet | Doppler (Factory New)", 416, "Sapphire"),
        (("蓝爪", "爪子蓝宝", "爪子蓝宝石", "karambitsapphire"), "Karambit Sapphire", "★ Karambit | Doppler (Factory New)", 416, "Sapphire"),
        (("蓝蝴蝶", "蝴蝶蓝宝", "蝴蝶蓝宝石", "butterflysapphire"), "Butterfly Knife Sapphire", "★ Butterfly Knife | Doppler (Factory New)", 416, "Sapphire"),
    )
    for aliases, label, market_hash_name, paint_index, phase in specials:
        if any(alias.lower() in q for alias in aliases):
            return [
                _candidate(
                    label=label,
                    market_hash_name=market_hash_name,
                    item_family="knife",
                    wear="Factory New",
                    paint_index=paint_index,
                    phase_contains=phase,
                    confidence=0.97,
                    reason="Recognized common Chinese shorthand.",
                )
            ]
    return []


def _cache_lookup_candidates(raw: str) -> list[dict[str, Any]]:
    query = _compact(raw)
    if not query:
        return []
    path = Path("data/csqaq_prices_cache.json")
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    rows = data.get("rows") if isinstance(data, dict) else []
    normalized = data.get("normalized") if isinstance(data, dict) else {}
    candidates: list[tuple[int, dict[str, Any]]] = []

    def add_candidate(market_hash_name: str, label_source: str, score: int) -> None:
        if not market_hash_name:
            return
        candidates.append(
            (
                score,
                _candidate(
                    label=label_source or market_hash_name,
                    market_hash_name=market_hash_name,
                    item_family="unknown",
                    wear=_infer_wear_from_market_hash(market_hash_name),
                    paint_index=None,
                    phase_contains=None,
                    confidence=0.86 if score >= 90 else 0.72,
                    reason="Matched local CSQAQ goods cache.",
                ),
            )
        )

    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, dict):
                continue
            market_hash_name = str(row.get("market_hash_name") or row.get("marketHashName") or "").strip()
            name_cn = str(row.get("name") or row.get("name_cn") or "").strip()
            blob = _compact(" ".join(x for x in (name_cn, market_hash_name) if x))
            if not blob:
                continue
            if query == _compact(name_cn) or query == _compact(market_hash_name):
                add_candidate(market_hash_name, name_cn or market_hash_name, 100)
            elif query in blob:
                add_candidate(market_hash_name, name_cn or market_hash_name, 90)
    elif isinstance(normalized, dict):
        for market_hash_name, row in normalized.items():
            name_cn = str((row or {}).get("name_cn") or "").strip() if isinstance(row, dict) else ""
            blob = _compact(" ".join(x for x in (name_cn, str(market_hash_name)) if x))
            if query and query in blob:
                add_candidate(str(market_hash_name), name_cn or str(market_hash_name), 80)

    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for _, candidate in sorted(candidates, key=lambda item: item[0], reverse=True):
        key = candidate["market_hash_name"]
        if key in seen:
            continue
        seen.add(key)
        out.append(candidate)
        if len(out) >= 8:
            break
    return out


def infer_wear(query: str) -> str | None:
    q = _norm(query)
    for wear, aliases in WEARS.items():
        if any(_contains_alias(q, alias) for alias in aliases):
            return wear
    return None


def _find_family(query: str, families: tuple[FamilyAlias, ...]) -> FamilyAlias | None:
    q = _norm(query)
    for item in families:
        if any(_contains_alias(q, alias) for alias in item.aliases):
            return item
    return None


def _find_finish(query: str) -> dict[str, Any] | None:
    q = _norm(query)
    compact = _compact(query)
    explicit_gamma = any(token in q for token in ("gamma", "伽马"))
    explicit_doppler = any(token in q for token in ("doppler", "多普勒"))
    explicit_plain_fade = any(token in q for token in ("fade", "渐变")) and not explicit_gamma and not explicit_doppler
    candidates = FINISHES
    if explicit_plain_fade:
        candidates = tuple(x for x in FINISHES if x["kind"] in {"marble_fade", "fade"}) + tuple(
            x for x in FINISHES if x["kind"] not in {"marble_fade", "fade"}
        )
    elif explicit_gamma and not explicit_doppler:
        candidates = tuple(x for x in FINISHES if x["kind"] == "gamma") + tuple(x for x in FINISHES if x["kind"] != "gamma")
    elif explicit_doppler and not explicit_gamma:
        candidates = tuple(x for x in FINISHES if x["kind"] == "doppler") + tuple(x for x in FINISHES if x["kind"] != "doppler")

    for finish in candidates:
        if any(_contains_alias(q, alias) for alias in finish["aliases"]):
            return finish

    phase_match = re.search(r"p([1-4])", compact) or re.search(r"phase([1-4])", compact)
    if phase_match:
        number = int(phase_match.group(1))
        if explicit_gamma:
            return {"kind": "gamma", "name": "Gamma Doppler", "phase": f"Phase {number}", "paint_index": 568 + number, "aliases": ()}
        return {"kind": "doppler", "name": "Doppler", "phase": f"Phase {number}", "paint_index": 417 + number, "aliases": ()}

    if explicit_gamma:
        return {"kind": "gamma", "name": "Gamma Doppler", "phase": None, "paint_index": None, "aliases": ()}
    if explicit_doppler:
        return {"kind": "doppler", "name": "Doppler", "phase": None, "paint_index": None, "aliases": ()}
    return None


def _candidate(
    *,
    label: str,
    market_hash_name: str,
    item_family: str,
    wear: str | None,
    paint_index: int | None,
    phase_contains: str | None,
    confidence: float,
    reason: str,
) -> dict[str, Any]:
    if phase_contains is None:
        phase_contains = phase_from_paint_index(paint_index)
    if paint_index is None:
        paint_index = paint_index_from_phase(market_hash_name, phase_contains)
    return {
        "label": label,
        "market_hash_name": market_hash_name,
        "item_family": item_family,
        "wear": wear,
        "paint_index": paint_index,
        "paint_seed": None,
        "phase_contains": phase_contains,
        "listing_type": "any",
        "sort_by": "lowest_price",
        "limit": 50,
        "confidence": round(confidence, 2),
        "reason": reason,
    }


def candidate_from_market_hash_name(
    market_hash_name: str,
    *,
    label: str | None = None,
    confidence: float = 0.72,
    reason: str = "Matched external item name library.",
) -> dict[str, Any] | None:
    name = str(market_hash_name or "").strip()
    if not name:
        return None
    family = "unknown"
    lower = name.lower()
    if "gloves" in lower:
        family = "gloves"
    elif any(knife.canonical.lower() in lower for knife in KNIVES):
        family = "knife"
    phase = infer_phase_from_text(name)
    paint_index = paint_index_from_phase(name, phase)
    return _candidate(
        label=label or name,
        market_hash_name=name,
        item_family=family,
        wear=_infer_wear_from_market_hash(name),
        paint_index=paint_index,
        phase_contains=phase,
        confidence=confidence,
        reason=reason,
    )


def candidates_from_csqaq_suggestions(query: str, suggestions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, int | None, str | None]] = set()
    for row in suggestions:
        if not isinstance(row, dict):
            continue
        market_hash_name = str(row.get("market_hash_name") or "").strip()
        if not market_hash_name:
            continue
        label = str(row.get("value") or market_hash_name).strip()
        candidate = candidate_from_market_hash_name(
            market_hash_name,
            label=label,
            confidence=0.76,
            reason="Matched CSQAQ search/suggest item name library.",
        )
        if not candidate:
            continue
        key = (candidate["market_hash_name"], candidate.get("paint_index"), candidate.get("phase_contains"))
        if key in seen:
            continue
        seen.add(key)
        out.append(candidate)
        if len(out) >= 8:
            break
    return out


def resolve_csfloat_candidates(query: str) -> dict[str, Any]:
    raw = (query or "").strip()
    q = _norm(raw)
    warning: str | None = None
    candidates: list[dict[str, Any]] = []

    if not raw:
        return {"query": raw, "candidates": [], "needs_clarification": True, "warning": "请输入饰品关键词。"}

    if " | " in raw and "(" in raw and ")" in raw:
        wear = infer_wear(raw)
        phase = infer_phase_from_text(raw)
        paint_index = paint_index_from_phase(raw, phase)
        candidates.append(
            _candidate(
                label=raw,
                market_hash_name=raw,
                item_family="unknown",
                wear=wear,
                paint_index=paint_index,
                phase_contains=phase,
                confidence=0.9,
                reason="Input already looks like a Steam market_hash_name.",
            )
        )
        return {"query": raw, "candidates": candidates, "needs_clarification": False, "warning": None}

    special = _special_short_query(raw)
    if special:
        return {"query": raw, "candidates": special, "needs_clarification": False, "warning": None}

    glove = _find_family(q, GLOVES)
    if glove:
        wear = infer_wear(q)
        wears = [wear] if wear else COMMON_GLOVE_WEAR_ORDER
        for idx, exterior in enumerate(wears):
            candidates.append(
                _candidate(
                    label=f"{glove.canonical} {exterior}",
                    market_hash_name=f"★ {glove.canonical} ({exterior})",
                    item_family="gloves",
                    wear=exterior,
                    paint_index=None,
                    phase_contains=None,
                    confidence=0.92 - idx * 0.04 if wear is None else 0.95,
                    reason=(
                        "User specified glove wear."
                        if wear
                        else "Glove query did not specify wear; include common liquid exteriors."
                    ),
                )
            )
        return {"query": raw, "candidates": candidates, "needs_clarification": False, "warning": None}

    knife = _find_family(q, KNIVES)
    finish = _gem_finish_for_color(raw, knife) or _find_finish(q)
    if knife and finish:
        market_hash_name = f"★ {knife.canonical} | {finish['name']} (Factory New)"
        phase = finish.get("phase")
        label = f"{knife.canonical} | {finish['name']}" + (f" {phase}" if phase else "")
        candidates.append(
            _candidate(
                label=label,
                market_hash_name=market_hash_name,
                item_family="knife",
                wear="Factory New",
                paint_index=finish.get("paint_index"),
                phase_contains=phase,
                confidence=0.94 if finish.get("paint_index") else 0.9,
                reason="Knife finish and knife type were both recognized.",
            )
        )
        return {"query": raw, "candidates": candidates, "needs_clarification": False, "warning": None}

    if knife and not finish:
        warning = "识别到了刀型，但没有识别饰面/分相。请选择或补充 Fade、翡翠、蓝宝石、伽马p2 等。"
        for finish_name in ("Fade", "Gamma Doppler", "Doppler"):
            candidates.append(
                _candidate(
                    label=f"{knife.canonical} | {finish_name} FN",
                    market_hash_name=f"★ {knife.canonical} | {finish_name} (Factory New)",
                    item_family="knife",
                    wear="Factory New",
                    paint_index=None,
                    phase_contains=None,
                    confidence=0.45,
                    reason="Knife type recognized; finish is ambiguous.",
                )
            )
        return {"query": raw, "candidates": candidates, "needs_clarification": True, "warning": warning}

    if finish and not knife:
        warning = "识别到了饰面/分相，但没有识别具体饰品；交给 CSQAQ 名称库联想真实存在的 market hash。"
        return {"query": raw, "candidates": candidates, "needs_clarification": True, "warning": warning}

    cache_candidates = _cache_lookup_candidates(raw)
    if cache_candidates:
        high_confidence = max(float(candidate.get("confidence") or 0) for candidate in cache_candidates)
        return {
            "query": raw,
            "candidates": cache_candidates,
            "needs_clarification": len(cache_candidates) > 1 and high_confidence < 0.9,
            "warning": None,
        }

    return {
        "query": raw,
        "candidates": [],
        "needs_clarification": True,
        "warning": "本地 resolver 没识别出可靠候选。请用更完整名称，或配置 OpenAI resolver。",
    }


def _candidate_to_query(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "label": candidate.get("label") or candidate.get("market_hash_name"),
        "market_hash_name": candidate.get("market_hash_name"),
        "paint_index": candidate.get("paint_index"),
        "paint_seed": candidate.get("paint_seed"),
        "phase_filter": candidate.get("phase_contains") or "",
        "listing_type": candidate.get("listing_type") or "any",
        "sort_by": candidate.get("sort_by") or "lowest_price",
        "limit": candidate.get("limit") or 50,
        "notes": candidate.get("reason") or "",
    }


def resolve_csfloat_search(query: str) -> dict[str, Any]:
    result = resolve_csfloat_candidates(query)
    first = (result.get("candidates") or [None])[0]
    if not first:
        return {
            "input": query,
            "market_hash_name": None,
            "paint_index": None,
            "phase_filter": "",
            "listing_type": "any",
            "sort_by": "lowest_price",
            "limit": 50,
            "explain": result.get("warning") or "No candidate",
            "warnings": [result.get("warning")] if result.get("warning") else [],
            "needs_clarification": True,
            "candidates": [],
            "queries": [],
        }
    query_row = _candidate_to_query(first)
    return {
        "input": query,
        "market_hash_name": first.get("market_hash_name"),
        "paint_index": first.get("paint_index"),
        "paint_seed": first.get("paint_seed"),
        "phase_filter": first.get("phase_contains") or "",
        "listing_type": first.get("listing_type") or "any",
        "sort_by": first.get("sort_by") or "lowest_price",
        "limit": first.get("limit") or 50,
        "explain": f"{query} -> {first.get('market_hash_name')}",
        "warnings": [result.get("warning")] if result.get("warning") else [],
        "needs_clarification": result.get("needs_clarification", False),
        "candidates": result.get("candidates") or [],
        "queries": [_candidate_to_query(c) for c in result.get("candidates") or []],
        **query_row,
    }
