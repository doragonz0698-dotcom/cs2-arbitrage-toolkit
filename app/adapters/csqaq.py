from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Iterable

import httpx


_PRICE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _compact_search_text(text: str) -> str:
    return "".join(ch for ch in str(text or "").lower() if ch.isalnum() or "\u4e00" <= ch <= "\u9fff")


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw in (None, ""):
        return default
    try:
        return float(raw)
    except ValueError:
        return default


class CSQAQClient:
    BASE_URL = "https://api.csqaq.com/api/v1"

    def __init__(self, api_token: str | None = None, timeout: float = 30.0):
        self.api_token = (api_token or os.getenv("CSQAQ_API_TOKEN") or os.getenv("CSQAQ_API_KEY") or "").strip() or None
        self.timeout = timeout
        self.reference_ttl = _env_float("CSQAQ_REFERENCE_TTL_SECONDS", 600.0)
        root = Path(os.getenv("CSQAQ_CACHE_PATH", "data/csqaq_prices_cache.json"))
        self.cache_path = root if root.is_absolute() else Path.cwd() / root

    def _headers(self) -> dict[str, str]:
        if not self.api_token:
            raise RuntimeError("Missing CSQAQ token: set CSQAQ_API_TOKEN in .env and restart the app.")
        return {"ApiToken": self.api_token, "Content-Type": "application/json"}

    @staticmethod
    def _chunked(items: list[str], n: int) -> Iterable[list[str]]:
        for i in range(0, len(items), n):
            yield items[i : i + n]

    async def prices_by_market_hash_names(self, market_hash_names: list[str]) -> dict[str, Any]:
        names: list[str] = []
        seen: set[str] = set()
        for name in market_hash_names:
            clean = str(name or "").strip()
            if clean and clean not in seen:
                seen.add(clean)
                names.append(clean)
        if not names:
            return {"success": {}, "error": [], "normalized": {}, "source": "csqaq.direct"}

        now = time.time()
        normalized: dict[str, Any] = {}
        missing: list[str] = []
        for name in names:
            cached = _PRICE_CACHE.get(name)
            if cached and now - cached[0] < self.reference_ttl:
                normalized[name] = dict(cached[1])
            else:
                missing.append(name)

        all_success: dict[str, Any] = {}
        all_errors: list[str] = []
        if missing:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                for chunk in self._chunked(missing, 50):
                    resp = await client.post(
                        f"{self.BASE_URL}/goods/getPriceByMarketHashName",
                        headers=self._headers(),
                        json={"marketHashNameList": chunk},
                    )
                    self._raise_for_status(resp, endpoint="getPriceByMarketHashName")
                    payload = resp.json()
                    code = payload.get("code")
                    if code not in (200, "200", None):
                        msg = payload.get("msg") or payload.get("message") or "unknown error"
                        raise RuntimeError(f"CSQAQ returned non-success code {code}: {msg}")
                    data = payload.get("data") or {}
                    success = data.get("success") or {}
                    error = data.get("error") or []
                    all_success.update(success)
                    all_errors.extend(str(x) for x in error)

            for name, row in all_success.items():
                value = self.normalize_price_row(row)
                normalized[name] = value
                _PRICE_CACHE[name] = (now, value)

        return {
            "success": all_success,
            "error": all_errors,
            "normalized": normalized,
            "missing": [name for name in names if name not in normalized],
            "source": "csqaq.direct+memory_cache" if normalized and missing else "csqaq.memory_cache",
            "cache": {"ttl_seconds": self.reference_ttl, "memory_hits": len(names) - len(missing), "network_misses": len(missing)},
        }

    async def fetch_all_goods_info(self) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=max(self.timeout, 120.0)) as client:
            resp = await client.post(
                f"{self.BASE_URL}/goods/get_all_goods_info",
                headers=self._headers(),
            )
            self._raise_for_status(resp, endpoint="get_all_goods_info")
            payload = resp.json()
        code = payload.get("code")
        if code not in (200, "200", None):
            msg = payload.get("msg") or payload.get("message") or "unknown error"
            raise RuntimeError(f"CSQAQ returned non-success code {code}: {msg}")
        data = payload.get("data") or []
        if not isinstance(data, list):
            raise RuntimeError("CSQAQ get_all_goods_info returned non-list data.")
        return data

    async def search_suggest(self, text: str, *, limit: int = 8) -> dict[str, Any]:
        query = str(text or "").strip()
        if not query:
            return {"source": "csqaq.suggest", "suggestions": []}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.BASE_URL}/search/suggest",
                headers=self._headers(),
                params={"text": query},
            )
            self._raise_for_status(resp, endpoint="search_suggest")
            payload = resp.json()
        code = payload.get("code") if isinstance(payload, dict) else None
        if code not in (200, "200", None):
            msg = payload.get("msg") or payload.get("message") or "unknown error"
            raise RuntimeError(f"CSQAQ returned non-success code {code}: {msg}")
        data = payload.get("data") if isinstance(payload, dict) else payload
        if isinstance(data, dict):
            rows = data.get("list") or data.get("rows") or data.get("suggestions") or data.get("data") or []
        else:
            rows = data or []
        cache_by_id = self._cache_market_hash_by_good_id()
        suggestions: list[dict[str, Any]] = []
        for row in rows if isinstance(rows, list) else []:
            item = self.normalize_suggest_row(row, cache_by_id=cache_by_id)
            if not item:
                continue
            suggestions.append(item)
            if len(suggestions) >= max(1, min(limit, 20)):
                break
        return {"source": "csqaq.suggest", "suggestions": suggestions}

    async def search_good_ids(self, search: str, *, limit: int = 20) -> dict[str, Any]:
        query = str(search or "").strip()
        if not query:
            return {"source": "csqaq.good_id", "suggestions": []}

        cached = self.search_cached_goods(query, limit=limit)
        if cached:
            return {"source": "csqaq.full_cache", "suggestions": cached}

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{self.BASE_URL}/info/get_good_id",
                headers=self._headers(),
                json={
                    "page_index": 1,
                    "page_size": max(1, min(limit, 50)),
                    "search": query,
                },
            )
            self._raise_for_status(resp, endpoint="get_good_id")
            payload = resp.json()
        code = payload.get("code") if isinstance(payload, dict) else None
        if code not in (200, "200", None):
            msg = payload.get("msg") or payload.get("message") or "unknown error"
            raise RuntimeError(f"CSQAQ returned non-success code {code}: {msg}")

        data = payload.get("data") if isinstance(payload, dict) else {}
        rows = data.get("data") if isinstance(data, dict) else data
        if isinstance(rows, dict):
            iterable = rows.values()
        elif isinstance(rows, list):
            iterable = rows
        else:
            iterable = []

        suggestions: list[dict[str, Any]] = []
        for row in iterable:
            item = self.normalize_good_id_row(row)
            if not item:
                continue
            suggestions.append(item)
            if len(suggestions) >= max(1, min(limit, 50)):
                break
        return {"source": "csqaq.good_id", "suggestions": suggestions}

    async def refresh_all_goods_cache(self) -> dict[str, Any]:
        rows = await self.fetch_all_goods_info()
        normalized = {}
        for row in rows:
            mh = row.get("market_hash_name") or row.get("marketHashName")
            if mh:
                normalized[mh] = self.normalize_price_row(row)
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        blob = {
            "source": "csqaq.full_cache",
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "count": len(rows),
            "normalized_count": len(normalized),
            "rows": rows,
            "normalized": normalized,
        }
        self.cache_path.write_text(json.dumps(blob, ensure_ascii=False), encoding="utf-8")
        return {k: blob[k] for k in ("source", "fetched_at", "count", "normalized_count")}

    def load_cache(self) -> dict[str, Any]:
        if not self.cache_path.exists():
            return {"source": "csqaq.full_cache", "exists": False, "normalized": {}}
        data = json.loads(self.cache_path.read_text(encoding="utf-8"))
        data["exists"] = True
        return data

    def lookup_cache(self, market_hash_names: list[str]) -> dict[str, Any]:
        cache = self.load_cache()
        normalized = cache.get("normalized") or {}
        found = {name: normalized[name] for name in market_hash_names if name in normalized}
        missing = [name for name in market_hash_names if name not in found]
        return {
            "source": "csqaq.cache",
            "exists": cache.get("exists", False),
            "fetched_at": cache.get("fetched_at"),
            "count": cache.get("count"),
            "normalized": found,
            "missing": missing,
        }

    def search_cached_goods(self, search: str, *, limit: int = 20) -> list[dict[str, Any]]:
        query = _compact_search_text(search)
        if not query:
            return []
        cache = self.load_cache()
        rows = cache.get("rows") or []
        normalized = cache.get("normalized") or {}
        candidates: list[tuple[int, dict[str, Any]]] = []

        def add(row: dict[str, Any], score: int) -> None:
            item = self.normalize_good_id_row(row)
            if item:
                candidates.append((score, item))

        if isinstance(rows, list):
            for row in rows:
                if not isinstance(row, dict):
                    continue
                name_cn = str(row.get("name") or row.get("name_cn") or "").strip()
                market_hash_name = str(row.get("market_hash_name") or row.get("marketHashName") or "").strip()
                blob = _compact_search_text(" ".join(x for x in (name_cn, market_hash_name) if x))
                if not blob:
                    continue
                if query in {_compact_search_text(name_cn), _compact_search_text(market_hash_name)}:
                    add(row, 100)
                elif query in blob:
                    add(row, 80)
        elif isinstance(normalized, dict):
            for market_hash_name, row in normalized.items():
                if isinstance(row, dict):
                    name_cn = str(row.get("name_cn") or "").strip()
                    source = dict(row)
                    source.setdefault("market_hash_name", market_hash_name)
                else:
                    name_cn = ""
                    source = {"market_hash_name": market_hash_name}
                blob = _compact_search_text(" ".join(x for x in (name_cn, str(market_hash_name)) if x))
                if query and query in blob:
                    add(source, 75)

        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for _, item in sorted(candidates, key=lambda pair: pair[0], reverse=True):
            key = item.get("market_hash_name") or item.get("good_id") or item.get("value")
            if not key or str(key) in seen:
                continue
            seen.add(str(key))
            out.append(item)
            if len(out) >= max(1, min(limit, 50)):
                break
        return out

    def _cache_market_hash_by_good_id(self) -> dict[str, str]:
        cache = self.load_cache()
        rows = cache.get("rows") or []
        out: dict[str, str] = {}
        if not isinstance(rows, list):
            return out
        for row in rows:
            if not isinstance(row, dict):
                continue
            gid = row.get("id") or row.get("goodId")
            market_hash_name = row.get("market_hash_name") or row.get("marketHashName")
            if gid not in (None, "") and market_hash_name:
                out[str(gid)] = str(market_hash_name)
        return out

    @staticmethod
    def _raise_for_status(resp: httpx.Response, *, endpoint: str) -> None:
        if resp.status_code == 401:
            if endpoint == "get_all_goods_info":
                raise RuntimeError(
                    "CSQAQ 401 Unauthorized: token missing/wrong, current IP is not whitelisted, "
                    "or the full-cache endpoint requires enterprise permission. Use direct by-name lookup first."
                )
            raise RuntimeError(
                "CSQAQ 401 Unauthorized: token missing/wrong, current IP is not whitelisted, "
                "or this endpoint is not enabled for the account."
            )
        if resp.status_code == 403:
            raise RuntimeError("CSQAQ 403 Forbidden: account permission or IP whitelist rejected this endpoint.")
        if resp.status_code == 429:
            raise RuntimeError("CSQAQ 429 Rate limited: wait before refreshing or reduce batch frequency.")
        resp.raise_for_status()

    @staticmethod
    def normalize_price_row(row: dict[str, Any]) -> dict[str, Any]:
        def pick(*keys: str) -> Any:
            for key in keys:
                if key in row and row.get(key) not in (None, ""):
                    return row.get(key)
            return None

        def f(*keys: str) -> float | None:
            value = pick(*keys)
            try:
                return float(value) if value not in (None, "") else None
            except Exception:
                return None

        def i(*keys: str) -> int | None:
            value = pick(*keys)
            try:
                return int(float(value)) if value not in (None, "") else None
            except Exception:
                return None

        return {
            "source": "csqaq",
            "good_id": pick("id", "goodId"),
            "market_hash_name": pick("market_hash_name", "marketHashName"),
            "name_cn": pick("name"),
            "buff_sell_price": f("buff_sell_price", "buffSellPrice"),
            "buff_sell_num": i("buff_sell_num", "buffSellNum"),
            "buff_buy_price": f("buff_buy_price", "buffBuyPrice"),
            "buff_buy_num": i("buff_buy_num", "buffBuyNum"),
            "yyyp_sell_price": f("yyyp_sell_price", "yyypSellPrice"),
            "yyyp_sell_num": i("yyyp_sell_num", "yyypSellNum"),
            "yyyp_buy_price": f("yyyp_buy_price", "yyypBuyPrice"),
            "yyyp_buy_num": i("yyyp_buy_num", "yyypBuyNum"),
            "steam_sell_price": f("steam_sell_price", "steamSellPrice"),
            "steam_sell_num": i("steam_sell_num", "steamSellNum"),
            "steam_buy_price": f("steam_buy_price", "steamBuyPrice"),
            "steam_buy_num": i("steam_buy_num", "steamBuyNum"),
            "updated_at": pick("updated_at", "updatedAt"),
            "statistic_at": pick("statistic_at", "statisticAt"),
            "raw": row,
        }

    @staticmethod
    def normalize_good_id_row(row: Any) -> dict[str, Any] | None:
        if not isinstance(row, dict):
            return None

        def pick(*keys: str) -> Any:
            for key in keys:
                if key in row and row.get(key) not in (None, ""):
                    return row.get(key)
            return None

        gid = pick("id", "goodId", "goodsId", "good_id")
        name_cn = pick("name", "name_cn", "nameCn", "value", "label", "text")
        market_hash_name = pick(
            "market_hash_name",
            "marketHashName",
            "market_hash",
            "marketHash",
            "market_name",
            "marketName",
        )
        if not market_hash_name:
            return None
        return {
            "good_id": str(gid) if gid not in (None, "") else None,
            "value": str(name_cn or market_hash_name),
            "name_cn": str(name_cn) if name_cn not in (None, "") else None,
            "market_hash_name": str(market_hash_name),
            "raw": row,
        }

    @staticmethod
    def normalize_suggest_row(row: Any, *, cache_by_id: dict[str, str] | None = None) -> dict[str, Any] | None:
        if isinstance(row, str):
            value = row.strip()
            if not value:
                return None
            return {"good_id": None, "value": value, "market_hash_name": value, "raw": row}
        if not isinstance(row, dict):
            return None

        def pick(*keys: str) -> Any:
            for key in keys:
                if key in row and row.get(key) not in (None, ""):
                    return row.get(key)
            return None

        gid = pick("id", "goodId", "goodsId", "good_id")
        value = pick("value", "name", "name_cn", "nameCn", "label", "text")
        market_hash_name = pick(
            "market_hash_name",
            "marketHashName",
            "market_hash",
            "marketHash",
            "market_name",
            "marketName",
        )
        if not market_hash_name and gid not in (None, "") and cache_by_id:
            market_hash_name = cache_by_id.get(str(gid))
        if not market_hash_name and isinstance(value, str) and "|" in value:
            market_hash_name = value
        if not value and market_hash_name:
            value = market_hash_name
        if not value and not market_hash_name:
            return None
        return {
            "good_id": str(gid) if gid not in (None, "") else None,
            "value": str(value or market_hash_name),
            "market_hash_name": str(market_hash_name) if market_hash_name else None,
            "raw": row,
        }
