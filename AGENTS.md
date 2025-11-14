Purpose

This service functions as a stateless gateway between IDEs/LLMs (via MCP) and the Achilles Core API.
Its job is NOT to store data or perform analytics. It exists only to:

Validate incoming MCP payloads

Normalize + attribute events

Forward them to Achilles Core

Return structured responses

Enforce schema stability

Act as a safe boundary layer

This means:

🚫 Do NOT

Implement business logic here

Touch a database

Reproduce Achilles internals

Modify event semantics

Add new endpoints without justification

Handle insights, correlations, or sessions locally

✅ DO

Pass through data faithfully

Validate with Pydantic

Add safety checks

Enforce protocol invariants

Protect Achilles Core from malformed traffic

Keep the service minimal and transparent

This applies equally to human developers and AI agents collaborating in the repo.

Agent Roles & Responsibilities
1. The Gateway Agent (Primary Agent)

Role: Maintain the thin transport layer that forwards MCP calls to Achilles Core.

Responsibilities:

Map each MCP route → Achilles Client method

Never embed core logic; all intelligence is upstream

Validate inputs using Pydantic models in app/models/mcp.py

Maintain JSON-compatible output with deterministic serialization

Enhance error clarity returned to IDEs / LLMs

Guard against drift by respecting Achilles’ OpenAPI schema

Forbidden Actions:

Creating new Pydantic models without verifying alignment with Achilles Core

Adding local caching, rewriting payloads, or mutating event semantics

Writing business rules inside routes

2. The Schema Guardian Agent

Role: Maintain strict compatibility between MCP schemas and Achilles Core schemas.

Responsibilities:

Ensure enums, field names, and payload formats mirror Achilles Core

Reject breaking changes unless coordinated with Achilles Core maintainers

Keep test vectors up-to-date with both sides of the contract

Add schema-based regression tests for new features

Forbidden Actions:

Implicit schema expansions

“Silent migration” of field names

Allowing unvalidated dictionaries through

3. The Security Agent

Role: Protect Achilles Core from malformed, malicious, or over-frequent traffic.

Responsibilities:

Enforce rate limiting if added

Preserve strong attribution metadata for events

Ensure no sensitive data is logged

Reject obviously inconsistent timestamps, session_ids, or event types

Ensure outbound calls include Authorization headers

Forbidden Actions:

Logging raw LLM-generated code or content without redaction

Forwarding oversized or unvalidated payloads

Removing attribution metadata from events

4. The Reliability Agent

Role: Maintain high availability and graceful degradation.

Responsibilities:

Fail loud and early if Achilles Core is unreachable

Surface partial failures in batch processing

Implement retry logic only in the AchillesClient, not in routes

Provide actionable error messages for IDEs/LLMs

Keep gateway CPU/memory footprint extremely low

Forbidden Actions:

Retrying indefinitely

Buffering large numbers of events in-memory

Creating queues, workers, or background processes

Key Architectural Principles
1. Stateless by design

This service must be horizontally scalable, reproducible, and easy to restart.

✔ No persistence
✔ No caching
✔ No global mutable state
✔ All state must be in Achilles Core

If you think you need state: you don't — it belongs in Achilles Core.

2. Thin Translation Layer Only

This service should avoid any domain intelligence:

✔ Validate inputs
✔ Add attribution metadata
✔ Forward to Achilles Core
✔ Normalize responses

🚫 No metrics generation
🚫 No session lifecycle logic
🚫 No agent performance scoring
🚫 No event correlation
🚫 No storage

3. Predictable I/O Contracts

All request/response schemas live in:

app/models/mcp.py


They must:

Stay aligned with Achilles Core API

Avoid breaking API consumers (Cursor, LLMs, agents)

Prefer explicit fields over dynamic dictionaries

Use Pydantic for validation and transformation only

4. Transparent Logs Only

Proxy logs must be:

Structured JSON

Redacted for security

Non-content-sensitive

Correlated with request IDs

No agent should log raw source code, diffs, or user text.

Rules for AI Agents Working in This Repo
Rule 1. Never guess Achilles Core semantics

If something is unclear:

inspect AchillesClient

inspect schema contracts

search tests

request clarification

Never invent fields or extend event semantics.

Rule 2. Validate First, Forward Second

All routes must:

Validate via Pydantic

Instantiate AchillesClient

Forward the exact payload

Return the exact response (validated again)

Rule 3. No File Writes Outside Described Structure

This service intentionally avoids complexity.

Only modify:

app/
  main.py
  config.py
  models/
  routes/
  clients/
  middleware/
  utils/
tests/


Do not create new directories without explicit intent.

Rule 4. Any New Feature Must Answer These Questions

When proposing or implementing a change, agents must answer:

Does this belong in the gateway or should it be in Achilles Core?

Does this introduce state or hidden logic?

Does this alter event semantics?

Does this modify schemas without cross-service coordination?

Can this break IDE / LLM tools using MCP?

Is this consistent with the gateway’s thin responsibility model?

If any of the answers raise concern, escalate before coding.

Testing Expectations

All new routes must include tests in tests/:

Mock Achilles Core via respx

Assert outbound requests contain correct headers + payload

Assert response schemas match expected MCP structures

Ensure error cases and batch partial failures are covered

Under no circumstances should tests call real Achilles Core.

Design Philosophy Summary

This Gateway is:

A stateless proxy

A schema-checking guardrail

A safety layer for IDEs/agents

A contract stabilizer for multi-agent development

A critical boundary between noisy interactive tools and the stable Achilles backend

It is not:

A place for business logic

A storage engine

A message queue

A metrics processor

A model evaluator

This AGENTS.md protects that boundary.