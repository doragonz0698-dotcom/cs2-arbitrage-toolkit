from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from .adapters.brave_search import BraveSearchClient
from .adapters.csfloat import CSFloatClient
from .adapters.csqaq import CSQAQClient
from .adapters.fx import FXClient
from .agent import run_agent_chat, save_agent_feedback
from .ai import analyze_with_gpt
from .calc import calculate_trade, evaluate_opportunity
from .models import (
    AgentChatInput,
    AgentFeedbackInput,
    AIAnalyzeInput,
    BulkOpportunityInput,
    BulkOpportunityResponse,
    BulkOpportunityRowResult,
    CSQAQCacheLookupRequest,
    CSQAQPriceByNameRequest,
    ManualTradeInput,
    OpportunityInput,
    WebSearchRequest,
)
from .patterns import classify_pattern, evaluate_template_listing, pattern_database_summary
from .presets import candidates_from_csqaq_suggestions, resolve_csfloat_search
from .quote_sheet import QuoteSheetRequest, generate_quote_sheet
from .search_resolver_ai import resolve_search_with_ai

if os.getenv("CS2_SKIP_DOTENV") != "1":
    load_dotenv()

APP_API_KEY = os.getenv("APP_API_KEY")
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
VERSION = "0.15.0"

app = FastAPI(
    title="CS2 Arbitrage Toolkit",
    version=VERSION,
    description="Read-only CS2 skin arbitrage toolkit.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def require_tool_key(x_tool_key: Optional[str] = Header(default=None)) -> None:
    if APP_API_KEY and APP_API_KEY != "change-me-long-random-string" and x_tool_key != APP_API_KEY:
        raise HTTPException(status_code=401, detail="Missing or invalid X-Tool-Key")


@app.get("/health", tags=["system"])
async def health():
    return {
        "ok": True,
        "service": "cs2-arbitrage-toolkit",
        "version": VERSION,
        "features": [
            "structured_ai_resolver",
            "candidate_selection_ui",
            "pattern_template_db",
            "pattern_premium_alerts",
            "agent_chat_api_mode",
            "agent_codex_bridge_mode",
            "csfloat",
            "bulk_calc",
            "csqaq_prices",
            "fx_cache",
            "brave_cache",
            "gpt_analysis",
            "quote_sheet_report",
        ],
    }


@app.get("/ui", response_class=HTMLResponse, tags=["system"])
async def ui():
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="UI file missing")
    return HTMLResponse(index_path.read_text(encoding="utf-8"))


@app.get("/api/v1/patterns/db", tags=["patterns"], dependencies=[Depends(require_tool_key)])
async def patterns_db():
    return pattern_database_summary()


@app.get("/api/v1/patterns/classify", tags=["patterns"], dependencies=[Depends(require_tool_key)])
async def patterns_classify(
    market_hash_name: str = Query(..., min_length=1),
    paint_seed: Optional[int] = Query(None, ge=0, le=1000),
    paint_index: Optional[int] = Query(None),
    price_usd: Optional[float] = Query(None, ge=0),
    reference_price_cny: Optional[float] = Query(None, gt=0),
    usd_cny: Optional[float] = Query(None, gt=0),
):
    if price_usd is None and reference_price_cny is None and usd_cny is None:
        return classify_pattern(
            market_hash_name=market_hash_name,
            paint_seed=paint_seed,
            paint_index=paint_index,
        )
    return evaluate_template_listing(
        market_hash_name=market_hash_name,
        paint_seed=paint_seed,
        paint_index=paint_index,
        price_usd=price_usd,
        reference_price_cny=reference_price_cny,
        usd_cny=usd_cny,
    )


@app.get("/api/v1/fx/usdcny", tags=["market-data"], dependencies=[Depends(require_tool_key)])
async def fx_usdcny():
    try:
        return await FXClient().get_usd_cny()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"FX request failed: {exc}") from exc


@app.post("/api/v1/calc/manual", tags=["calculation"], dependencies=[Depends(require_tool_key)])
async def calc_manual(inp: ManualTradeInput):
    return calculate_trade(inp)


@app.post("/api/v1/opportunity/evaluate", tags=["calculation"], dependencies=[Depends(require_tool_key)])
async def opportunity_evaluate(inp: OpportunityInput):
    return evaluate_opportunity(inp)


@app.post("/api/v1/opportunity/bulk-evaluate", tags=["calculation"], dependencies=[Depends(require_tool_key)])
async def opportunity_bulk_evaluate(inp: BulkOpportunityInput):
    rows: list[BulkOpportunityRowResult] = []
    for row in inp.rows:
        try:
            rows.append(
                BulkOpportunityRowResult(
                    row_id=row.row_id,
                    listing_id=row.listing.listing_id if row.listing else None,
                    calculation=evaluate_opportunity(row.opportunity),
                )
            )
        except Exception as exc:
            rows.append(
                BulkOpportunityRowResult(
                    row_id=row.row_id,
                    listing_id=row.listing.listing_id if row.listing else None,
                    error=str(exc),
                )
            )
    return BulkOpportunityResponse(rows=rows)


