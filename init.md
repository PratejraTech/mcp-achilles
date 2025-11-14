Nice, this is exactly the right move for cleanliness: make the MCP integration its own **stateless gateway** service, and keep Achilles core focused on storage + analytics.

I’ll give you:

1. **Service architecture & boundary**
2. **Folder structure for a dedicated MCP service**
3. **FastAPI app + settings**
4. **Pydantic models (MCP transport layer)**
5. **Achilles HTTP client using httpx**
6. **MCP router that proxies to Achilles core**

You can plug this in as a new repo (`achilles-mcp-gateway`) or as a sibling service in a monorepo.

---

## 1. Architecture & Boundary

**MCP Service (this)**

* Exposes the same MCP-friendly HTTP API you already designed:

  * `/api/achilles/v1/mcp/...`
* Acts as the **only thing IDEs/agents talk to**.
* Validates + normalizes payloads, adds attribution metadata.
* Forwards to **Achilles core API** (your main backend) at:

  * `ACHILLES_BASE_URL=/api/achilles/v1`

**Achilles Core**

* Implements `/sessions/*`, `/signals/*`, `/state/*`, `/projects/*`, `/agents/*`, `/errors/*` etc.
* Owns DB, metrics, insight generation, correlations, etc.
* Treats MCP gateway as “just another client”.

The MCP service is intentionally **stateless**: no DB, no migrations. Just config, logging, HTTP, and Pydantic.

---

## 2. Folder Structure (Separate Service)

```bash
achilles-mcp-gateway/
  pyproject.toml
  README.md
  .env.example
  docker-compose.yml
  Dockerfile

  app/
    __init__.py
    main.py              # FastAPI app factory + entrypoint

    config.py            # Pydantic BaseSettings

    models/
      __init__.py
      mcp.py             # MCP transport schemas (Pydantic v2)
      health.py

    clients/
      __init__.py
      achilles.py        # Async HTTP client to Achilles core

    routes/
      __init__.py
      mcp.py             # /api/achilles/v1/mcp/* endpoints

    middleware/
      __init__.py
      logging.py
      correlation_id.py

    utils/
      __init__.py
      time.py
      ids.py
      logging.py

  tests/
    __init__.py
    test_health.py
    test_mcp_sessions.py
    test_mcp_signals.py
```

You can drop this as a standalone repo or as a `services/achilles-mcp-gateway` directory in a monorepo.

---

## 3. Settings (`app/config.py`)

```python
# app/config.py

from __future__ import annotations

from pydantic import BaseSettings, AnyHttpUrl, Field


class Settings(BaseSettings):
    # Where Achilles core lives (e.g. http://achilles-core:8000/api/achilles/v1)
    ACHILLES_BASE_URL: AnyHttpUrl = Field(..., description="Base URL of Achilles core API (without trailing slash).")

    # Bearer / API key for auth against Achilles core
    ACHILLES_API_KEY: str = Field(..., description="API key or token for Achilles core.")

    # HTTP client behaviour
    HTTP_TIMEOUT_SECONDS: float = 10.0
    HTTP_MAX_RETRIES: int = 3

    # Service metadata
    SERVICE_NAME: str = "achilles-mcp-gateway"
    SERVICE_VERSION: str = "1.0.0"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
```

`.env.example`:

```env
ACHILLES_BASE_URL=http://achilles-core:8000/api/achilles/v1
ACHILLES_API_KEY=changeme
HTTP_TIMEOUT_SECONDS=10
HTTP_MAX_RETRIES=3
```

---

## 4. Core Pydantic Models (`app/models/mcp.py`)

These are the same shapes we want to expose to MCP clients and pass through to Achilles.

