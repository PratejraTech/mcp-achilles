from __future__ import annotations

import pytest
import respx
from httpx import AsyncClient, Response

BASE_URL = "http://achilles-core.test/api/achilles/v1"


@pytest.mark.asyncio
@respx.mock
async def test_handshake_proxies_to_achilles(client: AsyncClient) -> None:
    route = respx.post(f"{BASE_URL}/mcp/handshake").mock(
        return_value=Response(
            status_code=200,
            json={
                "server_name": "achilles-core",
                "server_version": "1.0.0",
                "mcp_session_token": "token-123",
                "default_project_id": "proj-1",
                "preferred_batch_size": 20,
                "max_payload_bytes": 1000000,
                "features": {"accept_client_agent_performance": False},
            },
        )
    )

    payload = {
        "client_name": "cursor-mcp",
        "client_version": "0.1.0",
        "ide_name": "cursor",
        "ide_version": "0.47.0",
        "workspace_root": "/workspaces/demo",
        "workspace_id": "cursor://demo",
        "user_id": "dev@example.com",
        "capabilities": {"batch_signals": True},
    }

    response = await client.post("/api/achilles/v1/mcp/handshake", json=payload)
    assert response.status_code == 200
    assert route.called
    assert response.json()["mcp_session_token"] == "token-123"

