Perfect, this is enough to lock the PRD into the actual API surface.

I’ll treat:

* **Base URL**: `/api/achilles/v1`
* **Areas**: as *namespaces* that group related resources
* **Pydantic/ORM models you gave** as the **canonical internal models**

The PRD below is now **endpoint-aware** and describes exactly how the Integration MCP will use `/sessions/*`, `/signals/*`, `/agents/*`, `/errors/*`, `/state/*`, `/projects/*`, and `/mcp/*`.

---

# Achilles Integration MCP – API-Aware Product Requirements Document

## 1. Integration Model

**Base URL**:
`/api/achilles/v1`

**Areas relevant to the Integration MCP:**

| Area      | Prefix        | Role for MCP                                                                             |
| --------- | ------------- | ---------------------------------------------------------------------------------------- |
| Sessions  | `/sessions/*` | Create/update/lifecycle sessions tied to IDE workspaces                                  |
| Signals   | `/signals/*`  | Primary ingestion path for **Event** objects (fine-grained dev events)                   |
| Agents    | `/agents/*`   | Read/write or hint **AgentPerformance**, agent metadata                                  |
| Errors    | `/errors/*`   | (Future) Fetch error clusters, breakage details, maybe push hints                        |
| Snapshots | `/state/*`    | (Optional) Read/write captures of current state/config/env                               |
| Projects  | `/projects/*` | Map workspaces/repositories → Achilles project IDs                                       |
| MCP       | `/mcp/*`      | Handshake, health, registration, and MCP-specific batch ingestion and config negotiation |

**Core design choice**:

> For MCP integrations (Cursor, CLI agents, CI adapters), **writes should go through `/mcp/*` where possible**, with `/signals/*` used as the canonical path for events. In practice, we’ll define `/mcp/*` as “friendly” MCP endpoints that just wrap or internally forward to the core areas.

---

## 2. Resource ↔ Endpoint Mapping

### 2.1 Core Models

* `Session` → `/sessions/*`
* `Event` → `/signals/*`
* `Insight` → (read) `/signals/insights/*` or `/state/insights/*` (we’ll propose a concrete path)
* `AgentPerformance` → `/agents/performance/*`
* `ErrorCluster` → `/errors/clusters/*`
* `EventCorrelation` → `/errors/correlations/*`

**Important implementation detail**:
The Pydantic models you showed (e.g. `Event`, `Session`) are **full internal representations**. HTTP **create/update** contracts should be separate:

* `SessionCreate`, `SessionUpdate`
* `EventIngest` / `EventBatchIngest`
* `AgentPerformanceCreate` (optional)
* `SnapshotCreate` etc.

The MCP will speak in terms of these create/update DTOs, which are strict subsets of the full models.

---

## 3. Endpoint Specifications for MCP Integration

### 3.1 `/mcp/*` – Integration Control Plane

This is the **primary entrypoint for IDE/LLM-side integrations**. It should feel like:

* A clean, opinionated façade over `/sessions`, `/signals`, `/agents`, etc.
* Versioned with the rest of the API (`/v1`).
* The thing the MCP server client library targets.

#### 3.1.1 MCP Handshake

**Endpoint**:
`POST /api/achilles/v1/mcp/handshake`

**Purpose**:
Bootstrap integration, validate API key, negotiate capabilities, and return server configuration.

**Request (MCPHandshakeRequest)**:

```json
{
  "client_name": "cursor-mcp",
  "client_version": "0.1.0",
  "ide_name": "cursor",
  "ide_version": "0.47.0",
  "workspace_root": "/Users/al/dev/project-x",
  "workspace_id": "cursor://project-x",
  "user_id": "al@example.com",
  "capabilities": {
    "batch_signals": true,
    "offline_queueing": true,
    "local_insights": false
  }
}
```

**Response (MCPHandshakeResponse)**:

```json
{
  "server_name": "achilles-core",
  "server_version": "1.0.0",
  "mcp_session_token": "jwt-or-opaque-token",
  "default_project_id": "9a1b...-uuid",
  "preferred_batch_size": 50,
  "max_payload_bytes": 1048576,
  "features": {
    "accept_client_agent_performance": false,
    "accept_client_correlations": false,
    "insights_available": true
  }
}
```

**MCP responsibilities**:

* Store `mcp_session_token` for subsequent calls (header).
* Keep `default_project_id` as fallback when no explicit project is set.
* Adapt batching (`preferred_batch_size`) to avoid server overload.