```python
# app/models/mcp.py

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict


# Enums

class EventType(str, Enum):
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
    HUMAN = "human"
    AGENT = "agent"
    SYSTEM = "system"
    CI = "ci"
    IDE = "ide"


class AttributionSource(str, Enum):
    MCP_CURSOR = "mcp_cursor"
    CLI = "cli"
    CI_ADAPTER = "ci_adapter"
    OTHER = "other"


class SessionStatus(str, Enum):
    ACTIVE = "active"
    COMPLETED = "completed"
    ABANDONED = "abandoned"
    FAILED = "failed"


class InsightSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class InsightCategory(str, Enum):
    ERROR_DENSITY = "error_density"
    AGENT_REGRESSION = "agent_regression"
    CHURN = "churn"
    LOOP = "loop"
    META = "meta"
    OTHER = "other"


# Sessions

class MCPSessionCreate(BaseModel):
    external_session_key: str
    user_id: str
    workspace_id: str
    project_id: Optional[str] = None
    start_time: str  # ISO-8601
    tags: Optional[List[str]] = None
    config_snapshot: Optional[Dict[str, Any]] = None


class MCPSessionUpdate(BaseModel):
    status: SessionStatus
    end_time: str  # ISO-8601
    tags: Optional[List[str]] = None
    config_snapshot: Optional[Dict[str, Any]] = None


class MCPSessionResolve(BaseModel):
    external_session_key: str
    workspace_id: Optional[str] = None
    user_id: Optional[str] = None


class SessionOut(BaseModel):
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
    session: Optional[SessionOut]
    created: bool


# Projects

class MCPProjectResolve(BaseModel):
    workspace_id: str
    workspace_root: str
    vcs_remote_url: Optional[str] = None
    labels: Optional[List[str]] = None
    create_if_missing: bool = True


class ProjectResolveResponse(BaseModel):
    project_id: str
    created: bool
    canonical_name: Optional[str] = None
    tags: Optional[List[str]] = None


# Events / signals

class MCPEvent(BaseModel):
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
    attribution_confidence: Optional[float] = Field(
        default=None, ge=0.0, le=1.0
    )

    client_timestamp: str  # ISO-8601
    event_hash: Optional[str] = None

    metadata_: Optional[Dict[str, Any]] = Field(default=None, alias="metadata_")

    model_config = ConfigDict(populate_by_name=True)


class MCPEventBatch(BaseModel):
    events: List[MCPEvent]


class EventBatchResult(BaseModel):
    index: int
    id: Optional[str] = None
    status: str


class EventBatchFailed(BaseModel):
    index: int
    error_code: str
    message: str
    details: Optional[Dict[str, Any]] = None


class EventBatchResponse(BaseModel):
    results: List[EventBatchResult]
    failed: List[EventBatchFailed]


# Snapshots

class MCPSessionSnapshotRequest(BaseModel):
    session_id: str
    snapshot_type: str
    payload: Dict[str, Any]


class MCPSessionSnapshotResponse(BaseModel):
    snapshot_id: str
    created_at: str


# Insights

class InsightOut(BaseModel):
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
    session_id: str
    since: Optional[str] = None
    limit: int = Field(default=50, ge=1, le=200)
```

And a simple health model:

```python
# app/models/health.py

from pydantic import BaseModel
from typing import Optional


class MCPHealthResponse(BaseModel):
    status: str
    uptime_seconds: float
    accepting_signals: bool
    last_ingest_error_at: Optional[str] = None
```

---

## 5. Achilles HTTP Client (`app/clients/achilles.py`)

This is the gateway from MCP service → Achilles core.

