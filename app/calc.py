from __future__ import annotations

import os
from math import isfinite

from .models import FundingMode, ManualTradeInput, OpportunityInput, OpportunityResult, TradeResult


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw in (None, ""):
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def default_deposit_fees(mode: FundingMode) -> tuple[float, float]:
    if mode == FundingMode.credit_card:
        return _env_float("DEFAULT_CARD_FEE_RATE", 0.028), _env_float("DEFAULT_CARD_FIXED_USD", 0.30)
    if mode == FundingMode.ach:
        return _env_float("DEFAULT_ACH_FEE_RATE", 0.015), 0.0
    return 0.0, 0.0


def gross_up_deposit(net_balance_usd: float, fee_rate: float, fixed_fee_usd: float) -> float:
    if fee_rate < 0 or fee_rate >= 1:
        raise ValueError("fee_rate must be in [0, 1)")
    return round((net_balance_usd + fixed_fee_usd) / (1 - fee_rate), 6)


def paid_usd_for_input(
    csfloat_price_usd: float,
    mode: FundingMode,
    fee_rate: float | None,
    fixed_usd: float | None,
) -> float:
    default_rate, default_fixed = default_deposit_fees(mode)
    rate = default_rate if fee_rate is None else fee_rate
    fixed = default_fixed if fixed_usd is None else fixed_usd
    if mode == FundingMode.balance:
        rate, fixed = 0.0, 0.0
    return gross_up_deposit(csfloat_price_usd, rate, fixed)


def verdict_for(
    profit: float,
    roi: float,
    holding_days: float,
    min_profit: float = 2000,
    min_roi: float = 0.03,
    max_days: float = 14,
) -> tuple[str, list[str]]:
    flags: list[str] = []
    if profit < 0:
        return "PASS / 不接，倒亏", ["negative_profit"]
    if profit < 1000:
        flags.append("profit_under_1000")
    if roi < 0.02:
        flags.append("roi_under_2pct")
    if holding_days > max_days:
        flags.append("holding_period_long")
    if profit >= 4000 and roi >= min_roi and holding_days <= max_days:
        return "A / 重点看，利润配得上资金占用", flags
    if profit >= min_profit and roi >= min_roi and holding_days <= max_days:
        return "B / 可以接，继续确认流动性", flags
    if profit >= 1000 and roi >= 0.02 and holding_days <= 7:
        return "C / 小肉，只适合快进快出", flags
    if profit >= min_profit and roi >= 0.02:
        return "C / 有肉但偏慢，谨慎压价", flags
    return "PASS / 不接，太薄", flags


def calculate_trade(
    inp: ManualTradeInput,
    *,
    min_profit: float = 2000,
    min_roi: float = 0.03,
    max_days: float = 14,
) -> TradeResult:
    paid_usd = paid_usd_for_input(inp.csfloat_price_usd, inp.funding_mode, inp.deposit_fee_rate, inp.deposit_fixed_usd)
    total_cost_cny = paid_usd * inp.usd_cny + inp.extra_cost_cny
    net_receive_cny = inp.target_sell_cny * (1 - inp.sale_fee_rate)
    profit = net_receive_cny - total_cost_cny
    roi = profit / total_cost_cny if total_cost_cny else 0.0
    breakeven = total_cost_cny / (1 - inp.sale_fee_rate)
    ppd = profit / inp.expected_holding_days if inp.expected_holding_days > 0 else None
    verdict, flags = verdict_for(profit, roi, inp.expected_holding_days, min_profit, min_roi, max_days)
    return TradeResult(
        item_name=inp.item_name,
        funding_mode=inp.funding_mode,
        csfloat_price_usd=round(inp.csfloat_price_usd, 2),
        actual_paid_usd=round(paid_usd, 2),
        usd_cny=inp.usd_cny,
        total_cost_cny=round(total_cost_cny, 2),
        sell_price_cny=round(inp.target_sell_cny, 2),
        sale_fee_rate=inp.sale_fee_rate,
        net_receive_cny=round(net_receive_cny, 2),
        net_profit_cny=round(profit, 2),
        roi_on_cost=round(roi, 5),
        expected_holding_days=inp.expected_holding_days,
        breakeven_sell_price_cny=round(breakeven, 2),
        profit_per_day_cny=round(ppd, 2) if ppd is not None and isfinite(ppd) else None,
        verdict=verdict,
        flags=flags,
    )


def evaluate_opportunity(inp: OpportunityInput) -> OpportunityResult:
    results: list[TradeResult] = []
    for exit_quote in inp.exits:
        trade_inp = ManualTradeInput(
            item_name=f"{inp.item_name} -> {exit_quote.venue}",
            csfloat_price_usd=inp.csfloat_price_usd,
            usd_cny=inp.usd_cny,
            funding_mode=inp.funding_mode,
            deposit_fee_rate=inp.deposit_fee_rate,
            deposit_fixed_usd=inp.deposit_fixed_usd,
            target_sell_cny=exit_quote.sell_price_cny,
            sale_fee_rate=exit_quote.fee_rate,
            expected_holding_days=exit_quote.expected_holding_days,
            extra_cost_cny=inp.extra_cost_cny,
            notes=inp.notes,
        )
        result = calculate_trade(
            trade_inp,
            min_profit=inp.target_min_profit_cny,
            min_roi=inp.target_min_roi,
            max_days=inp.max_holding_days,
        )
        result.raw = {"exit_quote": exit_quote.model_dump()}
        results.append(result)
    results.sort(key=lambda r: (r.net_profit_cny, r.roi_on_cost), reverse=True)
    best = results[0]
    venue = best.item_name.split(" -> ")[-1]
    summary = (
        f"最佳出口：{venue}，净利润 ¥{best.net_profit_cny:,.0f}，"
        f"ROI {best.roi_on_cost * 100:.2f}%，判断：{best.verdict}。"
    )
    return OpportunityResult(item_name=inp.item_name, best=best, all_results=results, summary=summary)
