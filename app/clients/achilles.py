"""Async HTTP client that proxies MCP traffic to Achilles Core."""

from __future__ import annotations

import asyncio
import logging
from typing import List, Optional

import httpx

from app.config import settings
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

logger = logging.getLogger(__name__)


class AchillesClient:
    """Thin wrapper around Achilles Core REST endpoints."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> None:
        self.base_url = (base_url or str(settings.ACHILLES_BASE_URL)).rstrip("/")
        self.api_key = api_key or settings.ACHILLES_API_KEY
        self.timeout = timeout or settings.HTTP_TIMEOUT_SECONDS
        self.max_retries = max(1, max_retries or settings.HTTP_MAX_RETRIES)
        self._client = httpx.AsyncClient(base_url=self.base_url, timeout=self.timeout)

    async def close(self) -> None:
        """Close the underlying HTTPX client."""

        await self._client.aclose()

    def _headers(self) -> dict[str, str]:
        """Return common headers for outbound calls."""

        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        """Execute an HTTP request with simple retry semantics."""

        headers = kwargs.pop("headers", {})
        headers.update(self._headers())
        backoff = 0.1

        for attempt in range(self.max_retries):
            try:
                response = await self._client.request(method, url, headers=headers, **kwargs)
                response.raise_for_status()
                return response
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status >= 500 and attempt < self.max_retries - 1:
                    logger.debug("Retrying %s %s due to %s", method, url, status)
                    await asyncio.sleep(backoff)
                    backoff *= 2
                    continue
                raise
            except httpx.TransportError:
                if attempt < self.max_retries - 1:
                    logger.debug("Transport error calling %s %s, retrying", method, url)
                    await asyncio.sleep(backoff)
                    backoff *= 2
                    continue
                raise

        raise RuntimeError(f"Failed to call Achilles endpoint {url} after {self.max_retries} attempts.")

    async def handshake(self, payload: MCPHandshakeRequest) -> MCPHandshakeResponse:
        """Perform the MCP handshake against Achilles Core."""

        response = await self._request(
            "POST",
            "/mcp/handshake",
            json=payload.model_dump(mode="json"),
        )
        return MCPHandshakeResponse.model_validate(response.json())

    async def health(self) -> MCPHealthResponse:
        """Fetch the upstream MCP health for diagnostics."""

        response = await self._request("GET", "/mcp/health")
        return MCPHealthResponse.model_validate(response.json())

    async def start_session(self, payload: MCPSessionCreate) -> SessionOut:
        """Proxy session creation to Achilles Core."""

        response = await self._request(
            "POST",
            "/mcp/sessions",
            json=payload.model_dump(mode="json"),
        )
        return SessionOut.model_validate(response.json())

    async def end_session(self, session_id: str, payload: MCPSessionUpdate) -> SessionOut:
        """Patch a session's lifecycle state upstream."""

        response = await self._request(
            "PATCH",
            f"/mcp/sessions/{session_id}",
            json=payload.model_dump(mode="json"),
        )
        return SessionOut.model_validate(response.json())

    async def resolve_session(self, payload: MCPSessionResolve) -> MCPSessionResolveResponse:
        """Resolve a session by its external key."""

        response = await self._request(
            "POST",
            "/mcp/sessions/resolve",
            json=payload.model_dump(mode="json"),
        )
        return MCPSessionResolveResponse.model_validate(response.json())

    async def resolve_project(self, payload: MCPProjectResolve) -> ProjectResolveResponse:
        """Resolve or create the canonical project mapping."""

        response = await self._request(
            "POST",
            "/projects/resolve",
            json=payload.model_dump(mode="json"),
        )
        return ProjectResolveResponse.model_validate(response.json())

    async def send_signals_batch(self, payload: MCPEventBatch) -> EventBatchResponse:
        """Forward a batch of MCP events to Achilles Core."""

        response = await self._request(
            "POST",
            "/signals/events/batch",
            json=payload.model_dump(mode="json"),
        )
        return EventBatchResponse.model_validate(response.json())

    async def snapshot_session_state(
        self, payload: MCPSessionSnapshotRequest
    ) -> MCPSessionSnapshotResponse:
        """Capture a point-in-time snapshot for the given session."""

        response = await self._request(
            "POST",
            "/state/session",
            json=payload.model_dump(mode="json"),
        )
        return MCPSessionSnapshotResponse.model_validate(response.json())

    async def get_insights(self, payload: MCPInsightsQuery) -> List[InsightOut]:
        """Retrieve recent insights for a session."""

        response = await self._request(
            "POST",
            "/signals/insights",
            json=payload.model_dump(mode="json"),
        )
        data = response.json()
        return [InsightOut.model_validate(item) for item in data]