```python
# app/clients/achilles.py

from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx

from app.config import settings
from app.models.mcp import (
    MCPSessionCreate,
    MCPSessionUpdate,
    MCPSessionResolve,
    SessionOut,
    MCPSessionResolveResponse,
    MCPProjectResolve,
    ProjectResolveResponse,
    MCPEventBatch,
    EventBatchResponse,
    MCPSessionSnapshotRequest,
    MCPSessionSnapshotResponse,
    MCPInsightsQuery,
    InsightOut,
)
from app.models.health import MCPHealthResponse


class AchillesClient:
    def __init__(self, base_url: str | None = None, api_key: str | None = None) -> None:
        self.base_url = base_url or settings.ACHILLES_BASE_URL.rstrip("/")
        self.api_key = api_key or settings.ACHILLES_API_KEY
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=settings.HTTP_TIMEOUT_SECONDS,
        )

    async def close(self) -> None:
        await self._client.aclose()

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    # --- Health (from core, optional) ---

    async def health(self) -> MCPHealthResponse:
        # If core exposes its own health; if not, this can just be local.
        resp = await self._client.get("/mcp/health", headers=self._headers())
        resp.raise_for_status()
        return MCPHealthResponse.model_validate(resp.json())

    # --- Sessions ---

    async def start_session(self, payload: MCPSessionCreate) -> SessionOut:
        resp = await self._client.post(
            "/mcp/sessions",
            headers=self._headers(),
            json=payload.model_dump(mode="json"),
        )
        resp.raise_for_status()
        return SessionOut.model_validate(resp.json())

    async def end_session(self, session_id: str, payload: MCPSessionUpdate) -> SessionOut:
        resp = await self._client.patch(
            f"/mcp/sessions/{session_id}",
            headers=self._headers(),
            json=payload.model_dump(mode="json"),
        )
        resp.raise_for_status()
        return SessionOut.model_validate(resp.json())

    async def resolve_session(self, payload: MCPSessionResolve) -> MCPSessionResolveResponse:
        resp = await self._client.post(
            "/mcp/sessions/resolve",
            headers=self._headers(),
            json=payload.model_dump(mode="json"),
        )
        resp.raise_for_status()
        return MCPSessionResolveResponse.model_validate(resp.json())

    # --- Projects ---

    async def resolve_project(self, payload: MCPProjectResolve) -> ProjectResolveResponse:
        resp = await self._client.post(
            "/projects/resolve",
            headers=self._headers(),
            json=payload.model_dump(mode="json"),
        )
        resp.raise_for_status()
        return ProjectResolveResponse.model_validate(resp.json())

    # --- Signals ---

    async def send_signals_batch(self, payload: MCPEventBatch) -> EventBatchResponse:
        resp = await self._client.post(
            "/signals/events/batch",
            headers=self._headers(),
            json=payload.model_dump(mode="json"),
        )
        resp.raise_for_status()
        return EventBatchResponse.model_validate(resp.json())

    # --- Snapshots ---

    async def snapshot_session_state(
        self, payload: MCPSessionSnapshotRequest
    ) -> MCPSessionSnapshotResponse:
        resp = await self._client.post(
            "/state/session",
            headers=self._headers(),
            json=payload.model_dump(mode="json"),
        )
        resp.raise_for_status()
        return MCPSessionSnapshotResponse.model_validate(resp.json())

    # --- Insights ---

    async def get_insights(self, payload: MCPInsightsQuery) -> List[InsightOut]:
        resp = await self._client.post(
            "/signals/insights",
            headers=self._headers(),
            json=payload.model_dump(mode="json"),
        )
        resp.raise_for_status()
        data = resp.json()
        return [InsightOut.model_validate(item) for item in data]
```

> If core doesn’t expose `/mcp/*` endpoints itself, just swap the paths to `/sessions`, `/signals/events/batch`, etc. The gateway service doesn’t care; it just mediates.

---

## 6. FastAPI App (`app/main.py`)

```python
# app/main.py

from __future__ import annotations

import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routes import mcp as mcp_router

START_TIME = time.time()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Achilles MCP Gateway",
        version=settings.SERVICE_VERSION,
        openapi_url="/openapi.json",
        docs_url="/docs",
    )

    # CORS if needed for browser-based agents
    app.add_middleware(
      CORSMiddleware,
      allow_origins=["*"],
      allow_credentials=True,
      allow_methods=["*"],
      allow_headers=["*"],
    )

    # Register MCP routes under the same versioned prefix Cursor expects
    app.include_router(
        mcp_router.router,
        prefix="/api/achilles/v1/mcp",
        tags=["mcp"],
    )

    return app


app = create_app()
```

Run it:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

Then in Cursor MCP config, you set:

* `baseUrl: http://localhost:8080`
* Tool `pathTemplate`s as we defined earlier (e.g. `/api/achilles/v1/mcp/sessions`).

---

## 7. MCP Router (`app/routes/mcp.py`)

This router is thin: validate, then call `AchillesClient`.