---

#### 3.1.2 MCP Health

**Endpoint**:
`GET /api/achilles/v1/mcp/health`

Simply indicates:

* API reachability
* Auth validity (based on headers)
* Readiness for signal ingestion

**Response (MCPHealth)**:

```json
{
  "status": "ok",
  "uptime_seconds": 12432,
  "accepting_signals": true,
  "last_ingest_error_at": null
}
```

MCP will use this for diagnostics surfaced into IDE UX.

---

#### 3.1.3 MCP Session Lifecycle (Friendly Facade)

Instead of having the MCP directly call `/sessions`, we propose:

* `POST /mcp/sessions` → create + bind to project/workspace
* `PATCH /mcp/sessions/{session_id}` → update lifecycle
* `GET /mcp/sessions/resolve` → resolve `external_session_key`

**(a) Create session**

`POST /api/achilles/v1/mcp/sessions`

**Request (MCPCreateSessionRequest)** – essentially a `SessionCreate`:

```json
{
  "external_session_key": "cursor://project-x::2025-11-15T03:12:00Z",
  "user_id": "al@example.com",
  "workspace_id": "cursor://project-x",
  "project_id": "9a1b...-uuid",
  "start_time": "2025-11-15T03:12:00Z",
  "tags": ["cursor", "mcp_cursor", "typescript"],
  "config_snapshot": {
    "ide": "cursor",
    "ide_version": "0.47.0",
    "llm_default": "gpt-5.1",
    "tools_enabled": ["cursor-rag", "test-runner", "git"]
  }
}
```

**Response**:
Full `Session` model (the one you defined), including `id`, `created_at`, etc.

MCP caches the `session_id` and attaches it to all subsequent `Event` payloads.

**(b) Update session**

`PATCH /api/achilles/v1/mcp/sessions/{session_id}`

**Request (MCPSessionUpdateRequest)**:

```json
{
  "status": "completed",
  "end_time": "2025-11-15T05:42:10Z",
  "tags": ["cursor", "typescript", "finished"],
  "config_snapshot": {
    "llm_default": "gpt-5.1-mini"
  }
}
```

Response: updated `Session`.

**(c) Resolve session by external key**

`GET /api/achilles/v1/mcp/sessions/resolve?external_session_key=cursor://project-x::2025-11-15T03:12:00Z`

Response: either full `Session` or 404 pattern.

> **PRD requirement (S-MCP-1)**: MCP must always attempt `resolve` on startup to avoid creating duplicate sessions when IDE restarts.

---

### 3.2 `/signals/*` – Fine-Grained Event Ingestion

**This is where the `Event` model is king.**

We’ll define:

* `POST /signals/events` – single event ingest
* `POST /signals/events/batch` – batch ingest (preferred)
* `GET /signals/events` – query for debugging (less critical to MCP)
* `GET /signals/insights` – fetch insights for a session (for IDE UX)

#### 3.2.1 Single Event Ingest

`POST /api/achilles/v1/signals/events`

**Request (EventIngestRequest)** – write-oriented version of `Event`:

```json
{
  "session_id": "uuid-session",
  "event_type": "agent_action",
  "source_type": "agent",
  "source_name": "cursor",
  "agent_metadata": {
    "model": "gpt-5.1",
    "provider": "openai",
    "tool": "cursor",
    "temperature": 0.2
  },
  "file_path": "src/components/Button.tsx",
  "project_root": "/Users/al/dev/project-x",
  "language": "typescript",
  "payload": {
    "action": "apply_edit",
    "diff_summary": "+12 -3",
    "cursor_hint": "refactor: extracted ButtonGroup"
  },
  "raw_message": null,
  "attribution_source": "mcp_cursor",
  "attribution_confidence": 0.95,
  "client_timestamp": "2025-11-15T03:13:12.123Z",
  "event_hash": "sha256:...",
  "metadata_": {
    "editor_selection": [123, 145],
    "branch": "feature/agent-tracker"
  }
}
```

**Notes:**

* Fields that Achilles owns (`id`, `server_timestamp`, `created_at`) are omitted.
* `metadata` is sent via `metadata_` alias, per your model.

**Response (EventIngestResponse)**:

```json
{
  "id": "uuid-event",
  "server_timestamp": "2025-11-15T03:13:12.456Z",
  "created_at": "2025-11-15T03:13:12.456Z"
}
```

