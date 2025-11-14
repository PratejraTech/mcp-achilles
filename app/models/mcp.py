"""Canonical MCP transport models shared by routes and the Achilles client."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class EventType(str, Enum):
    """Enumerates event categories that MCP clients may emit."""

    EDIT = "edit"
    SAVE = "save"
    AGENT_ACTION = "agent_action"
    TEST_RESULT = "test_result"
    BUILD_OUTPUT = "build_output"
    GIT_COMMIT = "git_commit"
    NOTE = "note"
    IDE_EVENT = "ide_event"
    OTHER = "other"


class SourceType(str, Enum):
    """Describes the originator of an event."""

    HUMAN = "human"
    AGENT = "agent"
    SYSTEM = "system"
    CI = "ci"
    IDE = "ide"


class AttributionSource(str, Enum):
    """Lists supported attribution channels for telemetry."""

    MCP_CURSOR = "mcp_cursor"
    CLI = "cli"
    CI_ADAPTER = "ci_adapter"
    OTHER = "other"


class SessionStatus(str, Enum):
    """Captures the lifecycle phase of a session."""

    ACTIVE = "active"
    COMPLETED = "completed"
    ABANDONED = "abandoned"
    FAILED = "failed"


class InsightSeverity(str, Enum):
    """Represents the urgency associated with a surfaced insight."""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class InsightCategory(str, Enum):
    """Groups insights into coarse categories for IDE display."""

    ERROR_DENSITY = "error_density"
    AGENT_REGRESSION = "agent_regression"
    CHURN = "churn"
    LOOP = "loop"
    META = "meta"
    OTHER = "other"


class MCPSessionCreate(BaseModel):
    """Inbound payload for creating a new Achilles session via MCP."""

    external_session_key: str
    user_id: str
    workspace_id: str
    project_id: Optional[str] = None
    start_time: str
    tags: Optional[List[str]] = None
    config_snapshot: Optional[Dict[str, Any]] = None


class MCPSessionUpdate(BaseModel):
    """Partial update payload for closing or retagging a session."""

    status: SessionStatus
    end_time: str
    tags: Optional[List[str]] = None
    config_snapshot: Optional[Dict[str, Any]] = None


class MCPSessionResolve(BaseModel):
    """Lookup payload used to resolve existing sessions by external key."""

    external_session_key: str
    workspace_id: Optional[str] = None
    user_id: Optional[str] = None


class SessionOut(BaseModel):
    """Full session representation returned by Achilles Core."""

    id: str
    external_session_key: Optional[str] = None
    user_id: str
    workspace_id: Optional[str] = None
    start_time: str
    end_time: Optional[str] = None
    status: SessionStatus
    event_count: int
    agent_activity_score: int
    human_activity_score: int
    error_density: Optional[float] = None
    milestone_breakdown: Optional[Dict[str, int]] = None
    tags: Optional[List[str]] = None
    config_snapshot: Optional[Dict[str, Any]] = None
    created_at: str
    updated_at: str


class MCPSessionResolveResponse(BaseModel):
    """Response envelope describing resolution outcome."""

    session: Optional[SessionOut]
    created: bool


class MCPProjectResolve(BaseModel):
    """Project mapping payload sent ahead of session creation."""

    workspace_id: str
    workspace_root: str
    vcs_remote_url: Optional[str] = None
    labels: Optional[List[str]] = None
    create_if_missing: bool = True


class ProjectResolveResponse(BaseModel):
    """Normalized project reference returned by Achilles Core."""

    project_id: str
    created: bool
    canonical_name: Optional[str] = None
    tags: Optional[List[str]] = None


class MCPEvent(BaseModel):
    """Single telemetry event emitted by IDEs or agents."""

    session_id: str
    event_type: EventType
    source_type: SourceType
    source_name: Optional[str] = None
    agent_metadata: Optional[Dict[str, Any]] = None
    file_path: Optional[str] = None
    project_root: Optional[str] = None
    language: Optional[str] = None
    payload: Optional[Dict[str, Any]] = None
    raw_message: Optional[str] = None
    attribution_source: AttributionSource = AttributionSource.MCP_CURSOR
    attribution_confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    client_timestamp: str
    event_hash: Optional[str] = None
    metadata_: Optional[Dict[str, Any]] = Field(default=None, alias="metadata_")

    model_config = ConfigDict(populate_by_name=True)


class MCPEventBatch(BaseModel):
    """Batch wrapper that allows MCP clients to stream multiple events at once."""

    events: List[MCPEvent]


class EventBatchResult(BaseModel):
    """Represents the success status for a batch entry."""

    index: int
    id: Optional[str] = None
    status: str


class EventBatchFailed(BaseModel):
    """Provides detail on events that failed validation upstream."""

    index: int
    error_code: str
    message: str
    details: Optional[Dict[str, Any]] = None


class EventBatchResponse(BaseModel):
    """Aggregate response capturing successes and failures."""

    results: List[EventBatchResult]
    failed: List[EventBatchFailed]


class MCPSessionSnapshotRequest(BaseModel):
    """Request body for persisting a session-level snapshot."""

    session_id: str
    snapshot_type: str
    payload: Dict[str, Any]


class MCPSessionSnapshotResponse(BaseModel):
    """Response returned after snapshot persistence."""

    snapshot_id: str
    created_at: str


class InsightOut(BaseModel):
    """Serializable insight surfaced to IDE users."""

    id: str
    session_id: str
    agent_id: Optional[str] = None
    severity: InsightSeverity
    category: InsightCategory
    title: str
    message: str
    payload: Optional[Dict[str, Any]] = None
    created_at: str


class MCPInsightsQuery(BaseModel):
    """Query constraints for retrieving recent insights."""

    session_id: str
    since: Optional[str] = None
    limit: int = Field(default=50, ge=1, le=200)


class MCPHandshakeRequest(BaseModel):
    """Initial handshake payload sent by MCP clients on startup."""

    client_name: str
    client_version: str
    ide_name: str
    ide_version: str
    workspace_root: str
    workspace_id: str
    user_id: str
    capabilities: Dict[str, bool]


class MCPHandshakeResponse(BaseModel):
    """Server configuration returned after a successful handshake."""

    server_name: str
    server_version: str
    mcp_session_token: str
    default_project_id: Optional[str] = None
    preferred_batch_size: int = Field(default=50, ge=1)
    max_payload_bytes: int = Field(default=1_048_576, ge=1)
    features: Dict[str, bool]

