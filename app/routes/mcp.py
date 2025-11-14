"""FastAPI router exposing MCP-compatible endpoints."""

from __future__ import annotations

import time
from typing import AsyncGenerator, List

from fastapi import APIRouter, Depends, Path

from app.clients.achilles import AchillesClient
from app.models.health import MCPHealthResponse
from app.models.mcp import (
    EventBatchResponse,
    InsightOut,
    MCPEventBatch,
    MCPHandshakeRequest,
    MCPHandshakeResponse,
    MCPInsightsQuery,
    MCPProjectResolve,
    MCPSessionCreate,
    MCPSessionResolve,
    MCPSessionResolveResponse,
    MCPSessionSnapshotRequest,
    MCPSessionSnapshotResponse,
    MCPSessionUpdate,
    ProjectResolveResponse,
    SessionOut,
)

router = APIRouter()
_START_TIME = time.time()


async def get_achilles_client() -> AsyncGenerator[AchillesClient, None]:
    """Provide a short-lived Achilles client for the request lifecycle."""

    client = AchillesClient()
    try:
        yield client
    finally:
        await client.close()


@router.get("/health", response_model=MCPHealthResponse)
async def mcp_health() -> MCPHealthResponse:
    """Report gateway-local health information."""

    uptime_seconds = time.time() - _START_TIME
    return MCPHealthResponse(
        status="ok",
        uptime_seconds=uptime_seconds,
        accepting_signals=True,
        last_ingest_error_at=None,
    )


@router.post("/handshake", response_model=MCPHandshakeResponse)
async def mcp_handshake(
    payload: MCPHandshakeRequest,
    client: AchillesClient = Depends(get_achilles_client),
) -> MCPHandshakeResponse:
    """Negotiate MCP capabilities with Achilles Core."""

    return await client.handshake(payload)


@router.post("/sessions", response_model=SessionOut)
async def mcp_start_session(
    payload: MCPSessionCreate,
    client: AchillesClient = Depends(get_achilles_client),
) -> SessionOut:
    """Create a new session bound to the active workspace."""

    return await client.start_session(payload)


@router.patch("/sessions/{session_id}", response_model=SessionOut)
async def mcp_end_session(
    session_id: str = Path(..., description="Achilles session UUID"),
    payload: MCPSessionUpdate = ...,
    client: AchillesClient = Depends(get_achilles_client),
) -> SessionOut:
    """Update a session lifecycle entry."""

    return await client.end_session(session_id=session_id, payload=payload)


@router.post("/sessions/resolve", response_model=MCPSessionResolveResponse)
async def mcp_resolve_session(
    payload: MCPSessionResolve,
    client: AchillesClient = Depends(get_achilles_client),
) -> MCPSessionResolveResponse:
    """Resolve an existing session before creating duplicates."""

    return await client.resolve_session(payload)


@router.post("/projects/resolve", response_model=ProjectResolveResponse)
async def mcp_resolve_project(
    payload: MCPProjectResolve,
    client: AchillesClient = Depends(get_achilles_client),
) -> ProjectResolveResponse:
    """Resolve the canonical project for a workspace."""

    return await client.resolve_project(payload)


@router.post("/signals/events/batch", response_model=EventBatchResponse)
async def mcp_send_signals_batch(
    payload: MCPEventBatch,
    client: AchillesClient = Depends(get_achilles_client),
) -> EventBatchResponse:
    """Forward a batch of MCP events upstream."""

    return await client.send_signals_batch(payload)


@router.post("/state/session", response_model=MCPSessionSnapshotResponse)
async def mcp_snapshot_session_state(
    payload: MCPSessionSnapshotRequest,
    client: AchillesClient = Depends(get_achilles_client),
) -> MCPSessionSnapshotResponse:
    """Capture a session-level snapshot."""

    return await client.snapshot_session_state(payload)


@router.post("/signals/insights", response_model=List[InsightOut])
async def mcp_get_insights(
    payload: MCPInsightsQuery,
    client: AchillesClient = Depends(get_achilles_client),
) -> List[InsightOut]:
    """Fetch recent insights for a session."""

    return await client.get_insights(payload)

