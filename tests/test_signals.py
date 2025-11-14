from __future__ import annotations

import pytest
import respx
from httpx import AsyncClient, Response

BASE_URL = "http://achilles-core.test/api/achilles/v1"


@pytest.mark.asyncio
@respx.mock
async def test_signals_batch_partial_failure(client: AsyncClient) -> None:
    route = respx.post(f"{BASE_URL}/signals/events/batch").mock(
        return_value=Response(
            status_code=200,
            json={
                "results": [
                    {"index": 0, "id": "evt-1", "status": "ok"},
                ],
                "failed": [
                    {
                        "index": 1,
                        "error_code": "SCHEMA_VIOLATION",
                        "message": "missing client_timestamp",
                        "details": {"field": "client_timestamp"},
                    }
                ],
            },
        )
    )

    payload = {
        "events": [
            {
                "session_id": "sess-123",
                "event_type": "edit",
                "source_type": "human",
                "client_timestamp": "2025-11-15T03:14:00Z",
            },
            {
                "session_id": "sess-123",
                "event_type": "save",
                "source_type": "human",
                "client_timestamp": "2025-11-15T03:14:05Z",
            },
        ]
    }

    response = await client.post(
        "/api/achilles/v1/mcp/signals/events/batch",
        json=payload,
    )
    assert response.status_code == 200
    assert route.called
    body = response.json()
    assert len(body["results"]) == 1
    assert len(body["failed"]) == 1

