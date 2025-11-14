from __future__ import annotations

import pytest
import respx
from httpx import AsyncClient, Response

BASE_URL = "http://achilles-core.test/api/achilles/v1"


@pytest.mark.asyncio
@respx.mock
async def test_snapshot_session_state(client: AsyncClient) -> None:
    route = respx.post(f"{BASE_URL}/state/session").mock(
        return_value=Response(
            status_code=200,
            json={"snapshot_id": "snap-1", "created_at": "2025-11-15T03:20:00Z"},
        )
    )

    payload = {
        "session_id": "sess-123",
        "snapshot_type": "workspace_state",
        "payload": {"open_files": ["app/main.py"]},
    }

    response = await client.post("/api/achilles/v1/mcp/state/session", json=payload)
    assert response.status_code == 200
    assert route.called
    assert response.json()["snapshot_id"] == "snap-1"

