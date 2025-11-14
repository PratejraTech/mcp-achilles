from __future__ import annotations

import pytest
import respx
from httpx import AsyncClient, Response

BASE_URL = "http://achilles-core.test/api/achilles/v1"


@pytest.mark.asyncio
@respx.mock
async def test_project_resolve(client: AsyncClient) -> None:
    route = respx.post(f"{BASE_URL}/projects/resolve").mock(
        return_value=Response(
            status_code=200,
            json={
                "project_id": "proj-1",
                "created": False,
                "canonical_name": "demo",
                "tags": ["monorepo"],
            },
        )
    )

    payload = {
        "workspace_id": "cursor://demo",
        "workspace_root": "/workspaces/demo",
        "labels": ["monorepo"],
        "create_if_missing": True,
    }

    response = await client.post("/api/achilles/v1/mcp/projects/resolve", json=payload)
    assert response.status_code == 200
    assert route.called
    assert response.json()["project_id"] == "proj-1"

