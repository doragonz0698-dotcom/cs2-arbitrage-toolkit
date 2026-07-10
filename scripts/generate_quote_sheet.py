from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
if os.getenv("CS2_SKIP_DOTENV") != "1":
    load_dotenv(ROOT / ".env")
sys.path.insert(0, str(ROOT))

from app.quote_sheet import QuoteSheetRequest, generate_quote_sheet, render_quote_sheet_markdown, write_quote_sheet_outputs


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a read-only CS2 arbitrage quote sheet.")
    parser.add_argument("--watchlist", default="default", help="Watchlist name or JSON path inside the project.")
    parser.add_argument("--query", default=None, help="Optional ad-hoc query. Separate multiple queries with commas or new lines.")
    parser.add_argument("--top", type=int, default=30, help="Number of rows to keep.")
    parser.add_argument("--scan-depth", type=int, default=15, help="CSFloat rows to scan per candidate.")
    parser.add_argument("--min-profit", type=float, default=1000, help="Minimum net profit in CNY for A/B rows.")
    parser.add_argument("--min-roi", type=float, default=0.03, help="Minimum ROI for A/B rows, e.g. 0.03.")
    parser.add_argument("--min-price-usd", type=float, default=None)
    parser.add_argument("--max-price-usd", type=float, default=None)
    parser.add_argument("--bid-hours", type=float, default=4.0, help="Auction window for bid ROI.")
    parser.add_argument("--bids", action="store_true", help="Also scan auction bid windows. This can be much slower for full-market watchlists.")
    parser.add_argument("--max-items", type=int, default=None, help="Optional scan budget for the first N watchlist items.")
    parser.add_argument("--concurrency", type=int, default=1, help="Concurrent CSFloat item scans. Keep this at 1 for full-market scans.")
    parser.add_argument("--include-pass", action="store_true", help="Include PASS rows in output.")
    parser.add_argument("--no-csqaq", action="store_true", help="Skip CSQAQ reference pricing.")
    parser.add_argument("--funding-mode", choices=["balance", "credit_card", "ach", "custom"], default="balance")
    parser.add_argument("--format", choices=["md", "json", "both", "print"], default="both")
    parser.add_argument("--out-dir", default=str(ROOT / "outputs" / "quote_sheets"))
    parser.add_argument("--name", default=None, help="Output filename suffix.")
    return parser.parse_args()


async def run() -> int:
    args = parse_args()
    if not os.getenv("CSFLOAT_API_KEY"):
        print(
            "CSFLOAT_API_KEY is not available to this process. "
            "For live quote scans, run without CS2_SKIP_DOTENV=1 and allow the app/script to load the local .env "
            "without printing or exposing its contents.",
            file=sys.stderr,
        )
        return 2
    request = QuoteSheetRequest(
        query=args.query,
        watchlist=args.watchlist,
        top_n=args.top,
        scan_depth=args.scan_depth,
        min_net_profit_cny=args.min_profit,
        min_roi=args.min_roi,
        include_pass=args.include_pass,
        include_bid_scan=args.bids,
        bid_hours=args.bid_hours,
        min_price_usd=args.min_price_usd,
        max_price_usd=args.max_price_usd,
        use_csqaq=not args.no_csqaq,
        funding_mode=args.funding_mode,
        output_name=args.name,
        max_scan_items=args.max_items,
        concurrency=args.concurrency,
    )
    result = await generate_quote_sheet(request)
    if args.format == "print":
        print(render_quote_sheet_markdown(result))
        return 0
    formats = ("md", "json") if args.format == "both" else (args.format,)
    written = write_quote_sheet_outputs(result, out_dir=Path(args.out_dir), output_name=args.name, formats=formats)
    for kind, path in written.items():
        print(f"{kind}: {path}")
    print(
        "summary: "
        f"{result.summary.get('returned_opportunities')} rows, "
        f"{result.summary.get('scanned_listings')} scanned, "
        f"{result.summary.get('missing_data')} missing-data rows"
    )
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    raise SystemExit(asyncio.run(run()))