```python
# app/routes/mcp.py

from __future__ import annotations

import time
from typing import List

from fastapi import APIRouter, Depends, Path

from app.models.health import MCPHealthResponse
from app.models.mcp import (
    MCPSessionCreate,
    MCPSessionUpdate,
    MCPSessionResolve,
    SessionOut,
    MCPSessionResolveResponse,
    MCPProjectResolve,
    ProjectResolveResponse,
    MCPEventBatch,
    EventBatchResponse,
    MCPSessionSnapshotRequest,
    MCPSessionSnapshotResponse,
    MCPInsightsQuery,
    InsightOut,
)
from app.clients.achilles import AchillesClient

router = APIRouter()


async def get_achilles_client() -> AchillesClient:
    # In prod you may want a global AsyncClient with lifespan startup/shutdown
    client = AchillesClient()
    try:
        yield client
    finally:
        await client.close()


@router.get("/health", response_model=MCPHealthResponse)
async def mcp_health() -> MCPHealthResponse:
    # This is the MCP gateway's own health, not necessarily core's.
    uptime_seconds = time.time() - ps_start_time()
    return MCPHealthResponse(
        status="ok",
        uptime_seconds=uptime_seconds,
        accepting_signals=True,
        last_ingest_error_at=None,
    )


def ps_start_time() -> float:
    # You can wire this to a more robust metric; for now, simple process time.
    return 0.0


# --- Session lifecycle ---


@router.post("/sessions", response_model=SessionOut)
async def mcp_start_session(
    payload: MCPSessionCreate,
    client: AchillesClient = Depends(get_achilles_client),
) -> SessionOut:
    return await client.start_session(payload)


@router.patch("/sessions/{session_id}", response_model=SessionOut)
async def mcp_end_session(
    session_id: str = Path(..., description="Achilles session UUID"),
    payload: MCPSessionUpdate = ...,
    client: AchillesClient = Depends(get_achilles_client),
) -> SessionOut:
    return await client.end_session(session_id=session_id, payload=payload)


@router.post("/sessions/resolve", response_model=MCPSessionResolveResponse)
async def mcp_resolve_session(
    payload: MCPSessionResolve,
    client: AchillesClient = Depends(get_achilles_client),
) -> MCPSessionResolveResponse:
    return await client.resolve_session(payload)


# --- Project resolution ---


@router.post("/projects/resolve", response_model=ProjectResolveResponse)
async def mcp_resolve_project(
    payload: MCPProjectResolve,
    client: AchillesClient = Depends(get_achilles_client),
) -> ProjectResolveResponse:
    return await client.resolve_project(payload)


# --- Signals batch ---


@router.post("/signals/events/batch", response_model=EventBatchResponse)
async def mcp_send_signals_batch(
    payload: MCPEventBatch,
    client: AchillesClient = Depends(get_achilles_client),
) -> EventBatchResponse:
    return await client.send_signals_batch(payload)


# --- Session snapshots ---


@router.post("/state/session", response_model=MCPSessionSnapshotResponse)
async def mcp_snapshot_session_state(
    payload: MCPSessionSnapshotRequest,
    client: AchillesClient = Depends(get_achilles_client),
) -> MCPSessionSnapshotResponse:
    return await client.snapshot_session_state(payload)


# --- Insights ---


@router.post("/signals/insights", response_model=List[InsightOut])
async def mcp_get_insights(
    payload: MCPInsightsQuery,
    client: AchillesClient = Depends(get_achilles_client),
) -> List[InsightOut]:
    return await client.get_insights(payload)
```

So from Cursor’s perspective:

* It hits `http://mcp-gateway:8080/api/achilles/v1/mcp/...`.
* That hits this router.
* Router calls `AchillesClient`, which calls **Achilles core** at `ACHILLES_BASE_URL`.

---

## 8. Containerization (Sketch)

`Dockerfile`:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1

COPY pyproject.toml ./
RUN pip install --no-cache-dir uvicorn fastapi httpx pydantic-settings

COPY app ./app

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
```

`docker-compose.yml` (as a sidecar to Achilles core):

```yaml
version: "3.9"
services:
  achilles-core:
    image: your-registry/achilles-core:latest
    ports:
      - "8000:8000"

  achilles-mcp-gateway:
    build: .
    environment:
      ACHILLES_BASE_URL: "http://achilles-core:8000/api/achilles/v1"
      ACHILLES_API_KEY: "changeme"
    ports:
      - "8080:8080"
    depends_on:
      - achilles-core
