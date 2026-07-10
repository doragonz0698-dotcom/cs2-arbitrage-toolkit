from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from .adapters.csfloat import CSFloatClient, CSFloatRateLimitError
from .adapters.csqaq import CSQAQClient
from .adapters.fx import FXClient
from .calc import evaluate_opportunity
from .models import CSFloatListing, ExitQuote, FundingMode, OpportunityInput
from .market_universe import full_knives_gloves_watchlist
from .patterns import classify_pattern, evaluate_template_listing
from .presets import candidates_from_csqaq_suggestions, resolve_csfloat_search


BASE_DIR = Path(__file__).resolve().parent.parent
WATCHLIST_DIR = BASE_DIR / "data" / "watchlists"
DEFAULT_WATCHLIST = "default"


class QuoteWatchItem(BaseModel):
    label: str | None = None
    query: str | None = None
    market_hash_name: str | None = None
    notes: str | None = None
    listing_type: Literal["any", "buy_now", "auction"] = "any"
    sort_by: str = "lowest_price"
    limit: int | None = Field(None, ge=1, le=50)
    min_price_usd: float | None = Field(None, ge=0)
    max_price_usd: float | None = Field(None, ge=0)
    min_float: float | None = Field(None, ge=0)
    max_float: float | None = Field(None, ge=0)
    paint_index: int | None = None
    paint_seed: int | None = None
    phase_contains: str | None = None
    reference_price_cny: float | None = Field(None, gt=0)
    max_candidates: int = Field(3, ge=1, le=8)
    include_bid_scan: bool | None = None
    min_net_profit_cny: float | None = Field(None, ge=0)
    min_roi: float | None = Field(None, ge=0)
    max_holding_days: float | None = Field(None, ge=0)


class QuoteSheetRequest(BaseModel):
    query: str | None = None
    watchlist: str | None = DEFAULT_WATCHLIST
    items: list[QuoteWatchItem] = Field(default_factory=list)
    top_n: int = Field(30, ge=1, le=200)
    scan_depth: int = Field(15, ge=1, le=50)
    max_candidates_per_query: int = Field(3, ge=1, le=8)
    min_net_profit_cny: float = Field(1000, ge=0)
    min_roi: float = Field(0.03, ge=0)
    include_watch: bool = True
    include_pass: bool = False
    include_bid_scan: bool = False
    bid_hours: float = Field(4.0, ge=0.5, le=168)
    funding_mode: FundingMode = FundingMode.balance
    deposit_fee_rate: float | None = Field(None, ge=0, lt=1)
    deposit_fixed_usd: float | None = Field(None, ge=0)
    use_csqaq: bool = True
    prefer_csqaq_cache: bool = False
    min_price_usd: float | None = Field(None, ge=0)
    max_price_usd: float | None = Field(None, ge=0)
    buff_fee_rate: float = Field(0.01, ge=0, lt=1)
    yyyp_fee_rate: float = Field(0.01, ge=0, lt=1)
    hold_days: float = Field(7, ge=0)
    output_name: str | None = None
    max_scan_items: int | None = Field(None, ge=1, le=5000)
    concurrency: int = Field(1, ge=1, le=32)


class QuoteSheetResult(BaseModel):
    generated_at: str
    summary: dict[str, Any]
    config: dict[str, Any]
    opportunities: list[dict[str, Any]]
    missing_data: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def _as_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _resolve_watchlist_path(value: str | None) -> Path | None:
    if not value:
        return None
    name = str(value).strip()
    if not name:
        return None
    if ".env" in name.lower():
        raise ValueError("Refusing to read env-like watchlist path.")

    raw = Path(name)
    if raw.suffix.lower() != ".json":
        raw = WATCHLIST_DIR / f"{name}.json"
    elif not raw.is_absolute():
        if len(raw.parts) == 1:
            raw = WATCHLIST_DIR / raw.name
        else:
            raw = BASE_DIR / raw

    resolved = raw.resolve()
    base = BASE_DIR.resolve()
    if base not in resolved.parents and resolved != base:
        raise ValueError("Watchlist path must stay inside the project directory.")
    if resolved.suffix.lower() != ".json":
        raise ValueError("Watchlist path must be a JSON file.")
    return resolved


