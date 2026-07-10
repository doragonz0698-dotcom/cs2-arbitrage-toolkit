from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent.parent
PATTERN_DB_PATH = BASE_DIR / "data" / "pattern_templates.json"


def _as_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@lru_cache(maxsize=1)
def load_pattern_database() -> dict[str, Any]:
    data = json.loads(PATTERN_DB_PATH.read_text(encoding="utf-8"))
    rules = data.get("rules") or []
    data["summary"] = {
        "rule_count": len(rules),
        "source_count": len(data.get("sources") or []),
        "seed_count": sum(
            len(tier.get("seeds") or [])
            for rule in rules
            for tier in rule.get("tiers") or []
        ),
    }
    return data


def _rule_matches(rule: dict[str, Any], market_hash_name: str, paint_index: int | None) -> bool:
    match = rule.get("match") or {}
    name = market_hash_name.lower()
    contains_any = [str(x).lower() for x in match.get("market_hash_contains_any") or []]
    if contains_any and not any(token in name for token in contains_any):
        return False

    required_indexes = match.get("paint_indexes_any")
    if required_indexes:
        if paint_index is None:
            return False
        if paint_index not in {int(x) for x in required_indexes}:
            return False

    return True


def _tier_for_seed(rule: dict[str, Any], paint_seed: int | None) -> dict[str, Any] | None:
    if paint_seed is None:
        if rule.get("all_seeds_tier"):
            return {
                "tier": rule["all_seeds_tier"],
                "tier_label": "all_patterns_tracked",
                "matched_seed": False,
                "starred": False,
            }
        return None

    for tier in rule.get("tiers") or []:
        seeds = {int(x) for x in tier.get("seeds") or []}
        if paint_seed in seeds:
            starred = paint_seed in {int(x) for x in tier.get("starred_seeds") or []}
            return {
                "tier": tier.get("tier"),
                "tier_label": tier.get("label"),
                "matched_seed": True,
                "starred": starred,
            }

    if rule.get("all_seeds_tier"):
        return {
            "tier": rule["all_seeds_tier"],
            "tier_label": "all_patterns_tracked",
            "matched_seed": False,
            "starred": False,
        }

    if rule.get("fallback_tier"):
        return {
            "tier": rule["fallback_tier"],
            "tier_label": "fallback_other_patterns",
            "matched_seed": False,
            "starred": False,
        }

    return None


def classify_pattern(
    *,
    market_hash_name: str,
    paint_seed: int | None = None,
    paint_index: int | None = None,
) -> dict[str, Any]:
    db = load_pattern_database()
    seed = _as_int(paint_seed)
    index = _as_int(paint_index)
    matches: list[dict[str, Any]] = []

    for rule in db.get("rules") or []:
        if not _rule_matches(rule, market_hash_name, index):
            continue
        tier = _tier_for_seed(rule, seed)
        if not tier:
            continue
        matches.append(
            {
                "rule_id": rule.get("id"),
                "display_name": rule.get("display_name"),
                "item_family": rule.get("item_family"),
                "source": rule.get("source"),
                "reference_note": rule.get("reference_note"),
                "paint_seed": seed,
                "paint_index": index,
                **tier,
            }
        )

    best = matches[0] if matches else None
    return {
        "database_version": db.get("version"),
        "market_hash_name": market_hash_name,
        "paint_seed": seed,
        "paint_index": index,
        "is_tracked": bool(matches),
        "best": best,
        "matches": matches,
    }


def evaluate_template_listing(
    *,
    market_hash_name: str,
    paint_seed: int | None = None,
    paint_index: int | None = None,
    price_usd: float | None = None,
    reference_price_cny: float | None = None,
    usd_cny: float | None = None,
) -> dict[str, Any]:
    db = load_pattern_database()
    classification = classify_pattern(
        market_hash_name=market_hash_name,
        paint_seed=paint_seed,
        paint_index=paint_index,
    )

    price = _as_float(price_usd)
    reference = _as_float(reference_price_cny)
    fx = _as_float(usd_cny)
    premium: dict[str, Any] | None = None
    if classification["is_tracked"] and price is not None and reference and reference > 0 and fx:
        cost_cny = price * fx
        premium_rate = (cost_cny - reference) / reference
        thresholds = db.get("premium_thresholds") or {}
        instant_max = float(thresholds.get("instant_alert_max", 0.2))
        watch_max = float(thresholds.get("watch_alert_max", 0.5))
        if premium_rate <= instant_max:
            alert_level = "instant_alert"
            alert_reason = "tracked template at or below 20% premium"
        elif premium_rate <= watch_max:
            alert_level = "watch_alert"
            alert_reason = "tracked template at or below 50% premium"
        else:
            alert_level = "label_only"
            alert_reason = "tracked template above alert premium"
        premium = {
            "price_usd": round(price, 2),
            "usd_cny": round(fx, 6),
            "cost_cny": round(cost_cny, 2),
            "reference_price_cny": round(reference, 2),
            "premium_rate": round(premium_rate, 5),
            "premium_percent": round(premium_rate * 100, 2),
            "alert_level": alert_level,
            "alert_reason": alert_reason,
        }

    return {
        **classification,
        "premium": premium,
    }


def pattern_database_summary() -> dict[str, Any]:
    db = load_pattern_database()
    return {
        "version": db.get("version"),
        "updated_at": db.get("updated_at"),
        "premium_thresholds": db.get("premium_thresholds"),
        "summary": db.get("summary"),
        "sources": db.get("sources"),
        "rules": [
            {
                "id": rule.get("id"),
                "display_name": rule.get("display_name"),
                "item_family": rule.get("item_family"),
                "source": rule.get("source"),
                "tier_count": len(rule.get("tiers") or []),
                "seed_count": sum(len(tier.get("seeds") or []) for tier in rule.get("tiers") or []),
                "fallback_tier": rule.get("fallback_tier"),
                "all_seeds_tier": rule.get("all_seeds_tier"),
            }
            for rule in db.get("rules") or []
        ],
    }
