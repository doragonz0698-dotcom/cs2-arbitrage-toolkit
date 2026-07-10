from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class FundingMode(str, Enum):
    balance = "balance"
    credit_card = "credit_card"
    ach = "ach"
    custom = "custom"


class SearchMode(str, Enum):
    none = "none"
    brave = "brave"
    openai_web = "openai_web"
    hybrid = "hybrid"


class AgentMode(str, Enum):
    api = "api"
    codex_bridge = "codex_bridge"


class ExitQuote(BaseModel):
    venue: str = Field(..., examples=["BUFF sell", "YouPin buy"])
    sell_price_cny: float = Field(..., gt=0)
    fee_rate: float = Field(0.01, ge=0, lt=1)
    is_buy_order: bool = False
    expected_holding_days: float = Field(7, ge=0)
    liquidity_note: Optional[str] = None


class ManualTradeInput(BaseModel):
    item_name: str
    csfloat_price_usd: float = Field(..., gt=0)
    usd_cny: float = Field(6.80, gt=0)
    funding_mode: FundingMode = FundingMode.balance
    deposit_fee_rate: Optional[float] = Field(None, ge=0, lt=1)
    deposit_fixed_usd: Optional[float] = Field(None, ge=0)
    target_sell_cny: float = Field(..., gt=0)
    sale_fee_rate: float = Field(0.01, ge=0, lt=1)
    expected_holding_days: float = Field(7, ge=0)
    extra_cost_cny: float = Field(0, ge=0)
    notes: Optional[str] = None


class OpportunityInput(BaseModel):
    item_name: str
    csfloat_price_usd: float = Field(..., gt=0)
    usd_cny: float = Field(6.80, gt=0)
    funding_mode: FundingMode = FundingMode.balance
    deposit_fee_rate: Optional[float] = Field(None, ge=0, lt=1)
    deposit_fixed_usd: Optional[float] = Field(None, ge=0)
    exits: list[ExitQuote] = Field(..., min_length=1)
    extra_cost_cny: float = Field(0, ge=0)
    target_min_profit_cny: float = Field(2000, ge=0)
    target_min_roi: float = Field(0.03, ge=0)
    max_holding_days: float = Field(14, ge=0)
    notes: Optional[str] = None


class TradeResult(BaseModel):
    item_name: str
    funding_mode: FundingMode
    csfloat_price_usd: float
    actual_paid_usd: float
    usd_cny: float
    total_cost_cny: float
    sell_price_cny: float
    sale_fee_rate: float
    net_receive_cny: float
    net_profit_cny: float
    roi_on_cost: float
    expected_holding_days: float
    breakeven_sell_price_cny: float
    profit_per_day_cny: Optional[float] = None
    verdict: str
    flags: list[str] = Field(default_factory=list)
    raw: dict[str, Any] = Field(default_factory=dict)


class OpportunityResult(BaseModel):
    item_name: str
    best: TradeResult
    all_results: list[TradeResult]
    summary: str


class CSFloatListing(BaseModel):
    listing_id: str
    type: Optional[str] = None
    price_usd: float
    auction_ends_at: Optional[str] = None
    auction_ends_in_seconds: Optional[float] = None
    auction_highest_bid_usd: Optional[float] = None
    auction_min_next_bid_usd: Optional[float] = None
    market_hash_name: Optional[str] = None
    float_value: Optional[float] = None
    paint_seed: Optional[int] = None
    paint_index: Optional[int] = None
    phase: Optional[str] = None
    fade_percentage: Optional[float] = None
    fade_rank: Optional[int] = None
    fade_type: Optional[str] = None
    tradable: Optional[int] = None
    watchers: Optional[int] = None
    seller_total_trades: Optional[int] = None
    image_url: Optional[str] = None
    url: Optional[str] = None
    raw: dict[str, Any] = Field(default_factory=dict)


class WebSearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    count: int = Field(8, ge=1, le=20)
    allowed_domains: list[str] = Field(default_factory=list)
    source: Literal["brave"] = "brave"


class WebSearchResult(BaseModel):
    title: str
    url: str
    snippet: Optional[str] = None
    source: str = "brave"
    rank: int = 0


