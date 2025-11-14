from __future__ import annotations

import pytest
import respx
from httpx import AsyncClient, Response

BASE_URL = "http://achilles-core.test/api/achilles/v1"


@pytest.mark.asyncio
@respx.mock
async def test_insights_listing(client: AsyncClient) -> None:
    route = respx.post(f"{BASE_URL}/signals/insights").mock(
        return_value=Response(
            status_code=200,
            json=[
                {
                    "id": "ins-1",
                    "session_id": "sess-123",
                    "severity": "warning",
                    "category": "agent_regression",
                    "title": "High overrides",
                    "message": "60% overrides in last 10m",
                    "created_at": "2025-11-15T03:30:00Z",
                }
            ],
        )
    )

    payload = {"session_id": "sess-123", "limit": 10}

    response = await client.post("/api/achilles/v1/mcp/signals/insights", json=payload)
    assert response.status_code == 200
    assert route.called
    data = response.json()
    assert data[0]["severity"] == "warning"