@app.post("/api/v1/search/brave", tags=["research"], dependencies=[Depends(require_tool_key)])
async def brave_search(inp: WebSearchRequest):
    try:
        return await BraveSearchClient().search(inp.query, count=inp.count, allowed_domains=inp.allowed_domains)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Brave search failed: {exc}") from exc


@app.post("/api/v1/report/quote", tags=["reports"], dependencies=[Depends(require_tool_key)])
async def report_quote(inp: QuoteSheetRequest):
    try:
        return await generate_quote_sheet(inp)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Quote sheet failed: {exc}") from exc


@app.get("/api/v1/csqaq/test-auth", tags=["market-data"], dependencies=[Depends(require_tool_key)])
async def csqaq_test_auth():
    try:
        client = CSQAQClient(timeout=20.0)
        result = await client.prices_by_market_hash_names(["AWP | Snake Camo (Factory New)"])
        return {
            "ok": True,
            "has_token": bool(client.api_token),
            "source": result.get("source"),
            "matched": len(result.get("normalized") or {}),
            "note": "CSQAQ ApiToken and current exit IP look usable for direct lookup.",
            "sample": result.get("normalized"),
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"CSQAQ auth/direct test failed: {exc}") from exc


@app.post("/api/v1/csqaq/prices/by-name", tags=["market-data"], dependencies=[Depends(require_tool_key)])
async def csqaq_prices_by_name(inp: CSQAQPriceByNameRequest):
    try:
        client = CSQAQClient()
        if inp.prefer_cache:
            cached = client.lookup_cache(inp.market_hash_names)
            if cached.get("exists") and cached.get("normalized"):
                return cached
        return await client.prices_by_market_hash_names(inp.market_hash_names)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"CSQAQ price request failed: {exc}") from exc


@app.post("/api/v1/csqaq/cache/lookup", tags=["market-data"], dependencies=[Depends(require_tool_key)])
async def csqaq_cache_lookup(inp: CSQAQCacheLookupRequest):
    try:
        return CSQAQClient().lookup_cache(inp.market_hash_names)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"CSQAQ cache lookup failed: {exc}") from exc


@app.get("/api/v1/csqaq/search/suggest", tags=["market-data"], dependencies=[Depends(require_tool_key)])
async def csqaq_search_suggest(
    text: str = Query(..., min_length=1),
    limit: int = Query(8, ge=1, le=20),
):
    try:
        return await CSQAQClient().search_suggest(text, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"CSQAQ suggest failed: {exc}") from exc


@app.get("/api/v1/csqaq/goods/search", tags=["market-data"], dependencies=[Depends(require_tool_key)])
async def csqaq_goods_search(
    text: str = Query(..., min_length=1),
    limit: int = Query(20, ge=1, le=50),
):
    try:
        return await CSQAQClient().search_good_ids(text, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"CSQAQ goods search failed: {exc}") from exc


@app.post("/api/v1/csqaq/cache/refresh-all", tags=["market-data"], dependencies=[Depends(require_tool_key)])
async def csqaq_cache_refresh_all():
    try:
        return await CSQAQClient(timeout=180.0).refresh_all_goods_cache()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"CSQAQ cache refresh failed: {exc}") from exc


@app.get("/api/v1/csqaq/status", tags=["market-data"], dependencies=[Depends(require_tool_key)])
async def csqaq_status():
    client = CSQAQClient()
    cache = client.load_cache()
    return {
        "has_token": bool(client.api_token),
        "cache_exists": bool(cache.get("exists")),
        "cache_path": str(client.cache_path),
        "fetched_at": cache.get("fetched_at"),
        "count": cache.get("count"),
        "normalized_count": len(cache.get("normalized") or {}),
    }


@app.post("/api/v1/ai/analyze", tags=["ai"], dependencies=[Depends(require_tool_key)])
async def ai_analyze(inp: AIAnalyzeInput):
    try:
        return await analyze_with_gpt(inp)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"GPT analysis failed: {exc}") from exc


@app.post("/api/v1/agent/chat", tags=["agent"], dependencies=[Depends(require_tool_key)])
async def agent_chat(inp: AgentChatInput):
    try:
        return await run_agent_chat(inp)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Agent request failed: {exc}") from exc


@app.post("/api/v1/agent/feedback", tags=["agent"], dependencies=[Depends(require_tool_key)])
async def agent_feedback(inp: AgentFeedbackInput):
    try:
        return save_agent_feedback(inp)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Agent feedback failed: {exc}") from exc