class CSQAQPriceByNameRequest(BaseModel):
    market_hash_names: list[str] = Field(..., min_length=1, max_length=200)
    prefer_cache: bool = False


class CSQAQCacheLookupRequest(BaseModel):
    market_hash_names: list[str] = Field(..., min_length=1, max_length=200)


class ResolverCandidate(BaseModel):
    label: str
    market_hash_name: str
    item_family: Optional[str] = None
    wear: Optional[str] = None
    paint_index: Optional[int] = None
    paint_seed: Optional[int] = None
    phase_contains: Optional[str] = None
    listing_type: Literal["any", "buy_now", "auction"] = "any"
    sort_by: str = "lowest_price"
    limit: int = Field(50, ge=1, le=50)
    confidence: float = Field(0.0, ge=0, le=1)
    reason: Optional[str] = None


class BulkOpportunityRow(BaseModel):
    row_id: str
    opportunity: OpportunityInput
    listing: Optional[CSFloatListing] = None


class BulkOpportunityInput(BaseModel):
    rows: list[BulkOpportunityRow] = Field(..., min_length=1, max_length=100)


class BulkOpportunityRowResult(BaseModel):
    row_id: str
    listing_id: Optional[str] = None
    calculation: Optional[OpportunityResult] = None
    error: Optional[str] = None


class BulkOpportunityResponse(BaseModel):
    rows: list[BulkOpportunityRowResult]


class AIAnalyzeInput(BaseModel):
    opportunity: OpportunityInput
    listing: Optional[CSFloatListing] = None
    user_question: str = Field(
        "这条值不值得接？按少主的打法，给最高可接价、挂价、急出价、撤退条件。",
        description="Natural-language analysis request for GPT.",
    )
    extra_context: Optional[str] = None
    search_mode: SearchMode = Field(SearchMode.brave)
    force_search: bool = False
    search_query: Optional[str] = None
    allowed_domains: list[str] = Field(default_factory=list)
    brave_count: int = Field(6, ge=1, le=10)
    openai_search_context_size: Literal["low", "medium", "high"] = "low"
    model: Optional[str] = None
    max_output_tokens: Optional[int] = Field(None, ge=256, le=8000)


class AIAnalyzeResponse(BaseModel):
    item_name: str
    calculation: OpportunityResult
    search_query_used: Optional[str] = None
    search_results: list[WebSearchResult] = Field(default_factory=list)
    analysis: str
    model: str
    warnings: list[str] = Field(default_factory=list)


class AgentChatInput(BaseModel):
    message: str = Field("", max_length=4000)
    mode: AgentMode = AgentMode.api
    image_data_url: Optional[str] = Field(None, max_length=12_000_000)
    history: list[dict[str, Any]] = Field(default_factory=list)
    context_rows: list[dict[str, Any]] = Field(default_factory=list)
    context_only: bool = False
    context_settings: dict[str, Any] = Field(default_factory=dict)
    max_candidates: int = Field(12, ge=1, le=50)
    scan_depth: int = Field(15, ge=1, le=50)
    use_csqaq: bool = True
    model: Optional[str] = None


class AgentAction(BaseModel):
    type: str
    label: str
    detail: Optional[str] = None
    payload: dict[str, Any] = Field(default_factory=dict)


class AgentChatResponse(BaseModel):
    mode: AgentMode
    answer: str
    model: Optional[str] = None
    bridge_status: Optional[str] = None
    extracted: dict[str, Any] = Field(default_factory=dict)
    actions: list[AgentAction] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class AgentFeedbackInput(BaseModel):
    rating: Literal["good", "bad", "wrong_route", "wrong_math", "bad_search"] = "bad"
    user_message: str = Field("", max_length=4000)
    assistant_answer: str = Field("", max_length=12000)
    expected: Optional[str] = Field(None, max_length=4000)
    history: list[dict[str, Any]] = Field(default_factory=list)
    context_rows: list[dict[str, Any]] = Field(default_factory=list)
    context_settings: dict[str, Any] = Field(default_factory=dict)
