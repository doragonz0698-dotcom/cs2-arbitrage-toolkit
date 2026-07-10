from __future__ import annotations

import json
import asyncio
import os
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.adapters.csqaq import CSQAQClient
from app.patterns import classify_pattern
from app.presets import candidates_from_csqaq_suggestions, resolve_csfloat_search
import app.search_resolver_ai as ai_resolver


def app_version() -> str:
    text = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    match = re.search(r'^VERSION\s*=\s*"([^"]+)"', text, re.M)
    assert match, "VERSION missing from app/main.py"
    return match.group(1)


def assert_resolver() -> None:
    expected = {
        "绿爪": ("★ Karambit | Gamma Doppler (Factory New)", 568, "Emerald"),
        "红爪": ("★ Karambit | Doppler (Factory New)", 415, "Ruby"),
        "蓝爪": ("★ Karambit | Doppler (Factory New)", 416, "Sapphire"),
        "绿m9": ("★ M9 Bayonet | Gamma Doppler (Factory New)", 568, "Emerald"),
        "红m9": ("★ M9 Bayonet | Doppler (Factory New)", 415, "Ruby"),
        "蓝m9": ("★ M9 Bayonet | Doppler (Factory New)", 416, "Sapphire"),
        "爪p1": ("★ Karambit | Doppler (Factory New)", 418, "Phase 1"),
        "爪p2": ("★ Karambit | Doppler (Factory New)", 419, "Phase 2"),
        "爪p3": ("★ Karambit | Doppler (Factory New)", 420, "Phase 3"),
        "爪p4": ("★ Karambit | Doppler (Factory New)", 421, "Phase 4"),
        "爪伽马p2": ("★ Karambit | Gamma Doppler (Factory New)", 570, "Phase 2"),
    }
    for query, (market_hash_name, paint_index, phase) in expected.items():
        result = resolve_csfloat_search(query)
        assert result["market_hash_name"] == market_hash_name, json.dumps(result, ensure_ascii=False)
        assert result["paint_index"] == paint_index, json.dumps(result, ensure_ascii=False)
        assert result["phase_filter"] == phase, json.dumps(result, ensure_ascii=False)
        assert result["needs_clarification"] is False, json.dumps(result, ensure_ascii=False)
        assert len(result["candidates"]) == 1, json.dumps(result, ensure_ascii=False)

    ambiguous = resolve_csfloat_search("紫外狂潮")
    assert ambiguous["candidates"] == [], json.dumps(ambiguous, ensure_ascii=False)
    assert ambiguous["needs_clarification"] is True


def assert_csqaq_name_library_normalization() -> None:
    row = {
        "id": 6816,
        "name": "爪子刀（★） | 紫外线 (崭新出厂)",
        "market_hash_name": "★ Karambit | Ultraviolet (Factory New)",
    }
    normalized = CSQAQClient.normalize_good_id_row(row)
    assert normalized is not None
    assert normalized["good_id"] == "6816"
    assert normalized["market_hash_name"] == "★ Karambit | Ultraviolet (Factory New)"

    candidates = candidates_from_csqaq_suggestions("紫外狂潮", [normalized])
    assert len(candidates) == 1
    assert candidates[0]["market_hash_name"] == "★ Karambit | Ultraviolet (Factory New)"
    assert candidates[0]["wear"] == "Factory New"

    suggest_only = CSQAQClient.normalize_suggest_row({"id": "1", "value": "紫外狂潮"})
    assert suggest_only is not None
    assert suggest_only["market_hash_name"] is None
    assert candidates_from_csqaq_suggestions("紫外狂潮", [suggest_only]) == []


