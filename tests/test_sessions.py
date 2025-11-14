from __future__ import annotations

import pytest
import respx
from httpx import AsyncClient, Response

BASE_URL = "http://achilles-core.test/api/achilles/v1"


@pytest.mark.asyncio
@respx.mock
async def test_start_session(client: AsyncClient) -> None:
    route = respx.post(f"{BASE_URL}/mcp/sessions").mock(
        return_value=Response(
            status_code=200,
            json={
                "id": "sess-123",
                "external_session_key": "cursor://demo::1",
                "user_id": "dev@example.com",
                "workspace_id": "cursor://demo",
                "start_time": "2025-11-15T03:12:00Z",
                "end_time": None,
                "status": "active",
                "event_count": 0,
                "agent_activity_score": 0,
                "human_activity_score": 0,
                "created_at": "2025-11-15T03:12:01Z",
                "updated_at": "2025-11-15T03:12:01Z",
            },
        )
    )

    payload = {
        "external_session_key": "cursor://demo::1",
        "user_id": "dev@example.com",
        "workspace_id": "cursor://demo",
        "project_id": "proj-1",
        "start_time": "2025-11-15T03:12:00Z",
    }

    response = await client.post("/api/achilles/v1/mcp/sessions", json=payload)
    assert response.status_code == 200
    assert route.called
    assert response.json()["id"] == "sess-123"


@pytest.mark.asyncio
@respx.mock
async def test_end_session(client: AsyncClient) -> None:
    route = respx.patch(f"{BASE_URL}/mcp/sessions/sess-123").mock(
        return_value=Response(
            status_code=200,
            json={
                "id": "sess-123",
                "external_session_key": "cursor://demo::1",
                "user_id": "dev@example.com",
                "workspace_id": "cursor://demo",
                "start_time": "2025-11-15T03:12:00Z",
                "end_time": "2025-11-15T05:12:00Z",
                "status": "completed",
                "event_count": 5,
                "agent_activity_score": 2,
                "human_activity_score": 3,
                "created_at": "2025-11-15T03:12:01Z",
                "updated_at": "2025-11-15T05:12:01Z",
            },
        )
    )

    payload = {
        "status": "completed",
        "end_time": "2025-11-15T05:12:00Z",
    }

    response = await client.patch("/api/achilles/v1/mcp/sessions/sess-123", json=payload)
    assert response.status_code == 200
    assert route.called
    assert response.json()["status"] == "completed"


@pytest.mark.asyncio
@respx.mock
async def test_resolve_session(client: AsyncClient) -> None:
    route = respx.post(f"{BASE_URL}/mcp/sessions/resolve").mock(
        return_value=Response(
            status_code=200,
            json={
                "session": {
                    "id": "sess-123",
                    "external_session_key": "cursor://demo::1",
                    "user_id": "dev@example.com",
                    "workspace_id": "cursor://demo",
                    "start_time": "2025-11-15T03:12:00Z",
                    "end_time": None,
                    "status": "active",
                    "event_count": 0,
                    "agent_activity_score": 0,
                    "human_activity_score": 0,
                    "created_at": "2025-11-15T03:12:01Z",
                    "updated_at": "2025-11-15T03:12:01Z",
                },
                "created": False,
            },
        )
    )

    payload = {
        "external_session_key": "cursor://demo::1",
    }

    response = await client.post("/api/achilles/v1/mcp/sessions/resolve", json=payload)
    assert response.status_code == 200
    assert route.called
    assert response.json()["created"] is False

