"""Offline checks for public price selection and fail-closed HTTP behavior."""
import asyncio
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from public_quotes import URL, prune_old_snapshots, run, select_rows


def main():
    sample = dict(market_hash_name="A | B", currency="USD", min_price=10, quantity=4,
                  updated_at=1700000000)
    bad = [dict(sample, **change) for change in (
        {"currency": "EUR"}, {"quantity": 0}, {"min_price": None}, {"min_price": -1},
        {"market_hash_name": "B"}, {"min_price": float("nan")})]
    rows = select_rows(bad + [sample], ["A | B"], 7)
    assert len(rows) == 1 and rows[0]["cny"] == 70
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory)
        request = httpx.Request("GET", URL)
        with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as get:
            get.return_value = httpx.Response(429, request=request)
            try:
                asyncio.run(run(["A | B"], target))
            except httpx.HTTPStatusError as exc:
                assert exc.response.status_code == 429
            else:
                raise AssertionError("Expected rate limit failure")
            get.assert_awaited_once()
            assert not list(target.iterdir())
            get.return_value = httpx.Response(200, json=[sample], request=request)
            with patch("public_quotes.FXClient.get_usd_cny", return_value={"rate": 7, "provider": "test"}):
                assert asyncio.run(run(["A | B", "missing"], target)) == 1
                assert "Missing floor for missing" in next(target.glob("*.md")).read_text()
            for stem in ("20260101T000000Z", "20260102T000000Z", "20260103T000000Z"):
                (target / f"{stem}.json").write_text("{}", encoding="utf-8")
                (target / f"{stem}.md").write_text("# x\n", encoding="utf-8")
            assert prune_old_snapshots(target, 2) == 2
            assert len(list(target.glob("*.json"))) == 2
            assert len(list(target.glob("*.md"))) == 2
    print("public quote checks passed")


if __name__ == "__main__":
    main()