def assert_ai_resolver_consistency() -> None:
    old_key = os.environ.pop("OPENAI_API_KEY", None)
    try:
        strong = asyncio.run(ai_resolver.resolve_search_with_ai("绿爪", allow_fallback=True))
        assert strong["resolver"] == "local_rule", json.dumps(strong, ensure_ascii=False)
        assert strong["market_hash_name"] == "★ Karambit | Gamma Doppler (Factory New)"
        assert strong["paint_index"] == 568
        assert strong["phase_filter"] == "Emerald"

        class FakeCSQAQClient:
            async def search_good_ids(self, search: str, *, limit: int = 8) -> dict:
                return {
                    "source": "fake.good_id",
                    "suggestions": [
                        {
                            "good_id": "6816",
                            "value": "爪子刀（★） | 紫外线 (崭新出厂)",
                            "market_hash_name": "★ Karambit | Ultraviolet (Factory New)",
                        }
                    ],
                }

            async def search_suggest(self, search: str, *, limit: int = 8) -> dict:
                raise AssertionError("search_suggest should not be used when good_id search succeeds")

        old_client = ai_resolver.CSQAQClient
        ai_resolver.CSQAQClient = lambda *args, **kwargs: FakeCSQAQClient()
        try:
            broad = asyncio.run(ai_resolver.resolve_search_with_ai("紫外狂潮", allow_fallback=True))
        finally:
            ai_resolver.CSQAQClient = old_client
        assert broad["resolver"] == "fake.good_id", json.dumps(broad, ensure_ascii=False)
        assert broad["market_hash_name"] == "★ Karambit | Ultraviolet (Factory New)"
    finally:
        if old_key is not None:
            os.environ["OPENAI_API_KEY"] = old_key


def assert_pattern_database() -> None:
    tracked = classify_pattern(
        market_hash_name="★ Karambit | Gamma Doppler (Factory New)",
        paint_seed=570,
        paint_index=568,
    )
    assert tracked["is_tracked"] is True
    assert tracked["best"]["tier"] == "T1"

    untracked = classify_pattern(
        market_hash_name="★ Karambit | Gamma Doppler (Factory New)",
        paint_seed=117,
        paint_index=568,
    )
    assert untracked["is_tracked"] is False, json.dumps(untracked, ensure_ascii=False)

    m9 = classify_pattern(
        market_hash_name="★ M9 Bayonet | Doppler (Factory New)",
        paint_seed=40,
        paint_index=416,
    )
    assert m9["is_tracked"] is True
    assert m9["best"]["tier"] == "T3+"

    nocts_out = classify_pattern(
        market_hash_name="★ Sport Gloves | Nocts (Field-Tested)",
        paint_seed=1,
        paint_index=None,
    )
    assert nocts_out["is_tracked"] is False

    nocts_in = classify_pattern(
        market_hash_name="★ Sport Gloves | Nocts (Field-Tested)",
        paint_seed=16,
        paint_index=None,
    )
    assert nocts_in["is_tracked"] is True
    assert nocts_in["best"]["tier"] == "IN"


def assert_ui_state_isolation() -> None:
    html = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")

    active = re.search(r"function activeAgentContextRows\(\) \{(?P<body>.*?)\n\}", html, re.S)
    assert active, "activeAgentContextRows missing"
    assert "state.rows" not in active.group("body")

    apply = re.search(r"function applyAgentExtracted\(extracted, options = \{\}\) \{(?P<body>.*?)\n\}", html, re.S)
    assert apply, "applyAgentExtracted missing"
    assert "if (!options.syncManual) return;" in apply.group("body")

    agent_cards = re.search(r"\$\('agentCards'\)\.addEventListener\('click', async \(event\) => \{(?P<body>.*?)\n\}\);", html, re.S)
    assert agent_cards, "agentCards handler missing"
    assert "importAgentRows()" not in agent_cards.group("body")
    assert "mountId: 'agentCards'" in agent_cards.group("body")


def assert_openapi_action_schema_current() -> None:
    schema = yaml.safe_load((ROOT / "openapi_action_schema.yaml").read_text(encoding="utf-8"))
    assert schema["info"]["version"] == app_version()
    paths = set(schema.get("paths") or {})
    required = {
        "/api/v1/agent/chat",
        "/api/v1/agent/feedback",
        "/api/v1/ai/analyze",
        "/api/v1/csfloat/resolve-search",
        "/api/v1/csfloat/resolve-candidates",
        "/api/v1/csfloat/listings",
        "/api/v1/csqaq/goods/search",
        "/api/v1/csqaq/search/suggest",
        "/api/v1/csqaq/prices/by-name",
        "/api/v1/csqaq/cache/lookup",
        "/api/v1/csqaq/status",
        "/api/v1/patterns/db",
        "/api/v1/patterns/classify",
        "/api/v1/opportunity/bulk-evaluate",
        "/api/v1/report/quote",
    }
    missing = sorted(required - paths)
    assert not missing, f"openapi_action_schema.yaml missing paths: {missing}"


if __name__ == "__main__":
    assert_resolver()
    assert_csqaq_name_library_normalization()
    assert_ai_resolver_consistency()
    assert_pattern_database()
    assert_ui_state_isolation()
    assert_openapi_action_schema_current()
    print("regression ok")