> **PRD requirement (E-API-1)**: MCP must validate enum fields (`event_type`, `source_type`, `attribution_source`) *before* sending; server should still validate and return 400 with a structured error if invalid.

---

#### 3.2.2 Batch Event Ingest (Preferred)

`POST /api/achilles/v1/signals/events/batch`

**Request (EventBatchIngestRequest)**:

```json
{
  "events": [
    {
      "session_id": "uuid-session",
      "event_type": "edit",
      "source_type": "human",
      "source_name": "cursor",
      "file_path": "src/app/page.tsx",
      "project_root": "/Users/al/dev/project-x",
      "language": "typescript",
      "payload": { "edit_type": "insert", "chars": 32 },
      "client_timestamp": "2025-11-15T03:14:00.100Z",
      "attribution_source": "mcp_cursor",
      "attribution_confidence": 1.0
    },
    {
      "session_id": "uuid-session",
      "event_type": "save",
      "source_type": "human",
      "source_name": "cursor",
      "file_path": "src/app/page.tsx",
      "project_root": "/Users/al/dev/project-x",
      "language": "typescript",
      "client_timestamp": "2025-11-15T03:14:00.900Z",
      "attribution_source": "mcp_cursor"
    }
  ]
}
```

**Response (EventBatchIngestResponse)**:

```json
{
  "results": [
    { "index": 0, "id": "uuid-1", "status": "ok" },
    { "index": 1, "id": "uuid-2", "status": "ok" }
  ],
  "failed": []
}
```

**MCP behavior**:

* If some events fail (e.g., invalid `session_id`), MCP:

  * Logs them.
  * Retains them in a retry queue if the error is transient.
  * Drops or flags permanently if the error is “hard” (e.g. schema violation) and surfaces diagnostics.

> **PRD requirement (E-API-2)**: Achilles should never hard-fail the entire batch for one bad event; partial success semantics are critical.

---

#### 3.2.3 Insights Fetch (for IDE UX)

`GET /api/achilles/v1/signals/insights?session_id={uuid}&since={iso8601}`

**Response**: List of full `Insight` objects:

```json
[
  {
    "id": "uuid-insight",
    "session_id": "uuid-session",
    "agent_id": "cursor-gpt-5.1",
    "severity": "warning",
    "category": "agent_regression",
    "title": "High override rate by human",
    "message": "In the last 15 minutes, 60% of agent edits were overridden.",
    "payload": {
      "total_actions": 25,
      "override_count": 15,
      "window_minutes": 15
    },
    "created_at": "2025-11-15T03:30:00Z"
  }
]
```

MCP just pulls these and pushes them to the IDE.

---

### 3.3 `/agents/*` – Agent Performance & Metadata

Target: `AgentPerformance` and related metadata.

#### 3.3.1 Agent Performance Snapshot (optional write)

`POST /api/achilles/v1/agents/performance`

**Request (AgentPerformanceCreate)** – client-sourced snapshot:

```json
{
  "agent_id": "cursor-gpt-5.1",
  "session_id": "uuid-session",
  "total_actions": 40,
  "successful_actions": 32,
  "induced_error_count": 5,
  "override_count": 8,
  "success_rate": 0.8,
  "induced_error_rate": 0.125,
  "override_rate": 0.2,
  "regression_flags": {
    "success_drop": true,
    "error_spike": false
  },
  "metrics_version": "v1"
}
```

**Response**:

```json
{
  "id": "uuid-agent-perf",
  "created_at": "2025-11-15T03:45:00Z"
}
```

**Important**:

* This is **optional and controlled by config** (`accept_client_agent_performance`).
* Achilles may:

  * Treat this as secondary data, or
  * Use it as primary in a special “trusted MCP metrics” mode.

> **PRD requirement (AP-API-1)**: MCP must only send snapshots occasionally (e.g., every N minutes or on session end) to avoid metric spam.

---

### 3.4 `/errors/*` – Error Clusters & Correlations

Mainly **read** for IDE UX in v1; optional write in v2.

#### 3.4.1 Error Clusters for a Session

`GET /api/achilles/v1/errors/clusters?session_id={uuid}`

Response: list of `ErrorCluster` objects as per your schema.

#### 3.4.2 Event Correlations

`GET /api/achilles/v1/errors/correlations?session_id={uuid}`

Response: list of `EventCorrelation` objects as per your schema.

