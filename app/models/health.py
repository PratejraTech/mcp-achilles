"""Health models reported by the gateway and optionally by Achilles Core."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class MCPHealthResponse(BaseModel):
    """Structured payload consumed by MCP clients for diagnostics."""

    status: str
    uptime_seconds: float
    accepting_signals: bool
    last_ingest_error_at: Optional[str] = None