def load_watchlist(name_or_path: str | None = DEFAULT_WATCHLIST) -> dict[str, Any]:
    requested_name = str(name_or_path or "").strip()
    if requested_name == "full_knives_gloves":
        return full_knives_gloves_watchlist()
    path = _resolve_watchlist_path(name_or_path)
    if not path:
        return {"name": None, "settings": {}, "items": []}
    if not path.exists():
        raise FileNotFoundError(f"Watchlist not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Watchlist JSON must be an object.")
    data.setdefault("name", path.stem)
    data.setdefault("settings", {})
    data.setdefault("items", [])
    if not isinstance(data["items"], list):
        raise ValueError("Watchlist items must be a list.")
    if data.get("universe") == "knives_gloves":
        return full_knives_gloves_watchlist(settings=data.get("settings") or {}, extra_items=data.get("items") or [])
    return data


def _request_with_watchlist_settings(request: QuoteSheetRequest, watchlist: dict[str, Any]) -> QuoteSheetRequest:
    settings = watchlist.get("settings") or {}
    if not isinstance(settings, dict):
        return request
    raw = request.model_dump()
    defaults = QuoteSheetRequest().model_dump()
    for key, value in settings.items():
        if key in raw and raw.get(key) == defaults.get(key):
            raw[key] = value
    return QuoteSheetRequest(**raw)


def _query_items(query: str | None) -> list[QuoteWatchItem]:
    if not query or not query.strip():
        return []
    parts = [part.strip() for part in re.split(r"[,，、;；\n]+", query) if part.strip()]
    if not parts:
        parts = [query.strip()]
    return [QuoteWatchItem(query=part, label=part) for part in parts[:20]]


def _watch_items(request: QuoteSheetRequest, watchlist: dict[str, Any]) -> list[QuoteWatchItem]:
    items: list[QuoteWatchItem] = []
    for raw in watchlist.get("items") or []:
        if isinstance(raw, dict):
            items.append(QuoteWatchItem(**raw))
    items.extend(request.items)
    items.extend(_query_items(request.query))
    return items


def _item_label(item: QuoteWatchItem) -> str:
    return item.label or item.query or item.market_hash_name or "unnamed"


def _phase_text(row: dict[str, Any]) -> str:
    raw_item = (row.get("raw") or {}).get("item") or {}
    return str(row.get("phase") or raw_item.get("phase") or "")


def _phase_matches(row: dict[str, Any], phase: str | None) -> bool:
    if not phase:
        return True
    return phase.lower() in _phase_text(row).lower()


def _is_auction(row: dict[str, Any]) -> bool:
    return str(row.get("type") or "").lower() == "auction"


def _is_gem_phase(row: dict[str, Any]) -> bool:
    try:
        if int(row.get("paint_index")) in {415, 416, 568}:
            return True
    except (TypeError, ValueError):
        pass
    return any(token in _phase_text(row).lower() for token in ("ruby", "sapphire", "emerald"))


def _auction_seconds(row: dict[str, Any]) -> float | None:
    direct = _as_float(row.get("auction_ends_in_seconds"))
    if direct is not None:
        return direct
    end_text = row.get("auction_ends_at")
    if not end_text:
        return None
    try:
        end = datetime.fromisoformat(str(end_text).replace("Z", "+00:00"))
    except ValueError:
        return None
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    return (end - datetime.now(timezone.utc)).total_seconds()


def _auction_bid_price(row: dict[str, Any]) -> float | None:
    values = (
        row.get("auction_min_next_bid_usd"),
        row.get("auction_highest_bid_usd"),
        row.get("price_usd"),
    )
    for value in values:
        number = _as_float(value)
        if number and number > 0:
            return number
    return None


def _entry_price(row: dict[str, Any]) -> tuple[float | None, str]:
    if _is_auction(row):
        return _auction_bid_price(row), "auction_bid"
    return _as_float(row.get("price_usd")), "list_price"


