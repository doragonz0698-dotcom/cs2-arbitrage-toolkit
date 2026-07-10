from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from typing import Any

import httpx


_FX_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw in (None, ""):
        return default
    try:
        return float(raw)
    except ValueError:
        return default


class FXClient:
    def __init__(self, timeout: float | None = None):
        self.timeout = timeout or _env_float("FX_TIMEOUT_SECONDS", 8.0)
        self.cache_ttl = _env_float("FX_CACHE_TTL_SECONDS", 300.0)

    async def get_usd_cny(self) -> dict[str, Any]:
        cached = _FX_CACHE.get("USDCNY")
        now = time.time()
        if cached and now - cached[0] < self.cache_ttl:
            data = dict(cached[1])
            data["cache"] = {"hit": True, "ttl_seconds": self.cache_ttl}
            return data

        errors: list[str] = []
        for getter in (self._from_yahoo, self._from_open_er_api):
            try:
                data = await getter()
                if data and data.get("rate"):
                    data["cache"] = {"hit": False, "ttl_seconds": self.cache_ttl}
                    _FX_CACHE["USDCNY"] = (now, data)
                    return data
            except Exception as exc:
                errors.append(f"{getter.__name__}: {exc}")
        raise RuntimeError("All FX providers failed: " + " | ".join(errors))

    async def _from_yahoo(self) -> dict[str, Any]:
        url = "https://query1.finance.yahoo.com/v8/finance/chart/USDCNY=X"
        params = {"range": "1d", "interval": "1m"}
        headers = {"User-Agent": "Mozilla/5.0 cs2-arbitrage-toolkit"}
        async with httpx.AsyncClient(timeout=self.timeout, headers=headers) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            payload = resp.json()

        result = ((payload.get("chart") or {}).get("result") or [None])[0]
        if not result:
            raise RuntimeError("Yahoo returned no chart result")
        meta = result.get("meta") or {}
        rate = meta.get("regularMarketPrice") or meta.get("previousClose")
        if not rate:
            quotes = (((result.get("indicators") or {}).get("quote") or [None])[0] or {})
            closes = [x for x in (quotes.get("close") or []) if x]
            if closes:
                rate = closes[-1]
        if not rate:
            raise RuntimeError("Yahoo response had no usable rate")

        ts = None
        timestamps = result.get("timestamp") or []
        if timestamps:
            ts = datetime.fromtimestamp(timestamps[-1], tz=timezone.utc).isoformat()
        return {
            "pair": "USD/CNY",
            "rate": round(float(rate), 6),
            "provider": "Yahoo Finance USDCNY=X",
            "as_of": ts or datetime.now(timezone.utc).isoformat(),
            "is_realtime": True,
            "note": "Convenience quote; verify settlement rate for large trades.",
        }

    async def _from_open_er_api(self) -> dict[str, Any]:
        url = "https://open.er-api.com/v6/latest/USD"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            payload = resp.json()
        rate = (payload.get("rates") or {}).get("CNY")
        if not rate:
            raise RuntimeError("open.er-api returned no CNY rate")
        return {
            "pair": "USD/CNY",
            "rate": round(float(rate), 6),
            "provider": "open.er-api.com",
            "as_of": payload.get("time_last_update_utc") or datetime.now(timezone.utc).isoformat(),
            "is_realtime": False,
            "note": "Fallback daily FX rate.",
        }
