from __future__ import annotations


class ThirdPartyPriceClient:
    """Reserved read-only adapter hook for future price providers."""

    async def close(self) -> None:
        return None
