from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["PYTHONIOENCODING"] = "utf-8"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent import DEFAULT_SCAN_QUERIES, _context_followup_answer, _queries_for_request, _should_answer_from_context, save_agent_feedback
from app.models import AgentChatInput, AgentFeedbackInput


def sample_row() -> dict:
    return {
        "market_hash_name": "★ Butterfly Knife | Lore (Factory New)",
        "type": "buy_now",
        "price_usd": 2078.09,
        "paint_seed": 129,
        "_is_uploaded_target": True,
        "_calc": {
            "best": {
                "net_profit_cny": 1069,
                "roi_on_cost": 0.0759,
                "net_receive_cny": 15146.01,
                "total_cost_cny": 14077.0,
                "sell_price_cny": 15299,
                "sale_fee_rate": 0.01,
                "expected_holding_days": 7,
                "usd_cny": 6.774,
                "verdict": "C / 小肉，只适合快速供出",
            }
        },
    }


def assert_context_question() -> None:
    inp = AgentChatInput(message="那不是都很差吗", context_rows=[sample_row()])
    assert _should_answer_from_context(inp)
    answer = _context_followup_answer(inp, 6.774) or ""
    assert "结论" in answer


def assert_credit_card_reprice() -> None:
    inp = AgentChatInput(
        message="如果我要信用卡充值呢",
        context_rows=[sample_row()],
        context_settings={"usd_cny": 6.774},
    )
    answer = _context_followup_answer(inp, 6.774) or ""
    assert "信用卡" in answer
    assert "重算" in answer
    assert "resolver" not in answer.lower()


def assert_generic_profit_scan_routes_to_watchlist() -> None:
    inp = AgentChatInput(message="找一些利润率较高的货")
    queries = _queries_for_request(inp, {})
    assert queries == DEFAULT_SCAN_QUERIES
    assert "找一些利润率较高的货" not in queries


def assert_feedback_learning() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        import app.agent as agent

        old_feedback = agent.FEEDBACK_PATH
        old_rules = agent.LEARNED_RULES_PATH
        agent.FEEDBACK_PATH = Path(tmp) / "feedback.jsonl"
        agent.LEARNED_RULES_PATH = Path(tmp) / "rules.json"
        try:
            save_agent_feedback(
                AgentFeedbackInput(
                    rating="wrong_route",
                    user_message="如果我要信用卡充值呢",
                    assistant_answer="bad resolver answer",
                    context_rows=[sample_row()],
                )
            )
            rules = json.loads(agent.LEARNED_RULES_PATH.read_text(encoding="utf-8"))
            assert "如果我要信用卡充值呢" in rules.get("context_phrases", [])
        finally:
            agent.FEEDBACK_PATH = old_feedback
            agent.LEARNED_RULES_PATH = old_rules


if __name__ == "__main__":
    assert_context_question()
    assert_credit_card_reprice()
    assert_generic_profit_scan_routes_to_watchlist()
    assert_feedback_learning()
    print("agent regression ok")