def _price_reference(price_row: dict[str, Any] | None, item: QuoteWatchItem, row: dict[str, Any]) -> float | None:
    if item.reference_price_cny:
        return item.reference_price_cny
    if _is_gem_phase(row):
        return None
    ref = price_row or {}
    values = [
        _as_float(ref.get("buff_sell_price")),
        _as_float(ref.get("yyyp_sell_price")),
    ]
    usable = [value for value in values if value and value > 0]
    return min(usable) if usable else None


def _build_exits(
    price_row: dict[str, Any] | None,
    item: QuoteWatchItem,
    request: QuoteSheetRequest,
    row: dict[str, Any],
) -> list[ExitQuote]:
    if item.reference_price_cny:
        return [
            ExitQuote(
                venue="manual reference",
                sell_price_cny=item.reference_price_cny,
                fee_rate=request.buff_fee_rate,
                expected_holding_days=item.max_holding_days or request.hold_days,
            )
        ]
    if _is_gem_phase(row):
        return []
    ref = price_row or {}
    specs = (
        ("BUFF sell", "buff_sell_price", request.buff_fee_rate, request.hold_days, False),
        ("BUFF buy", "buff_buy_price", request.buff_fee_rate, 0, True),
        ("YYYP sell", "yyyp_sell_price", request.yyyp_fee_rate, request.hold_days, False),
        ("YYYP buy", "yyyp_buy_price", request.yyyp_fee_rate, 0, True),
    )
    exits: list[ExitQuote] = []
    for venue, key, fee, days, is_buy in specs:
        value = _as_float(ref.get(key))
        if value and value > 0:
            exits.append(
                ExitQuote(
                    venue=venue,
                    sell_price_cny=value,
                    fee_rate=fee,
                    is_buy_order=is_buy,
                    expected_holding_days=days,
                )
            )
    return exits


def _usd_for_cost_limit(
    cost_cny: float,
    request: QuoteSheetRequest,
    usd_cny: float,
) -> float:
    rate = request.deposit_fee_rate
    fixed = request.deposit_fixed_usd
    if request.funding_mode == FundingMode.balance:
        rate, fixed = 0.0, 0.0
    elif rate is None:
        rate = 0.028 if request.funding_mode == FundingMode.credit_card else 0.015 if request.funding_mode == FundingMode.ach else 0.0
    if fixed is None:
        fixed = 0.30 if request.funding_mode == FundingMode.credit_card else 0.0
    return max(0.0, (cost_cny / usd_cny) * (1 - rate) - fixed)


def _max_bid_summary(exits: list[ExitQuote], request: QuoteSheetRequest, usd_cny: float, current_bid_usd: float) -> dict[str, Any] | None:
    best: dict[str, Any] | None = None
    target_roi = request.min_roi
    for exit_quote in exits:
        net_receive = exit_quote.sell_price_cny * (1 - exit_quote.fee_rate)
        cost_limit = net_receive / (1 + target_roi)
        max_bid_usd = _usd_for_cost_limit(cost_limit, request, usd_cny)
        if not best or max_bid_usd > best["max_bid_usd"]:
            best = {
                "target_roi": target_roi,
                "target_venue": exit_quote.venue,
                "max_bid_usd": round(max_bid_usd, 2),
                "current_bid_usd": round(current_bid_usd, 2),
                "headroom_usd": round(max_bid_usd - current_bid_usd, 2),
                "headroom_cny": round((max_bid_usd - current_bid_usd) * usd_cny, 2),
            }
    return best


def _action_for(
    *,
    calc: dict[str, Any] | None,
    pattern: dict[str, Any],
    item: QuoteWatchItem,
    request: QuoteSheetRequest,
) -> str:
    premium = pattern.get("premium") or {}
    if premium.get("alert_level") == "instant_alert":
        return "BIG_LEAK"
    if premium.get("alert_level") == "watch_alert":
        return "WATCH"
    if not calc:
        return "LABEL_ONLY" if pattern.get("is_tracked") else "NEED_MANUAL"
    best = calc.get("best") or {}
    profit = _as_float(best.get("net_profit_cny")) or 0.0
    roi = _as_float(best.get("roi_on_cost")) or 0.0
    min_profit = item.min_net_profit_cny if item.min_net_profit_cny is not None else request.min_net_profit_cny
    min_roi = item.min_roi if item.min_roi is not None else request.min_roi
    if profit >= min_profit and roi >= min_roi:
        if profit >= min_profit * 2 or roi >= min_roi * 2:
            return "A"
        return "B"
    if request.include_watch and profit > 0 and roi >= min(0.015, min_roi):
        return "WATCH"
    if pattern.get("is_tracked"):
        return "LABEL_ONLY"
    return "PASS"


