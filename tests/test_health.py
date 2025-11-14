from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_gateway_health_endpoint(client: AsyncClient) -> None:
    response = await client.get("/api/achilles/v1/mcp/health")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["accepting_signals"] is True
    assert isinstance(payload["uptime_seconds"], (int, float))