**Optional (v2) – heuristic suggestions from MCP:**

`POST /api/achilles/v1/errors/correlations`

```json
{
  "session_id": "uuid-session",
  "cause_event_id": "uuid-agent-edit",
  "effect_event_id": "uuid-test-fail",
  "correlation_type": "heuristic",
  "confidence": 0.7,
  "time_delta_ms": 2300,
  "file_match": true,
  "metadata_": {
    "heuristic": "temporal-file-match-v1"
  }
}
```

> **PRD requirement (EC-API-1)**: `confidence` must be clamped [0,1]; MCP validates, Achilles enforces.

---

### 3.5 `/state/*` – Snapshots

For capturing “where we are now” in a build or session.

#### 3.5.1 Session State Snapshot

`POST /api/achilles/v1/state/session`

**Request (SessionStateSnapshotCreate)**:

```json
{
  "session_id": "uuid-session",
  "snapshot_type": "workspace_state",
  "payload": {
    "open_files": [
      "src/app/page.tsx",
      "src/components/Button.tsx"
    ],
    "branch": "feature/agent-tracker",
    "staged_changes": true,
    "pending_tests": ["unit", "integration"],
    "ide_layout": "two-pane",
    "llm_context_size": 4096
  }
}
```

MCP can periodically send these (or on key transitions) to enrich Achilles’ analysis of context.

---

### 3.6 `/projects/*` – Project Resolution

MCP needs to map workspace → project_id.

#### 3.6.1 Resolve or Create Project

`POST /api/achilles/v1/projects/resolve`

**Request (ProjectResolveRequest)**:

```json
{
  "workspace_id": "cursor://project-x",
  "workspace_root": "/Users/al/dev/project-x",
  "vcs_remote_url": "git@github.com:al/project-x.git",
  "labels": ["monorepo", "frontend"],
  "create_if_missing": true
}
```

**Response (ProjectResolveResponse)**:

```json
{
  "project_id": "uuid-project",
  "created": false,
  "canonical_name": "project-x",
  "tags": ["monorepo", "frontend"]
}
```

> **PRD requirement (P-API-1)**: MCP must resolve project **before** creating session, and attach `project_id` to the session creation request (directly or via config_snapshot/tags).

---

## 4. MCP Behavior Summary Across Areas

1. **On IDE startup / project open**:

   * `POST /mcp/handshake`
   * `POST /projects/resolve`
   * `POST /mcp/sessions` (or `GET /mcp/sessions/resolve` first)

2. **During dev loop**:

   * Collect local signals from IDE, agents, tests.
   * Buffer them and call `POST /signals/events/batch` on a cadence (or when buffer full).
   * Optionally `POST /state/session` snapshots when big transitions occur.

3. **On errors & tests**:

   * Use `event_type=TEST_RESULT`, `BUILD_OUTPUT`, `IDE_EVENT`, etc.
   * IDE may fetch clusters/correlations for a session: `GET /errors/clusters`, `GET /errors/correlations`.

4. **On session end / break**:

   * `PATCH /mcp/sessions/{session_id}` with `status` and `end_time`.
   * Optionally `POST /agents/performance` with final metrics snapshot.
   * Optionally `POST /state/session` with final state.

5. **From IDE UX**:

   * Periodically call `GET /signals/insights?session_id=...` to surface warnings, regressions, loops.

---

## 5. Things You’ve *Intentionally* Left Open (Good) – and How the MCP Will Cope

1. **Exact HTTP error schema** – PRD assumes:

   * 4xx: client/schema errors, MCP should log and maybe drop or transform.
   * 5xx: server issues, MCP retries.
   * For v1, define a standard error envelope like:

     ```json
     {
       "error_code": "SCHEMA_VIOLATION",
       "message": "...",
       "details": {...}
     }
     ```

2. **Auth**:

   * Assume API key or Bearer token on all calls.
   * MCP will be configured with this and used for handshake and subsequent calls.

3. **Idempotency**:

   * The PRD recommends using `event_hash` or `id` as idempotency keys for events; the server should treat duplicates idempotently when possible.

---

If you’d like, next step I can:

* Turn this PRD into a **typed client interface** (Python) for Achilles (`AchillesAPIClient`) with all these endpoints.
* Draft the **MCP server tool definitions** (JSON schemas) that Cursor MCP will use, wired directly to these endpoints.
* Propose database-level constraints (for deduplication and integrity) on the Achilles side to match this API.