def _sort_key(row: dict[str, Any]) -> tuple[int, float, float, float]:
    priority = {
        "BIG_LEAK": 7,
        "A": 6,
        "B": 5,
        "WATCH": 4,
        "LABEL_ONLY": 3,
        "PASS": 2,
        "NEED_MANUAL": 1,
    }.get(row.get("action"), 0)
    calc = (row.get("calculation") or {}).get("best") or {}
    profit = _as_float(calc.get("net_profit_cny")) or -999999999.0
    roi = _as_float(calc.get("roi_on_cost")) or -999.0
    premium = ((row.get("pattern") or {}).get("premium") or {}).get("premium_rate")
    premium_score = -float(premium) if premium is not None else -999.0
    return priority, profit, roi, premium_score


async def _resolve_candidates(
    item: QuoteWatchItem,
    request: QuoteSheetRequest,
    csqaq_client: Any,
    warnings: list[str],
) -> list[dict[str, Any]]:
    if item.market_hash_name:
        return [
            {
                "label": _item_label(item),
                "market_hash_name": item.market_hash_name,
                "paint_index": item.paint_index,
                "paint_seed": item.paint_seed,
                "phase_contains": item.phase_contains,
                "listing_type": item.listing_type,
                "sort_by": item.sort_by,
                "limit": item.limit,
                "confidence": 1.0,
                "reason": "watchlist direct market_hash_name",
            }
        ]

    query = item.query or item.label
    if not query:
        return []

    local = resolve_csfloat_search(query)
    candidates = list(local.get("candidates") or [])
    if not candidates:
        try:
            goods = await csqaq_client.search_good_ids(query, limit=8)
            candidates = candidates_from_csqaq_suggestions(query, goods.get("suggestions") or [])
        except Exception as exc:
            warnings.append(f"{query}: CSQAQ name search unavailable: {exc}")
    if not candidates:
        try:
            suggestions = await csqaq_client.search_suggest(query, limit=8)
            candidates = candidates_from_csqaq_suggestions(query, suggestions.get("suggestions") or [])
        except Exception as exc:
            warnings.append(f"{query}: CSQAQ suggest unavailable: {exc}")

    out: list[dict[str, Any]] = []
    limit = min(item.max_candidates, request.max_candidates_per_query)
    for candidate in candidates[:limit]:
        merged = dict(candidate)
        for key in ("paint_index", "paint_seed", "phase_contains"):
            value = getattr(item, key)
            if value not in (None, ""):
                merged[key] = value
        merged["label"] = merged.get("label") or _item_label(item)
        merged["listing_type"] = item.listing_type if item.listing_type != "any" else merged.get("listing_type", "any")
        merged["sort_by"] = item.sort_by or merged.get("sort_by") or "lowest_price"
        merged["limit"] = item.limit or merged.get("limit")
        out.append(merged)
    return out


