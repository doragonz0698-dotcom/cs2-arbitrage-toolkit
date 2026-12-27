"""Offline read-only CS2 bilingual item catalog backed by ByMykel/CSGO-API (MIT).

Provides canonical EN/zh-CN skin lookup, authoritative game-file float bounds,
legal wear verification, complete Doppler/Gamma paint_index phase mapping,
and non-destructive baseline diagnostics against local hardcoded tables.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG_PATH = ROOT / "data" / "csgo_api_catalog.json"

WEAR_ZH_TO_EN: dict[str, str] = {
    "崭新出厂": "Factory New",
    "崭新": "Factory New",
    "略有磨损": "Minimal Wear",
    "略磨": "Minimal Wear",
    "久经沙场": "Field-Tested",
    "久经": "Field-Tested",
    "破损不堪": "Well-Worn",
    "破损": "Well-Worn",
    "战痕累累": "Battle-Scarred",
    "战痕": "Battle-Scarred",
}

WEAR_EN_LOWER: dict[str, str] = {
    "factory new": "Factory New",
    "fn": "Factory New",
    "minimal wear": "Minimal Wear",
    "mw": "Minimal Wear",
    "field-tested": "Field-Tested",
    "field tested": "Field-Tested",
    "ft": "Field-Tested",
    "well-worn": "Well-Worn",
    "well worn": "Well-Worn",
    "ww": "Well-Worn",
    "battle-scarred": "Battle-Scarred",
    "battle scarred": "Battle-Scarred",
    "bs": "Battle-Scarred",
}

_WEAR_SUFFIX_RE = re.compile(
    r"\s*[\(\（]\s*(Factory New|Minimal Wear|Field-Tested|Well-Worn|Battle-Scarred|"
    r"崭新出厂|略有磨损|久经沙场|破损不堪|战痕累累)\s*[\)\）]\s*$",
    re.IGNORECASE,
)

_PREFIX_RE = re.compile(r"^(?:★\s*)?(?:StatTrak™\s+|Souvenir\s+)?", re.IGNORECASE)


def _norm_text(text: str) -> str:
    value = (text or "").strip().lower()
    value = value.replace("｜", "|").replace("（", "(").replace("）", ")")
    value = value.replace("★", " ")
    value = re.sub(r"\s+", " ", value).strip()
    return value


def _compact_text(text: str) -> str:
    return re.sub(r"[\s|()（）★™\-_]+", "", _norm_text(text))


def split_market_hash_name(name: str) -> tuple[str, str | None]:
    """Split a market hash name into (base_skin_name, canonical_wear_en_or_None)."""
    raw = (name or "").strip()
    wear: str | None = None
    m = _WEAR_SUFFIX_RE.search(raw)
    if m:
        wear_raw = m.group(1).strip()
        wear = WEAR_ZH_TO_EN.get(wear_raw) or WEAR_EN_LOWER.get(wear_raw.lower())
        raw = raw[: m.start()].strip()
    return raw, wear


def _strip_variant_prefixes(base_name: str) -> str:
    cleaned = base_name.strip()
    cleaned = cleaned.replace("StatTrak™ ", "").replace("Souvenir ", "")
    cleaned = cleaned.replace("（★）", "").replace("(★)", "")
    return cleaned.strip()


@lru_cache(maxsize=4)
def _load_cached(resolved_path: str) -> dict[str, Any]:
    path = Path(resolved_path)
    if not path.is_file():
        return {"items": [], "phase_by_paint_index": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def load_catalog(path: Path | None = None) -> dict[str, Any]:
    target = (path or DEFAULT_CATALOG_PATH).resolve()
    return _load_cached(str(target))


def catalog_entries(path: Path | None = None) -> list[dict[str, Any]]:
    return list(load_catalog(path).get("items") or [])


def catalog_phase_map(path: Path | None = None) -> dict[int, str]:
    raw = load_catalog(path).get("phase_by_paint_index") or {}
    return {int(k): str(v) for k, v in raw.items()}


def _canonical_key(name: str) -> str:
    base, _ = split_market_hash_name(name)
    base = _strip_variant_prefixes(base)
    return _norm_text(base)


@lru_cache(maxsize=4)
def _build_name_index(resolved_path: str) -> dict[str, list[dict[str, Any]]]:
    data = _load_cached(resolved_path)
    index: dict[str, list[dict[str, Any]]] = {}
    for item in data.get("items") or []:
        for field in ("name_en", "name_zh"):
            val = item.get(field) or ""
            if not val:
                continue
            key = _canonical_key(val)
            index.setdefault(key, []).append(item)
    return index


def get_float_bounds(
    market_hash_name: str,
    *,
    paint_index: int | None = None,
    path: Path | None = None,
) -> dict[str, Any] | None:
    """Return authoritative CS2 min_float/max_float and legal wears for a skin name."""
    target = (path or DEFAULT_CATALOG_PATH).resolve()
    index = _build_name_index(str(target))
    key = _canonical_key(market_hash_name)
    matches = index.get(key)
    if not matches:
        return None
    chosen = matches[0]
    if paint_index is not None:
        for item in matches:
            if item.get("paint_index") == int(paint_index):
                chosen = item
                break
    return {
        "id": chosen["id"],
        "name_en": chosen["name_en"],
        "name_zh": chosen["name_zh"],
        "category": chosen["category"],
        "rarity": chosen["rarity"],
        "paint_index": chosen["paint_index"],
        "phase": chosen["phase"],
        "min_float": chosen["min_float"],
        "max_float": chosen["max_float"],
        "wears": list(chosen["wears"]),
        "variant_count": len(matches),
    }


def is_valid_wear(
    market_hash_name: str,
    wear: str | None = None,
    *,
    path: Path | None = None,
) -> bool | None:
    """Validate whether a wear exists in CS2 game files for the given item.

    Returns None if the item is not found in the catalog or no wear is provided.
    """
    _, parsed_wear = split_market_hash_name(market_hash_name)
    wear_raw = wear or parsed_wear
    if not wear_raw:
        return None
    canonical_wear = WEAR_ZH_TO_EN.get(wear_raw.strip()) or WEAR_EN_LOWER.get(wear_raw.strip().lower())
    if not canonical_wear:
        return False
    bounds = get_float_bounds(market_hash_name, path=path)
    if not bounds:
        return None
    return canonical_wear in bounds["wears"]


def lookup_items(
    query: str,
    *,
    limit: int = 10,
    category: str | None = None,
    path: Path | None = None,
) -> list[dict[str, Any]]:
    """Search the offline bilingual catalog by English or Simplified Chinese text."""
    base_q, requested_wear = split_market_hash_name(query)
    q_norm = _norm_text(_strip_variant_prefixes(base_q))
    q_compact = _compact_text(q_norm)
    if not q_compact:
        return []
    tokens = [t for t in re.split(r"[\s|]+", q_norm) if t]

    scored: list[tuple[int, dict[str, Any]]] = []
    for item in catalog_entries(path):
        if category and item.get("category", "").lower() != category.lower():
            continue
        if requested_wear and requested_wear not in (item.get("wears") or []):
            continue

        en_norm = _norm_text(item.get("name_en") or "")
        zh_norm = _norm_text(item.get("name_zh") or "")
        en_compact = _compact_text(en_norm)
        zh_compact = _compact_text(zh_norm)
        pat_en = _norm_text(item.get("pattern_en") or "")
        pat_zh = _norm_text(item.get("pattern_zh") or "")

        score = 0
        if q_compact in (en_compact, zh_compact):
            score = 100
        elif q_compact in (_compact_text(pat_en), _compact_text(pat_zh)):
            score = 88
        elif en_compact.startswith(q_compact) or zh_compact.startswith(q_compact):
            score = 82
        elif q_compact in en_compact or q_compact in zh_compact:
            score = 72
        elif len(tokens) > 1 and (all(t in en_norm for t in tokens) or all(t in zh_norm for t in tokens)):
            score = 64

        if score > 0:
            result = dict(item)
            if requested_wear:
                result["requested_wear"] = requested_wear
                result["market_hash_name"] = f"{item['name_en']} ({requested_wear})"
            scored.append((score, result))

    scored.sort(key=lambda pair: (-pair[0], pair[1]["name_en"], pair[1].get("paint_index") or -1))
    return [row for _, row in scored[: max(1, limit)]]


def audit_local_baseline(path: Path | None = None) -> dict[str, Any]:
    """Compare local hardcoded presets.py & market_universe.py against the CSGO-API catalog."""
    from app import market_universe, presets

    entries = catalog_entries(path)
    cat_phases = catalog_phase_map(path)
    local_phases = dict(presets.PHASE_BY_PAINT_INDEX)
    missing_phases = {k: v for k, v in cat_phases.items() if k not in local_phases}

    cat_by_category = Counter(item["category"] for item in entries)
    cat_knife_glove_names: set[str] = set()
    for item in entries:
        if item["category"] in ("Knives", "Gloves"):
            for wear in item["wears"]:
                cat_knife_glove_names.add(f"{item['name_en']} ({wear})")

    universe_items = market_universe.full_knives_gloves_items()
    universe_names = [row["market_hash_name"] for row in universe_items]
    vanilla_names = [n for n in universe_names if " | " not in n]
    skinned_universe_names = [n for n in universe_names if " | " in n]

    valid_skinned = [n for n in skinned_universe_names if n in cat_knife_glove_names]
    phantom_skinned = sorted(n for n in skinned_universe_names if n not in cat_knife_glove_names)
    missing_real_knife_glove = sorted(n for n in cat_knife_glove_names if n not in set(skinned_universe_names))

    return {
        "catalog_total_skins": len(entries),
        "catalog_bilingual_skins": sum(1 for e in entries if e["name_en"] and e["name_zh"]),
        "catalog_categories": dict(cat_by_category),
        "local_presets_knives": len(presets.KNIVES),
        "local_presets_gloves": len(presets.GLOVES),
        "local_presets_finishes": len(presets.FINISHES),
        "local_presets_phases": len(local_phases),
        "catalog_phases": len(cat_phases),
        "missing_phase_paint_indexes": missing_phases,
        "market_universe_total": len(universe_names),
        "market_universe_vanilla": len(vanilla_names),
        "market_universe_skinned": len(skinned_universe_names),
        "market_universe_valid_skinned": len(valid_skinned),
        "market_universe_phantom_count": len(phantom_skinned),
        "market_universe_phantom_rate_pct": round(100.0 * len(phantom_skinned) / max(1, len(skinned_universe_names)), 2),
        "market_universe_phantom_samples": phantom_skinned[:8],
        "catalog_real_knife_glove_wear_pairs": len(cat_knife_glove_names),
        "missing_real_knife_glove_count": len(missing_real_knife_glove),
        "missing_real_knife_glove_samples": missing_real_knife_glove[:8],
    }
