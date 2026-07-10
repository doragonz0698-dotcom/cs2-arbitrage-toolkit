from __future__ import annotations

import os
import time
from urllib.parse import urlparse

import httpx

from ..models import WebSearchResult


_BRAVE_CACHE: dict[tuple[str, int, tuple[str, ...], str | None], tuple[float, list[WebSearchResult]]] = {}


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw in (None, ""):
        return default
    try:
        return float(raw)
    except ValueError:
        return default


class BraveSearchClient:
    def __init__(self, api_key: str | None = None, endpoint: str | None = None, timeout: float = 12.0):
        self.api_key = api_key or os.getenv("BRAVE_API_KEY") or None
        self.endpoint = endpoint or os.getenv("BRAVE_SEARCH_ENDPOINT") or "https://api.search.brave.com/res/v1/web/search"
        self.timeout = timeout
        self.cache_ttl = _env_float("BRAVE_CACHE_TTL_SECONDS", 900.0)

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise RuntimeError("No Brave API key configured. Set BRAVE_API_KEY in .env and restart the app.")
        return {
            "X-Subscription-Token": self.api_key,
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
        }

    async def search(
        self,
        query: str,
        *,
        count: int = 8,
        allowed_domains: list[str] | None = None,
        freshness: str | None = None,
    ) -> list[WebSearchResult]:
        allow = tuple(sorted(d.lower().strip() for d in (allowed_domains or []) if d.strip()))
        key = (query.strip(), min(max(count, 1), 20), allow, freshness)
        cached = _BRAVE_CACHE.get(key)
        now = time.time()
        if cached and now - cached[0] < self.cache_ttl:
            return [r.model_copy() for r in cached[1]]

        params: dict[str, object] = {
            "q": query,
            "count": key[1],
            "text_decorations": False,
        }
        if freshness:
            params["freshness"] = freshness

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(self.endpoint, params=params, headers=self._headers())
            if resp.status_code == 429:
                raise RuntimeError("Brave rate limited this request. Wait a bit or reduce GPT analysis count.")
            resp.raise_for_status()
            payload = resp.json()

        web_results = (payload.get("web") or {}).get("results") or []
        results: list[WebSearchResult] = []
        for row in web_results:
            url = str(row.get("url") or "")
            if not url:
                continue
            if allow and not self._domain_allowed(url, list(allow)):
                continue
            results.append(
                WebSearchResult(
                    title=str(row.get("title") or "Untitled"),
                    url=url,
                    snippet=row.get("description") or row.get("snippet"),
                    source="brave",
                    rank=len(results) + 1,
                )
            )
            if len(results) >= key[1]:
                break
        _BRAVE_CACHE[key] = (now, [r.model_copy() for r in results])
        return results

    @staticmethod
    def _domain_allowed(url: str, allowed_domains: list[str]) -> bool:
        host = urlparse(url).netloc.lower().lstrip("www.")
        return any(host == d or host.endswith("." + d) for d in allowed_domains)