async def _scan_candidate(
    *,
    item: QuoteWatchItem,
    candidate: dict[str, Any],
    request: QuoteSheetRequest,
    csfloat_client: Any,
    mode: Literal["fixed", "auction"],
    warnings: list[str],
) -> list[dict[str, Any]]:
    market_hash_name = candidate.get("market_hash_name")
    if not market_hash_name:
        return []

    listing_type = "auction" if mode == "auction" else "buy_now"
    sort_by = "ending_soon" if mode == "auction" else candidate.get("sort_by") or item.sort_by or "lowest_price"
    limit = item.limit or candidate.get("limit") or request.scan_depth
    min_price = item.min_price_usd if item.min_price_usd is not None else request.min_price_usd
    max_price = item.max_price_usd if item.max_price_usd is not None else request.max_price_usd

    try:
        listings = await csfloat_client.get_listings(
            market_hash_name=market_hash_name,
            listing_type=listing_type,
            sort_by=sort_by,
            limit=min(max(int(limit), 1), 50),
            min_price_usd=min_price,
            max_price_usd=max_price,
            min_float=item.min_float,
            max_float=item.max_float,
            paint_index=candidate.get("paint_index"),
            paint_seed=candidate.get("paint_seed"),
        )
    except CSFloatRateLimitError:
        raise
    except Exception as exc:
        if mode != "auction" or sort_by == "lowest_price":
            warnings.append(f"{market_hash_name}: CSFloat scan failed: {exc}")
            return []
        warnings.append(f"{market_hash_name}: ending_soon unavailable, retried lowest_price.")
        try:
            listings = await csfloat_client.get_listings(
                market_hash_name=market_hash_name,
                listing_type=listing_type,
                sort_by="lowest_price",
                limit=min(max(int(limit), 1), 50),
                min_price_usd=min_price,
                max_price_usd=max_price,
                min_float=item.min_float,
                max_float=item.max_float,
                paint_index=candidate.get("paint_index"),
                paint_seed=candidate.get("paint_seed"),
            )
        except CSFloatRateLimitError:
            raise
        except Exception as fallback_exc:
            warnings.append(f"{market_hash_name}: auction scan failed: {fallback_exc}")
            return []

    rows: list[dict[str, Any]] = []
    for listing in listings:
        row = listing.model_dump() if isinstance(listing, CSFloatListing) else dict(listing)
        if not _phase_matches(row, candidate.get("phase_contains")):
            continue
        if mode == "auction":
            seconds = _auction_seconds(row)
            if seconds is not None and (seconds < 0 or seconds > request.bid_hours * 3600):
                continue
        row["_quote_query"] = _item_label(item)
        row["_quote_notes"] = item.notes
        row["_quote_mode"] = mode
        row["_quote_candidate"] = {
            "market_hash_name": market_hash_name,
            "paint_index": candidate.get("paint_index"),
            "paint_seed": candidate.get("paint_seed"),
            "phase_contains": candidate.get("phase_contains"),
        }
        rows.append(row)
    return rows