@app.get("/api/v1/csfloat/resolve-candidates", tags=["market-data"], dependencies=[Depends(require_tool_key)])
async def csfloat_resolve_candidates(
    q: str = Query(..., min_length=1),
    allow_fallback: bool = Query(True),
):
    try:
        return await resolve_search_with_ai(q, allow_fallback=allow_fallback)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI search resolver failed: {exc}") from exc


@app.get("/api/v1/csfloat/resolve-search-ai", tags=["market-data"], dependencies=[Depends(require_tool_key)])
async def csfloat_resolve_search_ai(
    q: str = Query(..., min_length=1),
    allow_fallback: bool = Query(True),
):
    try:
        return await resolve_search_with_ai(q, allow_fallback=allow_fallback)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI search resolver failed: {exc}") from exc


@app.get("/api/v1/csfloat/resolve-search", tags=["market-data"], dependencies=[Depends(require_tool_key)])
async def csfloat_resolve_search(q: str = Query(..., min_length=1)):
    result = resolve_csfloat_search(q)
    if result.get("candidates"):
        return result
    library_warnings: list[str] = []
    library_source = "csqaq_good_id"
    try:
        goods = await CSQAQClient().search_good_ids(q, limit=8)
        candidates = candidates_from_csqaq_suggestions(q, goods.get("suggestions") or [])
        library_source = goods.get("source") or "csqaq_good_id"
    except Exception as exc:
        library_warnings.append(f"CSQAQ goods search unavailable: {exc}")
        candidates = []
    if not candidates:
        try:
            suggestions = await CSQAQClient().search_suggest(q, limit=8)
            candidates = candidates_from_csqaq_suggestions(q, suggestions.get("suggestions") or [])
            library_source = suggestions.get("source") or "csqaq_suggest"
        except Exception as exc:
            library_warnings.append(f"CSQAQ suggest unavailable: {exc}")
    if library_warnings and not candidates:
        result["warnings"] = [*(result.get("warnings") or []), *library_warnings]
        return result
    if not candidates:
        return result
    first = candidates[0]
    result.update(
        {
            "resolver": library_source,
            "market_hash_name": first.get("market_hash_name"),
            "paint_index": first.get("paint_index"),
            "paint_seed": first.get("paint_seed"),
            "phase_filter": first.get("phase_contains") or "",
            "listing_type": first.get("listing_type") or "any",
            "sort_by": first.get("sort_by") or "lowest_price",
            "limit": first.get("limit") or 50,
            "explain": f"{q} -> {first.get('market_hash_name')}",
            "needs_clarification": len(candidates) > 1,
            "candidates": candidates,
            "queries": [
                {
                    "label": c.get("label") or c.get("market_hash_name"),
                    "market_hash_name": c.get("market_hash_name"),
                    "paint_index": c.get("paint_index"),
                    "paint_seed": c.get("paint_seed"),
                    "phase_filter": c.get("phase_contains") or "",
                    "listing_type": c.get("listing_type") or "any",
                    "sort_by": c.get("sort_by") or "lowest_price",
                    "limit": c.get("limit") or 50,
                    "notes": c.get("reason") or "",
                }
                for c in candidates
            ],
            "warnings": [],
        }
    )
    return result


@app.get("/api/v1/csfloat/listings", tags=["market-data"], dependencies=[Depends(require_tool_key)])
async def csfloat_listings(
    market_hash_name: Optional[str] = Query(None),
    listing_type: Optional[str] = Query(None),
    sort_by: str = Query("lowest_price"),
    limit: int = Query(25, ge=1, le=50),
    min_price_usd: Optional[float] = Query(None, ge=0),
    max_price_usd: Optional[float] = Query(None, ge=0),
    min_float: Optional[float] = Query(None, ge=0),
    max_float: Optional[float] = Query(None, ge=0),
    paint_index: Optional[int] = Query(None),
    paint_seed: Optional[int] = Query(None),
):
    try:
        listings = await CSFloatClient().get_listings(
            market_hash_name=market_hash_name,
            listing_type=listing_type,
            sort_by=sort_by,
            limit=limit,
            min_price_usd=min_price_usd,
            max_price_usd=max_price_usd,
            min_float=min_float,
            max_float=max_float,
            paint_index=paint_index,
            paint_seed=paint_seed,
        )
        rows = []
        for listing in listings:
            row = listing.model_dump()
            row["pattern"] = classify_pattern(
                market_hash_name=row.get("market_hash_name") or market_hash_name or "",
                paint_seed=row.get("paint_seed"),
                paint_index=row.get("paint_index"),
            )
            rows.append(row)
        return rows
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"CSFloat request failed: {exc}") from exc
