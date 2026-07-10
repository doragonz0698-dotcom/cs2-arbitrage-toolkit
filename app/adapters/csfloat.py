from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import os
import time
from typing import Any

import httpx

from ..models import CSFloatListing


class CSFloatRateLimitError(RuntimeError):
    pass


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw in (None, ""):
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw in (None, ""):
        return default
    try:
        return int(raw)
    except ValueError:
        return default


class CSFloatClient:
    BASE_URL = "https://csfloat.com/api/v1"

    def __init__(self, api_key: str | None = None, timeout: float = 12.0):
        self.api_key = api_key or os.getenv("CSFLOAT_API_KEY") or None
        self.timeout = timeout
        self.min_interval_seconds = max(0.0, _env_float("CSFLOAT_MIN_INTERVAL_SECONDS", 2.0))
        self.rate_limit_cooldown_seconds = max(1.0, _env_float("CSFLOAT_429_COOLDOWN_SECONDS", 900.0))
        self.max_retries = max(0, _env_int("CSFLOAT_MAX_RETRIES", 0))
        self._request_lock = asyncio.Lock()
        self._last_request_at = 0.0
        self._cooldown_until = 0.0

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            return {}
        return {"Authorization": self.api_key}

    async def _wait_for_slot(self) -> None:
        now = time.monotonic()
        if now < self._cooldown_until:
            wait = max(1.0, self._cooldown_until - now)
            raise CSFloatRateLimitError(
                f"CSFloat 429 cooldown active for about {wait:.0f}s. "
                "Stop scanning and wait before retrying."
            )
        async with self._request_lock:
            now = time.monotonic()
            if now < self._cooldown_until:
                wait = max(1.0, self._cooldown_until - now)
                raise CSFloatRateLimitError(
                    f"CSFloat 429 cooldown active for about {wait:.0f}s. "
                    "Stop scanning and wait before retrying."
                )
            wait = self.min_interval_seconds - (now - self._last_request_at)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request_at = time.monotonic()

    def _cooldown_from_response(self, resp: httpx.Response) -> float:
        retry_after = resp.headers.get("Retry-After")
        if retry_after:
            try:
                return max(1.0, float(retry_after))
            except ValueError:
                pass
        return self.rate_limit_cooldown_seconds

    def _is_cloudflare_rate_limited(self, resp: httpx.Response) -> bool:
        if resp.status_code == 429:
            return True
        server = str(resp.headers.get("server") or "").lower()
        content_type = str(resp.headers.get("content-type") or "").lower()
        if "cloudflare" not in server and "html" not in content_type:
            return False
        text = resp.text[:8000].lower()
        return (
            "error 1015" in text
            or "error code: 1015" in text
            or "you are being rate limited" in text
            or "temporarily blocked you from accessing" in text
        )

    async def get_listings(
        self,
        *,
        market_hash_name: str | None = None,
        listing_type: str | None = None,
        sort_by: str = "lowest_price",
        limit: int = 50,
        min_price_usd: float | None = None,
        max_price_usd: float | None = None,
        min_float: float | None = None,
        max_float: float | None = None,
        paint_index: int | None = None,
        paint_seed: int | None = None,
        cursor: str | None = None,
    ) -> list[CSFloatListing]:
        params: dict[str, Any] = {"sort_by": sort_by, "limit": min(max(limit, 1), 50)}
        if market_hash_name:
            params["market_hash_name"] = market_hash_name
        if listing_type:
            params["type"] = listing_type
        if min_price_usd is not None:
            params["min_price"] = int(round(min_price_usd * 100))
        if max_price_usd is not None:
            params["max_price"] = int(round(max_price_usd * 100))
        if min_float is not None:
            params["min_float"] = min_float
        if max_float is not None:
            params["max_float"] = max_float
        if paint_index is not None:
            params["paint_index"] = paint_index
        if paint_seed is not None:
            params["paint_seed"] = paint_seed
        if cursor:
            params["cursor"] = cursor

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(self.max_retries + 1):
                await self._wait_for_slot()
                resp = await client.get(f"{self.BASE_URL}/listings", params=params, headers=self._headers())
                if self._is_cloudflare_rate_limited(resp):
                    cooldown = self._cooldown_from_response(resp)
                    self._cooldown_until = max(self._cooldown_until, time.monotonic() + cooldown)
                    if attempt < self.max_retries and cooldown <= 60:
                        await asyncio.sleep(cooldown)
                        continue
                    raise CSFloatRateLimitError(
                        f"CSFloat/Cloudflare rate limited this client. Cooling down for about {cooldown:.0f}s; "
                        "reduce concurrency/max-items or wait before retrying."
                    )
                if resp.status_code == 403 and not self.api_key:
                    raise RuntimeError("CSFloat 403: missing CSFLOAT_API_KEY. Add it to .env and restart the app.")
                resp.raise_for_status()
                payload = resp.json()
                break

        rows = payload if isinstance(payload, list) else payload.get("data") or payload.get("listings") or []
        return [self._normalize_listing(row) for row in rows]

    def _normalize_listing(self, row: dict[str, Any]) -> CSFloatListing:
        item = row.get("item") or {}
        seller = row.get("seller") or {}
        stats = seller.get("statistics") or {}
        auction = (
            row.get("auction")
            or row.get("auction_details")
            or row.get("auctionDetails")
            or row.get("auction_info")
            or {}
        )
        if not isinstance(auction, dict):
            auction = {}
        price_cents = row.get("price") or 0
        try:
            price_usd = float(price_cents) / 100.0
        except Exception:
            price_usd = 0.0
        listing_id = str(row.get("id") or "")
        fade = self._fade_info(item)
        auction_end_value = self._first_present(
            auction,
            row,
            keys=(
                "ends_at",
                "end_at",
                "end_time",
                "endTime",
                "expires_at",
                "expiresAt",
                "finish_time",
                "finishTime",
                "auction_ends_at",
            ),
        )
        auction_ends_at, auction_ends_in = self._parse_auction_end(auction_end_value)
        if auction_ends_in is None:
            seconds_value = self._first_present(
                auction,
                row,
                keys=(
                    "ends_in",
                    "end_in",
                    "time_left",
                    "timeLeft",
                    "expires_in",
                    "expiresIn",
                    "remaining_seconds",
                    "remainingSeconds",
                    "auction_ends_in_seconds",
                ),
            )
            auction_ends_in = self._parse_seconds(seconds_value)
            if auction_ends_in is not None:
                auction_ends_at = (
                    datetime.now(timezone.utc)
                    .timestamp()
                    + auction_ends_in
                )
                auction_ends_at = datetime.fromtimestamp(auction_ends_at, timezone.utc).isoformat()
        highest_bid = self._money_cents_to_usd(
            self._first_present(
                auction,
                row,
                keys=(
                    "current_bid",
                    "currentBid",
                    "highest_bid",
                    "highestBid",
                    "top_bid",
                    "topBid",
                    "bid",
                    "auction_highest_bid",
                    "auction_highest_bid_usd",
                ),
            )
        )
        min_next_bid = self._money_cents_to_usd(
            self._first_present(
                auction,
                row,
                keys=(
                    "min_next_bid",
                    "minNextBid",
                    "minimum_next_bid",
                    "minimumNextBid",
                    "next_bid",
                    "nextBid",
                    "minimum_bid",
                    "minimumBid",
                    "auction_min_next_bid",
                    "auction_min_next_bid_usd",
                ),
            )
        )
        if str(row.get("type") or "").lower() == "auction" and highest_bid is None and price_usd > 0:
            highest_bid = round(price_usd, 2)
        return CSFloatListing(
            listing_id=listing_id,
            type=row.get("type"),
            price_usd=round(price_usd, 2),
            auction_ends_at=auction_ends_at,
            auction_ends_in_seconds=auction_ends_in,
            auction_highest_bid_usd=highest_bid,
            auction_min_next_bid_usd=min_next_bid,
            market_hash_name=item.get("market_hash_name"),
            float_value=item.get("float_value"),
            paint_seed=item.get("paint_seed"),
            paint_index=item.get("paint_index"),
            phase=item.get("phase"),
            fade_percentage=fade.get("percentage"),
            fade_rank=fade.get("rank"),
            fade_type=fade.get("type"),
            tradable=item.get("tradable"),
            watchers=row.get("watchers"),
            seller_total_trades=stats.get("total_trades"),
            image_url=self._item_image_url(item),
            url=f"https://csfloat.com/item/{listing_id}" if listing_id else None,
            raw=row,
        )

    def _item_image_url(self, item: dict[str, Any]) -> str | None:
        for key in ("image_url", "image", "icon_url_large", "icon_url"):
            value = item.get(key)
            if not isinstance(value, str) or not value.strip():
                continue
            value = value.strip()
            if value.startswith(("http://", "https://")):
                return value
            return f"https://community.cloudflare.steamstatic.com/economy/image/{value}"
        images = item.get("images")
        if isinstance(images, list):
            for value in images:
                if isinstance(value, str) and value.strip():
                    value = value.strip()
                    if value.startswith(("http://", "https://")):
                        return value
                    return f"https://community.cloudflare.steamstatic.com/economy/image/{value}"
        return None

    def _fade_info(self, item: dict[str, Any]) -> dict[str, Any]:
        fade = item.get("fade")
        if not isinstance(fade, dict):
            fade = {}
        out: dict[str, Any] = {
            "percentage": fade.get("percentage") or item.get("fade_percentage") or item.get("fade_percent"),
            "rank": fade.get("rank") or item.get("fade_rank"),
            "type": fade.get("type") or item.get("fade_type"),
        }
        for key in ("percentage", "rank"):
            if out.get(key) in (None, ""):
                continue
            try:
                number = float(out[key])
                out[key] = int(number) if key == "rank" else number
            except (TypeError, ValueError):
                out[key] = None
        if out.get("type") is not None:
            out["type"] = str(out["type"])
        return out

    def _first_present(self, *containers: dict[str, Any], keys: tuple[str, ...]) -> Any:
        for container in containers:
            if not isinstance(container, dict):
                continue
            for key in keys:
                value = container.get(key)
                if value not in (None, ""):
                    return value
        return None

    def _money_cents_to_usd(self, value: Any) -> float | None:
        if value in (None, ""):
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        if number <= 0:
            return None
        return round(number / 100.0, 2)

    def _parse_seconds(self, value: Any) -> float | None:
        if value in (None, ""):
            return None
        try:
            seconds = float(value)
        except (TypeError, ValueError):
            return None
        if seconds < 0:
            return None
        return seconds

    def _parse_auction_end(self, value: Any) -> tuple[str | None, float | None]:
        if value in (None, ""):
            return None, None
        now = datetime.now(timezone.utc)
        if isinstance(value, (int, float)):
            timestamp = float(value)
            if timestamp > 1_000_000_000_000:
                timestamp /= 1000.0
            if timestamp > 1_000_000_000:
                end = datetime.fromtimestamp(timestamp, timezone.utc)
                return end.isoformat(), (end - now).total_seconds()
            if timestamp >= 0:
                end = now.timestamp() + timestamp
                return datetime.fromtimestamp(end, timezone.utc).isoformat(), timestamp
            return None, None
        text = str(value).strip()
        if not text:
            return None, None
        try:
            end = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None, None
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
        return end.isoformat(), (end - now).total_seconds()