```


## 9. What’s Easy to Overlook (and you should plan for)

* **Rate limiting** on the MCP gateway to prevent a noisy IDE from hammering core.
* **Back-pressure**: fail fast on gateway if Achilles is down instead of backlogging everything.
* **Structured logging & correlation IDs** so you can trace:

  * MCP request ID → Achilles request ID → DB entries.
* **Schema drift detection** between MCP transport models and Achilles’ internal models (use shared package or OpenAPI-based client generation as a later improvement).
* **Security boundary**: MCP gateway should be the only thing IDEs talk to; Achilles core can stay inside a VPC.

---

If you want, I can follow up with:

* A **`.cursorrules` snippet** telling Cursor agents exactly how to use this MCP service.
* A **unit-test harness** (pytest) that mocks Achilles core and validates the gateway’s behaviour end-to-end.


---

## 2. Pytest Test Harness for the MCP Gateway

Below is a minimal but realistic pytest setup to:

* spin up the FastAPI app in-memory,
* mock Achilles core with `respx`,
* verify that the MCP gateway:

  * exposes health,
  * proxies session start,
  * proxies signal batches correctly.

### 2.1 `pyproject.toml` (test deps)

Make sure your test env has:

```toml
[project]
name = "achilles-mcp-gateway"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
  "fastapi",
  "uvicorn",
  "httpx",
  "pydantic",
  "pydantic-settings"
]

[project.optional-dependencies]
dev = [
  "pytest",
  "pytest-asyncio",
  "respx",
  "anyio"
]
```

Install dev deps:

```bash
pip install -e ".[dev]"
```

---

### 2.2 `tests/conftest.py`

* Provides:

  * `app` fixture (FastAPI app)
  * `client` fixture (httpx AsyncClient against the app)
  * an override for `ACHILLES_BASE_URL` so we can mock calls cleanly.

```python
# tests/conftest.py

from __future__ import annotations

import asyncio
import os
from typing import AsyncGenerator

import pytest
import httpx

from app.main import create_app
from app.config import Settings


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def app():
    # Ensure tests point at a fake Achilles base URL we can mock
    os.environ["ACHILLES_BASE_URL"] = "http://achilles-core.test/api/achilles/v1"
    os.environ.setdefault("ACHILLES_API_KEY", "test-token")
    return create_app()


@pytest.fixture
async def client(app) -> AsyncGenerator[httpx.AsyncClient, None]:
    async with httpx.AsyncClient(app=app, base_url="http://test") as ac:
        yield ac
