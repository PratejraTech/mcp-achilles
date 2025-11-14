"""FastAPI application entrypoint for the Achilles MCP Gateway."""

from __future__ import annotations

import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routes import mcp as mcp_router

START_TIME = time.time()


def create_app() -> FastAPI:
    """Instantiate and configure the FastAPI application."""

    app = FastAPI(
        title="Achilles MCP Gateway",
        version=settings.SERVICE_VERSION,
        docs_url="/docs",
        openapi_url="/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(
        mcp_router.router,
        prefix="/api/achilles/v1/mcp",
        tags=["mcp"],
    )

    return app


app = create_app()

