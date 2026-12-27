#!/usr/bin/env python3
"""Offline verification & quantitative baseline benchmark for ByMykel/CSGO-API catalog."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import item_catalog, presets


def main() -> int:
    cat = item_catalog.load_catalog()
    assert cat.get("source_repo") == "ByMykel/CSGO-API", "Missing source_repo attribution"
    assert cat.get("source_license") == "MIT", "Unexpected license"
    assert cat.get("read_only") is True, "Catalog must be marked read_only"
    assert cat.get("skin_count", 0) >= 2000, f"Unexpectedly small catalog: {cat.get('skin_count')}"
    assert cat.get("bilingual_count") == cat.get("skin_count"), "Expected 100% EN/zh-CN coverage"

    # 1. Bilingual lookup tests (gun skins + gloves + knives)
    vice = item_catalog.lookup_items("迈阿密风云", limit=5)
    assert any(r["name_en"] == "★ Sport Gloves | Vice" for r in vice), vice

    redline = item_catalog.lookup_items("AK-47 | 红线", limit=5)
    assert any(r["name_en"] == "AK-47 | Redline" for r in redline), redline

    asiimov = item_catalog.lookup_items("二西莫夫", limit=10)
    assert any(r["name_en"] == "AWP | Asiimov" for r in asiimov), asiimov

    # 2. Exact float bounds & legal wear verification
    redline_bounds = item_catalog.get_float_bounds("AK-47 | Redline (Field-Tested)")
    assert redline_bounds is not None and redline_bounds["min_float"] == 0.1 and redline_bounds["max_float"] == 0.7
    assert item_catalog.is_valid_wear("AK-47 | Redline (Factory New)") is False
    assert item_catalog.is_valid_wear("AK-47 | Redline (Field-Tested)") is True

    asiimov_bounds = item_catalog.get_float_bounds("AWP | Asiimov")
    assert asiimov_bounds is not None and asiimov_bounds["min_float"] == 0.18 and asiimov_bounds["max_float"] == 1.0
    assert item_catalog.is_valid_wear("AWP | Asiimov (Minimal Wear)") is False
    assert item_catalog.is_valid_wear("AWP | Asiimov (Field-Tested)") is True

    kara_gd = item_catalog.get_float_bounds("★ Karambit | Gamma Doppler (Factory New)", paint_index=568)
    assert kara_gd is not None and kara_gd["phase"] == "Emerald" and kara_gd["max_float"] == 0.08
    assert item_catalog.is_valid_wear("★ Karambit | Gamma Doppler (Field-Tested)") is False
    assert item_catalog.is_valid_wear("★ Karambit | Gamma Doppler (Factory New)") is True

    # 3. Phase coverage must strictly expand local presets.PHASE_BY_PAINT_INDEX
    cat_phases = item_catalog.catalog_phase_map()
    for pi, ph in presets.PHASE_BY_PAINT_INDEX.items():
        assert cat_phases.get(pi) == ph, f"Phase mismatch for {pi}: {cat_phases.get(pi)} != {ph}"
    assert len(cat_phases) > len(presets.PHASE_BY_PAINT_INDEX), "Expected expanded phase coverage"
    assert cat_phases.get(1119) == "Emerald", "Expected Glock-18 Gamma Doppler Emerald (1119)"

    # 4. Quantitative baseline audit
    audit = item_catalog.audit_local_baseline()
    assert audit["catalog_total_skins"] >= 2000
    assert audit["catalog_phases"] >= 24

    print("item_catalog_check OK")
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
