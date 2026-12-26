"""Credential-free public floor observations, separate from CSFloat opportunities."""
import argparse
import asyncio
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.adapters.fx import FXClient

URL = "https://api.skinport.com/v1/items"
DEFAULT_NAMES = (
    "AK-47 | Redline (Field-Tested)",
    "★ Butterfly Knife | Fade (Factory New)",
    "★ Sport Gloves | Nocts (Minimal Wear)",
)


def select_rows(items, names, rate):
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError("Invalid FX rate")
    rows = []
    for item in items:
        name = item["market_hash_name"]
        price = item.get("min_price")
        if name not in names or item["currency"] != "USD" or not item.get("quantity"):
            continue
        if not isinstance(price, (float, int)) or not math.isfinite(price) or price <= 0:
            continue
        rows.append(dict(name=name, version=item.get("version"), usd=price,
                         cny=round(price * rate, 2), quantity=item["quantity"],
                         updated=datetime.fromtimestamp(item["updated_at"], timezone.utc).isoformat()))
    return rows


def prune_old_snapshots(output: Path, keep_last: int) -> int:
    if keep_last <= 0 or not output.is_dir():
        return 0
    json_files = sorted(output.glob("*.json"))
    removed = 0
    if len(json_files) > keep_last:
        for old_json in json_files[:-keep_last]:
            old_json.unlink(missing_ok=True)
            old_json.with_suffix(".md").unlink(missing_ok=True)
            removed += 1
    return removed


async def run(names, output, keep_last=120):
    async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
        response = await client.get(URL, params={"app_id": 730, "currency": "USD"},
                                    headers={"Accept-Encoding": "br"})
        response.raise_for_status()
        items = response.json()
    fx = await FXClient().get_usd_cny()
    rows = select_rows(items, names, fx["rate"])
    missing = sorted(set(names) - {row["name"] for row in rows})
    if not rows:
        raise ValueError("No matching public floors")
    now = datetime.now(timezone.utc)
    sheet = dict(source=URL, generated=now.isoformat(), fx=fx, rows=rows,
                 missing=missing, read_only=True, kind="aggregate floor, no fees or ROI")
    lines = ["# Skinport public floors", "", now.isoformat(),
             f"USD/CNY {fx['rate']} ({fx['provider']}, {fx.get('as_of', 'unknown')})",
             "Aggregate asking prices only. No fees, item-level verification or ROI.", "",
             "| Item | Variant | USD | CNY | Quantity | Source updated (UTC) |",
             "| --- | --- | ---: | ---: | ---: | --- |"]
    for row in rows:
        name = row["name"].replace("|", "\\|")
        lines.append(f"| {name} | {row['version'] or ''} | {row['usd']} | {row['cny']} | "
                     f"{row['quantity']} | {row['updated']} |")
    lines.extend(["", *("Missing floor for " + name for name in missing)])
    output.mkdir(parents=True, exist_ok=True)
    base = output / now.strftime("%Y%m%dT%H%M%S%fZ")
    base.with_suffix(".json").write_text(json.dumps(sheet, ensure_ascii=False, indent=2), encoding="utf-8")
    base.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    pruned = prune_old_snapshots(output, keep_last)
    print(f"Skinport HTTP 200, items={len(items)}, floors={len(rows)}, missing={len(missing)}, "
          f"FX={fx['provider']}, pruned={pruned}, output={base}")
    return 1 if missing else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--item", action="append", help="Exact market hash name. Repeat for more items.")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "outputs" / "public_quotes")
    parser.add_argument("--keep-last", type=int, default=120, help="Retain newest N snapshot pairs (0 = unlimited).")
    args = parser.parse_args()
    try:
        sys.exit(asyncio.run(run(args.item or DEFAULT_NAMES, args.out_dir, keep_last=args.keep_last)))
    except httpx.HTTPStatusError as exc:
        sys.exit(f"Public market HTTP {exc.response.status_code}, stopped without retry.")
    except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f"Public quote failed ({type(exc).__name__}).")