```

---

### 2.3 `tests/test_health.py`

Basic “service is alive” check.

```python
# tests/test_health.py

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_mcp_health(client: AsyncClient):
    resp = await client.get("/api/achilles/v1/mcp/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "uptime_seconds" in data
    assert "accepting_signals" in data
```

---

### 2.4 `tests/test_mcp_sessions.py`

Test that `POST /mcp/sessions` proxies correctly to Achilles core.

We use `respx` to mock the underlying `httpx.AsyncClient` inside `AchillesClient`.

```python
# tests/test_mcp_sessions.py

from __future__ import annotations

import pytest
import respx
from httpx import AsyncClient, Response


BASE_CORE = "http://achilles-core.test/api/achilles/v1"


@pytest.mark.asyncio
@respx.mock
async def test_mcp_start_session_proxies_to_core(client: AsyncClient):
    # Mock the Achilles core endpoint the gateway will call
    route = respx.post(f"{BASE_CORE}/mcp/sessions").mock(
        return_value=Response(
            status_code=200,
            json={
                "id": "uuid-session",
                "external_session_key": "cursor://proj::ts",
                "user_id": "user@example.com",
                "workspace_id": "cursor://proj",
                "start_time": "2025-11-15T03:12:00Z",
                "end_time": None,
                "status": "active",
                "event_count": 0,
                "agent_activity_score": 0,
                "human_activity_score": 0,
                "error_density": None,
                "milestone_breakdown": None,
                "tags": ["cursor"],
                "config_snapshot": {"ide": "cursor"},
                "created_at": "2025-11-15T03:12:01Z",
                "updated_at": "2025-11-15T03:12:01Z",
            },
        )
    )

    payload = {
        "external_session_key": "cursor://proj::ts",
        "user_id": "user@example.com",
        "workspace_id": "cursor://proj",
        "project_id": "uuid-project",
        "start_time": "2025-11-15T03:12:00Z",
        "tags": ["cursor"],
        "config_snapshot": {"ide": "cursor", "llm": "gpt-5.1"},
    }

    resp = await client.post("/api/achilles/v1/mcp/sessions", json=payload)
    assert resp.status_code == 200

    # Ensure we hit the mocked core endpoint exactly once
    assert route.called
    core_request = route.calls[0].request
    assert core_request.headers["Authorization"].startswith("Bearer ")
    assert core_request.json()["external_session_key"] == payload["external_session_key"]

    data = resp.json()
    assert data["id"] == "uuid-session"
    assert data["status"] == "active"
    assert data["user_id"] == "user@example.com"
```

---

### 2.5 `tests/test_mcp_signals.py`

Test that `POST /mcp/signals/events/batch`:

* forwards the batch to Achilles core,
* returns the batch response transparently.

```python
# tests/test_mcp_signals.py

from __future__ import annotations

import pytest
import respx
from httpx import AsyncClient, Response

BASE_CORE = "http://achilles-core.test/api/achilles/v1"


@pytest.mark.asyncio
@respx.mock
async def test_mcp_send_signals_batch_proxies_to_core(client: AsyncClient):
    # Mock the core signals endpoint
    route = respx.post(f"{BASE_CORE}/signals/events/batch").mock(
        return_value=Response(
            status_code=200,
            json={
                "results": [
                    {"index": 0, "id": "evt-1", "status": "ok"},
                    {"index": 1, "id": "evt-2", "status": "ok"}
                ],
                "failed": []
            }
        )
    )

    payload = {
        "events": [
            {
                "session_id": "uuid-session",
                "event_type": "edit",
                "source_type": "human",
                "source_name": "cursor",
                "file_path": "src/app/page.tsx",
                "project_root": "/Users/al/dev/project-x",
                "language": "typescript",
                "payload": {"edit_type": "insert", "chars": 12},
                "attribution_source": "mcp_cursor",
                "attribution_confidence": 1.0,
                "client_timestamp": "2025-11-15T03:14:00.000Z"
            },
            {
                "session_id": "uuid-session",
                "event_type": "save",
                "source_type": "human",
                "source_name": "cursor",
                "file_path": "src/app/page.tsx",
                "project_root": "/Users/al/dev/project-x",
                "language": "typescript",
                "attribution_source": "mcp_cursor",
                "client_timestamp": "2025-11-15T03:14:01.000Z"
            }
        ]
    }

    resp = await client.post(
        "/api/achilles/v1/mcp/signals/events/batch",
        json=payload,
    )
    assert resp.status_code == 200

    assert route.called
    core_body = route.calls[0].request.json()
    assert len(core_body["events"]) == 2
    assert core_body["events"][0]["event_type"] == "edit"

    body = resp.json()
    assert body["failed"] == []
    assert len(body["results"]) == 2
    assert body["results"][0]["status"] == "ok"
```

---

### 2.6 `tests/test_mcp_insights.py` (optional but useful)

Check that insights proxy works as expected.

```python
# tests/test_mcp_insights.py

from __future__ import annotations

import pytest
import respx
from httpx import AsyncClient, Response

BASE_CORE = "http://achilles-core.test/api/achilles/v1"


@pytest.mark.asyncio
@respx.mock
async def test_mcp_get_insights(client: AsyncClient):
    route = respx.post(f"{BASE_CORE}/signals/insights").mock(
        return_value=Response(
            status_code=200,
            json=[
                {
                    "id": "ins-1",
                    "session_id": "uuid-session",
                    "agent_id": "cursor-gpt-5.1",
                    "severity": "warning",
                    "category": "agent_regression",
                    "title": "High override rate",
                    "message": "60% of agent edits overridden in last 10 minutes",
                    "payload": {"window_minutes": 10},
                    "created_at": "2025-11-15T03:30:00Z"
                }
            ]
        )
    )

    payload = {
        "session_id": "uuid-session",
        "since": "2025-11-15T03:00:00Z",
        "limit": 50
    }

    resp = await client.post(
        "/api/achilles/v1/mcp/signals/insights",
        json=payload,
    )
    assert resp.status_code == 200

    assert route.called
    data = resp.json()
    assert len(data) == 1
    assert data[0]["severity"] == "warning"
    assert data[0]["category"] == "agent_regression"
```

---

### 2.7 Running Tests

From the repo root:

```bash
pytest -q
```