async def _scan_item(
    item: QuoteWatchItem,
    candidates: list[dict[str, Any]],
    request: QuoteSheetRequest,
    csfloat_client: Any,
    warnings: list[str],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for candidate in candidates[: min(item.max_candidates, request.max_candidates_per_query)]:
        requested_type = item.listing_type if item.listing_type != "any" else candidate.get("listing_type", "any")
        modes: list[Literal["fixed", "auction"]] = []
        if requested_type == "auction":
            modes.append("auction")
        else:
            modes.append("fixed")
            include_bid = request.include_bid_scan if item.include_bid_scan is None else item.include_bid_scan
            if include_bid:
                modes.append("auction")
        for mode in modes:
            rows.extend(
                await _scan_candidate(
                    item=item,
                    candidate=candidate,
                    request=request,
                    csfloat_client=csfloat_client,
                    mode=mode,
                    warnings=warnings,
                )
            )
    return rows


async def _fx_rate(fx_client: Any, warnings: list[str]) -> tuple[float, dict[str, Any]]:
    try:
        data = await fx_client.get_usd_cny()
        return float(data.get("rate") or 6.8), data
    except Exception as exc:
        warnings.append(f"FX unavailable; using 6.8 estimate: {exc}")
        return 6.8, {"provider": "fallback", "rate": 6.8}


async def _price_map(names: list[str], request: QuoteSheetRequest, csqaq_client: Any, warnings: list[str]) -> dict[str, Any]:
    if not request.use_csqaq or not names:
        return {}
    try:
        if request.prefer_csqaq_cache and hasattr(csqaq_client, "lookup_cache"):
            cached = csqaq_client.lookup_cache(names)
            normalized = cached.get("normalized") or {}
            missing = cached.get("missing") or []
            if normalized and not missing:
                return normalized
        prices = await csqaq_client.prices_by_market_hash_names(names)
        missing = prices.get("missing") or []
        if missing:
            warnings.append(f"CSQAQ missing prices for {len(missing)} names.")
        return prices.get("normalized") or {}
    except Exception as exc:
        warnings.append(f"CSQAQ pricing unavailable: {exc}")
        return {}


def _opportunity_row(
    *,
    row: dict[str, Any],
    item: QuoteWatchItem,
    request: QuoteSheetRequest,
    usd_cny: float,
    price_row: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    entry_usd, price_source = _entry_price(row)
    market_hash_name = row.get("market_hash_name") or item.market_hash_name or "unknown"
    reference = _price_reference(price_row, item, row)
    if reference:
        pattern = evaluate_template_listing(
            market_hash_name=market_hash_name,
            paint_seed=row.get("paint_seed"),
            paint_index=row.get("paint_index"),
            price_usd=entry_usd,
            reference_price_cny=reference,
            usd_cny=usd_cny,
        )
    else:
        pattern = classify_pattern(
            market_hash_name=market_hash_name,
            paint_seed=row.get("paint_seed"),
            paint_index=row.get("paint_index"),
        )

    exits = _build_exits(price_row, item, request, row)
    calc: dict[str, Any] | None = None
    missing_reason: str | None = None
    bid: dict[str, Any] | None = None
    if not entry_usd:
        missing_reason = "no entry price"
    elif not exits:
        missing_reason = "no exit/reference price"
    else:
        opportunity = OpportunityInput(
            item_name=market_hash_name,
            csfloat_price_usd=entry_usd,
            usd_cny=usd_cny,
            funding_mode=request.funding_mode,
            deposit_fee_rate=request.deposit_fee_rate,
            deposit_fixed_usd=request.deposit_fixed_usd,
            exits=exits,
            target_min_profit_cny=item.min_net_profit_cny or request.min_net_profit_cny,
            target_min_roi=item.min_roi or request.min_roi,
            max_holding_days=item.max_holding_days or 14,
        )
        calc = evaluate_opportunity(opportunity).model_dump()
        if _is_auction(row):
            bid = _max_bid_summary(exits, request, usd_cny, entry_usd)

    action = _action_for(calc=calc, pattern=pattern, item=item, request=request)
    best = (calc or {}).get("best") or {}
    record = {
        "action": action,
        "query": row.get("_quote_query") or _item_label(item),
        "notes": row.get("_quote_notes"),
        "market_hash_name": market_hash_name,
        "listing_id": row.get("listing_id"),
        "listing_url": row.get("url"),
        "listing_type": row.get("type"),
        "price_usd": round(entry_usd, 2) if entry_usd else None,
        "price_source": price_source,
        "auction_ends_in_seconds": _auction_seconds(row) if _is_auction(row) else None,
        "paint_seed": row.get("paint_seed"),
        "paint_index": row.get("paint_index"),
        "phase": row.get("phase") or _phase_text(row) or None,
        "float_value": row.get("float_value"),
        "image_url": row.get("image_url"),
        "reference": price_row,
        "pattern": pattern,
        "calculation": calc,
        "best_profit_cny": best.get("net_profit_cny"),
        "best_roi": best.get("roi_on_cost"),
        "best_exit": (best.get("raw") or {}).get("exit_quote", {}).get("venue"),
        "bid": bid,
        "missing_reason": missing_reason,
    }
    missing = None
    if missing_reason:
        missing = {
            "query": record["query"],
            "market_hash_name": market_hash_name,
            "listing_id": row.get("listing_id"),
            "reason": missing_reason,
            "price_source": price_source,
        }
    return record, missing


async def generate_quote_sheet(
    request: QuoteSheetRequest,
    *,
    csfloat_client: Any | None = None,
    csqaq_client: Any | None = None,
    fx_client: Any | None = None,
) -> QuoteSheetResult:
    warnings: list[str] = []
    watchlist = load_watchlist(request.watchlist) if request.watchlist else {"name": None, "settings": {}, "items": []}
    request = _request_with_watchlist_settings(request, watchlist)
    all_items = _watch_items(request, watchlist)
    total_items = len(all_items)
    items = all_items[: request.max_scan_items] if request.max_scan_items else all_items
    csfloat_client = csfloat_client or CSFloatClient(timeout=18.0)
    csqaq_client = csqaq_client or CSQAQClient()
    fx_client = fx_client or FXClient()

    usd_cny, fx_data = await _fx_rate(fx_client, warnings)
    semaphore = asyncio.Semaphore(request.concurrency)

    async def process_item(item: QuoteWatchItem) -> tuple[QuoteWatchItem, int, list[dict[str, Any]]]:
        async with semaphore:
            if rate_limited.is_set():
                return item, 0, []
            candidates = await _resolve_candidates(item, request, csqaq_client, warnings)
            if not candidates:
                warnings.append(f"{_item_label(item)}: no resolver candidates.")
                return item, 0, []
            try:
                rows = await _scan_item(item, candidates, request, csfloat_client, warnings)
            except CSFloatRateLimitError as exc:
                if not rate_limited.is_set():
                    warnings.append(str(exc))
                rate_limited.set()
                return item, len(candidates), []
            return item, len(candidates), rows

    rate_limited = asyncio.Event()
    processed = await asyncio.gather(*(process_item(item) for item in items))

    scanned_rows: list[tuple[QuoteWatchItem, dict[str, Any]]] = []
    seen_rows: set[str] = set()
    resolved_count = 0
    for item, candidate_count, rows in processed:
        resolved_count += candidate_count
        for row in rows:
            key = str(row.get("listing_id") or f"{row.get('market_hash_name')}:{row.get('price_usd')}:{row.get('paint_seed')}")
            if key in seen_rows:
                continue
            seen_rows.add(key)
            scanned_rows.append((item, row))

    names = sorted({str(row.get("market_hash_name")) for _, row in scanned_rows if row.get("market_hash_name")})
    price_map = await _price_map(names, request, csqaq_client, warnings)

    opportunities: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for item, row in scanned_rows:
        price_row = price_map.get(row.get("market_hash_name"))
        record, missing_row = _opportunity_row(
            row=row,
            item=item,
            request=request,
            usd_cny=usd_cny,
            price_row=price_row,
        )
        if missing_row:
            missing.append(missing_row)
        include_record = request.include_pass or record["action"] != "PASS"
        if record["action"] == "NEED_MANUAL" and record.get("missing_reason") == "no exit/reference price":
            # Generic rows with no exit reference are diagnostics, not quote candidates.
            # Tracked templates still come through as LABEL_ONLY from _action_for().
            include_record = request.include_pass
        if include_record:
            opportunities.append(record)

    opportunities.sort(key=_sort_key, reverse=True)
    opportunities = opportunities[: request.top_n]
    for index, row in enumerate(opportunities, start=1):
        row["rank"] = index

    counts: dict[str, int] = {}
    for row in opportunities:
        counts[row["action"]] = counts.get(row["action"], 0) + 1

    return QuoteSheetResult(
        generated_at=datetime.now(timezone.utc).isoformat(),
        summary={
            "watchlist": watchlist.get("name"),
            "items": total_items,
            "planned_items": len(items),
            "scan_truncated": len(items) < total_items,
            "concurrency": request.concurrency,
            "resolved_candidates": resolved_count,
            "scanned_listings": len(scanned_rows),
            "reference_names": len(names),
            "reference_hits": len(price_map),
            "reference_missing": max(0, len(names) - len(price_map)),
            "returned_opportunities": len(opportunities),
            "missing_data": len(missing),
            "action_counts": counts,
            "usd_cny": usd_cny,
            "fx": fx_data,
            "read_only": True,
        },
        config=request.model_dump(),
        opportunities=opportunities,
        missing_data=missing[:100],
        warnings=warnings,
    )


def _fmt_usd(value: Any) -> str:
    number = _as_float(value)
    return "-" if number is None else f"${number:,.2f}"


def _fmt_cny(value: Any) -> str:
    number = _as_float(value)
    return "-" if number is None else f"CNY {number:,.0f}"


def _fmt_roi(value: Any) -> str:
    number = _as_float(value)
    return "-" if number is None else f"{number * 100:.2f}%"


def _safe_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ").strip()


def render_quote_sheet_markdown(result: QuoteSheetResult) -> str:
    lines = [
        "# CS2 Quote Sheet",
        "",
        f"Generated: {result.generated_at}",
        f"Watchlist: {result.summary.get('watchlist') or '-'}",
        f"USD/CNY: {result.summary.get('usd_cny')}",
        "Mode: read-only research; no buying, selling, listing, login, cookies, or trade offers.",
        "",
        "## Summary",
        "",
    ]
    for key in ("items", "resolved_candidates", "scanned_listings", "returned_opportunities", "missing_data"):
        lines.append(f"- {key}: {result.summary.get(key)}")
    counts = result.summary.get("action_counts") or {}
    if counts:
        lines.append(f"- actions: {json.dumps(counts, ensure_ascii=False, sort_keys=True)}")
    if result.warnings:
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {_safe_cell(warning)}" for warning in result.warnings[:30])

    lines.extend(
        [
            "",
            "## Opportunities",
            "",
            "| # | Action | Item | Entry | Source | Profit | ROI | Exit | Template | Listing |",
            "|---:|---|---|---:|---|---:|---:|---|---|---|",
        ]
    )
    for row in result.opportunities:
        pattern_best = ((row.get("pattern") or {}).get("best") or {})
        template = pattern_best.get("tier") or ("tracked" if (row.get("pattern") or {}).get("is_tracked") else "-")
        listing = row.get("listing_url") or row.get("listing_id") or "-"
        lines.append(
            "| {rank} | {action} | {item} | {entry} | {source} | {profit} | {roi} | {exit} | {template} | {listing} |".format(
                rank=row.get("rank"),
                action=_safe_cell(row.get("action")),
                item=_safe_cell(row.get("market_hash_name")),
                entry=_fmt_usd(row.get("price_usd")),
                source=_safe_cell(row.get("price_source")),
                profit=_fmt_cny(row.get("best_profit_cny")),
                roi=_fmt_roi(row.get("best_roi")),
                exit=_safe_cell(row.get("best_exit") or "-"),
                template=_safe_cell(template),
                listing=_safe_cell(listing),
            )
        )

    bid_rows = [row for row in result.opportunities if row.get("bid")]
    if bid_rows:
        lines.extend(
            [
                "",
                "## Bid Windows",
                "",
                "| # | Item | Current Bid | Max Bid | Headroom | Target ROI | Ends In |",
                "|---:|---|---:|---:|---:|---:|---:|",
            ]
        )
        for row in bid_rows:
            bid = row.get("bid") or {}
            lines.append(
                "| {rank} | {item} | {current} | {max_bid} | {headroom} | {target_roi} | {ends} |".format(
                    rank=row.get("rank"),
                    item=_safe_cell(row.get("market_hash_name")),
                    current=_fmt_usd(bid.get("current_bid_usd")),
                    max_bid=_fmt_usd(bid.get("max_bid_usd")),
                    headroom=_fmt_usd(bid.get("headroom_usd")),
                    target_roi=_fmt_roi(bid.get("target_roi")),
                    ends=_safe_cell(row.get("auction_ends_in_seconds")),
                )
            )

    if result.missing_data:
        lines.extend(["", "## Missing Data", ""])
        for row in result.missing_data[:50]:
            lines.append(
                f"- {_safe_cell(row.get('market_hash_name'))}: {_safe_cell(row.get('reason'))} ({_safe_cell(row.get('price_source'))})"
            )
    lines.append("")
    return "\n".join(lines)


def write_quote_sheet_outputs(
    result: QuoteSheetResult,
    *,
    out_dir: Path | str = BASE_DIR / "outputs" / "quote_sheets",
    output_name: str | None = None,
    formats: tuple[str, ...] = ("md", "json"),
) -> dict[str, str]:
    out_path = Path(out_dir)
    if not out_path.is_absolute():
        out_path = BASE_DIR / out_path
    out_path.mkdir(parents=True, exist_ok=True)
    safe_name = output_name or result.config.get("output_name") or result.summary.get("watchlist") or "quote_sheet"
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", str(safe_name)).strip("_") or "quote_sheet"
    stamp = result.generated_at[:10]
    base = out_path / f"{stamp}_{safe_name}"
    written: dict[str, str] = {}
    if "json" in formats:
        path = base.with_suffix(".json")
        path.write_text(json.dumps(result.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
        written["json"] = str(path)
    if "md" in formats:
        path = base.with_suffix(".md")
        path.write_text(render_quote_sheet_markdown(result), encoding="utf-8")
        written["md"] = str(path)
    return written
