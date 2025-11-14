from __future__ import annotations

import asyncio
import os
from typing import AsyncGenerator

import httpx
import pytest
import pytest_asyncio

# Ensure environment variables are set before importing app modules that read them.
os.environ.setdefault("ACHILLES_BASE_URL", "http://achilles-core.test/api/achilles/v1")
os.environ.setdefault("ACHILLES_API_KEY", "test-token")

from app.main import create_app  # noqa: E402


@pytest.fixture(scope="session")
def event_loop() -> asyncio.AbstractEventLoop:
    """Provide a dedicated event loop for pytest-asyncio."""

    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
def app():
    """Instantiate the FastAPI application once per test session."""

    return create_app()


@pytest_asyncio.fixture
async def client(app) -> AsyncGenerator[httpx.AsyncClient, None]:
    """Async HTTPX client bound to the FastAPI ASGI app."""

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client

