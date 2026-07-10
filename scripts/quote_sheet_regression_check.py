from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("CS2_SKIP_DOTENV", "1")

from app.models import CSFloatListing
from app.adapters.csfloat import CSFloatClient
from app.quote_sheet import (
    QuoteSheetRequest,
    QuoteWatchItem,
    generate_quote_sheet,
    load_watchlist,
    render_quote_sheet_markdown,
    write_quote_sheet_outputs,
)


class FakeFX:
    async def get_usd_cny(self) -> dict:
        return {"rate": 7.0, "provider": "fake"}


class FakeCSQAQ:
    def __init__(self, with_prices: bool = True):
        self.with_prices = with_prices

    async def search_good_ids(self, search: str, *, limit: int = 8) -> dict:
        return {"source": "fake", "suggestions": []}

    async def search_suggest(self, search: str, *, limit: int = 8) -> dict:
        return {"source": "fake", "suggestions": []}

    async def prices_by_market_hash_names(self, market_hash_names: list[str]) -> dict:
        if not self.with_prices:
            return {"normalized": {}, "missing": market_hash_names}
        return {
            "normalized": {
                "Test Knife | Profit (Factory New)": {
                    "market_hash_name": "Test Knife | Profit (Factory New)",
                    "buff_sell_price": 1000,
                    "buff_buy_price": 850,
                    "yyyp_sell_price": 980,
                    "yyyp_buy_price": 820,
                }
            },
            "missing": [name for name in market_hash_names if name != "Test Knife | Profit (Factory New)"],
        }


class FakeCSFloat:
    async def get_listings(self, **kwargs) -> list[CSFloatListing]:
        name = kwargs.get("market_hash_name") or "Test Knife | Profit (Factory New)"
        listing_type = kwargs.get("listing_type")
        if listing_type == "auction":
            return [
                CSFloatListing(
                    listing_id="auction-1",
                    type="auction",
                    price_usd=90,
                    auction_highest_bid_usd=90,
                    auction_min_next_bid_usd=92,
                    auction_ends_in_seconds=1800,
                    market_hash_name=name,
                    paint_seed=321,
                    paint_index=999,
                    phase="",
                    url="https://csfloat.com/item/auction-1",
                )
            ]
        return [
            CSFloatListing(
                listing_id="fixed-1",
                type="buy_now",
                price_usd=100,
                market_hash_name=name,
                paint_seed=123,
                paint_index=999,
                phase="",
                url="https://csfloat.com/item/fixed-1",
            )
        ]


async def assert_quote_sheet_calculates_fixed_and_bid() -> None:
    request = QuoteSheetRequest(
        watchlist=None,
        items=[
            QuoteWatchItem(
                label="test",
                market_hash_name="Test Knife | Profit (Factory New)",
                max_candidates=1,
            )
        ],
        top_n=10,
        include_bid_scan=True,
        bid_hours=4,
        min_net_profit_cny=100,
        min_roi=0.03,
    )
    result = await generate_quote_sheet(
        request,
        csfloat_client=FakeCSFloat(),
        csqaq_client=FakeCSQAQ(with_prices=True),
        fx_client=FakeFX(),
    )
    assert result.summary["scanned_listings"] == 2, result.model_dump()
    fixed = next(row for row in result.opportunities if row["listing_id"] == "fixed-1")
    auction = next(row for row in result.opportunities if row["listing_id"] == "auction-1")
    assert fixed["price_source"] == "list_price"
    assert fixed["price_usd"] == 100
    assert fixed["calculation"]["best"]["net_profit_cny"] > 0
    assert auction["price_source"] == "auction_bid"
    assert auction["price_usd"] == 92
    assert auction["bid"]["current_bid_usd"] == 92
    assert auction["bid"]["max_bid_usd"] > auction["bid"]["current_bid_usd"]


async def assert_missing_reference_fails_closed() -> None:
    request = QuoteSheetRequest(
        watchlist=None,
        items=[
            QuoteWatchItem(
                label="missing",
                market_hash_name="Test Knife | Missing (Factory New)",
                max_candidates=1,
            )
        ],
        top_n=10,
        include_bid_scan=False,
    )
    result = await generate_quote_sheet(
        request,
        csfloat_client=FakeCSFloat(),
        csqaq_client=FakeCSQAQ(with_prices=False),
        fx_client=FakeFX(),
    )
    assert not result.opportunities, result.model_dump()
    assert result.missing_data
    row = result.missing_data[0]
    assert row["reason"] == "no exit/reference price"
    assert result.summary["reference_hits"] == 0
    assert result.summary["reference_missing"] == 1


async def assert_output_is_clean() -> None:
    request = QuoteSheetRequest(
        watchlist=None,
        items=[QuoteWatchItem(label="test", market_hash_name="Test Knife | Profit (Factory New)")],
        top_n=2,
    )
    result = await generate_quote_sheet(
        request,
        csfloat_client=FakeCSFloat(),
        csqaq_client=FakeCSQAQ(with_prices=True),
        fx_client=FakeFX(),
    )
    markdown = render_quote_sheet_markdown(result)
    assert ".env" not in markdown
    assert "OPENAI_API_KEY" not in markdown
    with tempfile.TemporaryDirectory() as temp:
        written = write_quote_sheet_outputs(result, out_dir=Path(temp), formats=("md", "json"))
        assert Path(written["md"]).exists()
        assert Path(written["json"]).exists()


def assert_default_watchlist_is_full_universe() -> None:
    watchlist = load_watchlist("default")
    assert watchlist["name"] == "full_knives_gloves"
    assert len(watchlist["items"]) > 2000
    assert watchlist["settings"]["include_bid_scan"] is False


def assert_cloudflare_1015_is_rate_limited() -> None:
    import httpx

    response = httpx.Response(
        403,
        headers={"server": "cloudflare", "content-type": "text/html"},
        text="<html><title>Error 1015</title><body>You are being rate limited. Error code: 1015</body></html>",
    )
    assert CSFloatClient(api_key="test")._is_cloudflare_rate_limited(response)


async def main() -> None:
    assert_default_watchlist_is_full_universe()
    assert_cloudflare_1015_is_rate_limited()
    await assert_quote_sheet_calculates_fixed_and_bid()
    await assert_missing_reference_fails_closed()
    await assert_output_is_clean()
    print("quote sheet regression ok")


if __name__ == "__main__":
    asyncio.run(main())
