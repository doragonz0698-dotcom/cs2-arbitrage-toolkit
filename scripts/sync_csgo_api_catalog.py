#!/usr/bin/env python3
"""Read-only, credential-free sync for the ByMykel/CSGO-API (MIT) bilingual CS2 skin catalog.

Fetches static English and Simplified Chinese skin definitions extracted from CS2 game files
and builds a compact, deterministic local lookup catalog at data/csgo_api_catalog.json.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "csgo_api_catalog.json"

SOURCE_REPO = "ByMykel/CSGO-API"
SOURCE_LICENSE = "MIT"
BASE_RAW_URL = "https://raw.githubusercontent.com/ByMykel/CSGO-API/main/public/api"
EN_URL = f"{BASE_RAW_URL}/en/skins.json"
ZH_URL = f"{BASE_RAW_URL}/zh-CN/skins.json"

CANONICAL_WEARS = (
    "Factory New",
    "Minimal Wear",
    "Field-Tested",
    "Well-Worn",
    "Battle-Scarred",
)


def fetch_json_with_retry(url: str, *, retries: int = 4, timeout: float = 30.0) -> list[dict[str, Any]]:
    last_exc: Exception | None = None
    headers = {"User-Agent": "cs2-arbitrage-toolkit-catalog-sync/1.0"}
    for attempt in range(retries):
        try:
            with httpx.Client(timeout=timeout, trust_env=False, headers=headers) as client:
                resp = client.get(url)
                if resp.status_code == 200:
                    payload = resp.json()
                    if not isinstance(payload, list):
                        raise ValueError(f"Expected JSON list from {url}, got {type(payload).__name__}")
                    return payload
                if resp.status_code in (429, 500, 502, 503, 504):
                    last_exc = RuntimeError(f"HTTP {resp.status_code} from {url}")
                else:
                    resp.raise_for_status()
        except (httpx.HTTPError, ValueError) as exc:
            last_exc = exc
        if attempt + 1 < retries:
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url} after {retries} attempts: {last_exc}")


def _to_int_or_none(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _to_float_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return round(float(value), 4)
    except (TypeError, ValueError):
        return None


def normalize_catalog(
    en_rows: list[dict[str, Any]],
    zh_rows: list[dict[str, Any]],
    *,
    fetched_utc: str | None = None,
) -> dict[str, Any]:
    zh_by_id = {str(row.get("id")): row for row in zh_rows if row.get("id")}
    items: list[dict[str, Any]] = []
    phase_by_paint_index: dict[str, str] = {}

    for row in en_rows:
        item_id = str(row.get("id") or "").strip()
        name_en = str(row.get("name") or "").strip()
        if not item_id or not name_en:
            continue
        zrow = zh_by_id.get(item_id, {})
        name_zh = str(zrow.get("name") or "").strip()

        weapon_en = str((row.get("weapon") or {}).get("name") or "").strip()
        weapon_zh = str((zrow.get("weapon") or {}).get("name") or "").strip()
        pattern_en = str((row.get("pattern") or {}).get("name") or "").strip()
        pattern_zh = str((zrow.get("pattern") or {}).get("name") or "").strip()
        category = str((row.get("category") or {}).get("name") or "").strip()
        rarity = str((row.get("rarity") or {}).get("name") or "").strip()
        paint_index = _to_int_or_none(row.get("paint_index"))
        phase = str(row.get("phase") or "").strip() or None
        min_float = _to_float_or_none(row.get("min_float"))
        max_float = _to_float_or_none(row.get("max_float"))

        wear_names_raw = [str(w.get("name") or "").strip() for w in (row.get("wears") or []) if isinstance(w, dict)]
        wears = [w for w in CANONICAL_WEARS if w in wear_names_raw]
        for extra in wear_names_raw:
            if extra and extra not in wears:
                wears.append(extra)

        if paint_index is not None and phase:
            phase_by_paint_index[str(paint_index)] = phase

        items.append(
            {
                "id": item_id,
                "name_en": name_en,
                "name_zh": name_zh,
                "weapon_en": weapon_en,
                "weapon_zh": weapon_zh,
                "pattern_en": pattern_en,
                "pattern_zh": pattern_zh,
                "category": category,
                "rarity": rarity,
                "paint_index": paint_index,
                "phase": phase,
                "min_float": min_float,
                "max_float": max_float,
                "wears": wears,
                "stattrak": bool(row.get("stattrak")),
                "souvenir": bool(row.get("souvenir")),
            }
        )

    items.sort(key=lambda x: (x["category"], x["name_en"], x["paint_index"] if x["paint_index"] is not None else -1, x["id"]))
    sorted_phases = {k: phase_by_paint_index[k] for k in sorted(phase_by_paint_index, key=lambda s: int(s))}

    return {
        "schema_version": "1.0.0",
        "source_repo": SOURCE_REPO,
        "source_license": SOURCE_LICENSE,
        "source_urls": {"en": EN_URL, "zh-CN": ZH_URL},
        "read_only": True,
        "fetched_utc": fetched_utc or datetime.now(timezone.utc).isoformat(),
        "skin_count": len(items),
        "bilingual_count": sum(1 for item in items if item["name_en"] and item["name_zh"]),
        "phase_by_paint_index": sorted_phases,
        "items": items,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Output catalog JSON path.")
    args = parser.parse_args()

    en_rows = fetch_json_with_retry(EN_URL)
    zh_rows = fetch_json_with_retry(ZH_URL)
    catalog = normalize_catalog(en_rows, zh_rows)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(".tmp")
    tmp.write_text(json.dumps(catalog, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    tmp.replace(args.out)

    print(
        f"Synced {SOURCE_REPO} ({SOURCE_LICENSE}): "
        f"skins={catalog['skin_count']}, bilingual={catalog['bilingual_count']}, "
        f"phases={len(catalog['phase_by_paint_index'])}, "
        f"bytes={args.out.stat().st_size}, out={args.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
