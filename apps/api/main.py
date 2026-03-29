"""
FastAPI application entrypoint.

Mounts CORS middleware and API routes. Keep this file thin;
all logic lives in routes/ and agents/.

Startup sequence (lifespan):
  1. Initialise SQLite database (create tables if absent).
  2. Configure LangSmith tracing if LANGSMITH_API_KEY + LANGSMITH_TRACING are set.
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.api.config import Settings, get_settings
from apps.api.db import init_db
from apps.api.routes.chat import router as chat_router
from apps.api.routes.conversations import router as conversations_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

settings = get_settings()


def _configure_langsmith(s: Settings) -> None:
    """
    Enable LangSmith tracing by setting the required environment variables.

    This is a no-op when ``langsmith_api_key`` is empty or ``langsmith_tracing``
    is False, so the app starts cleanly without any LangSmith credentials.
    """
    if s.langsmith_api_key and s.langsmith_tracing:
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGCHAIN_API_KEY"] = s.langsmith_api_key
        os.environ["LANGCHAIN_PROJECT"] = s.langsmith_project
        logging.getLogger(__name__).info(
            "LangSmith tracing enabled (project: %s)", s.langsmith_project
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db(settings.db_path)
    _configure_langsmith(settings)
    yield


app = FastAPI(
    title="Agentic Chat API",
    description="Chat API backed by a LangGraph supervisor agent",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.cors_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(conversations_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "model": settings.ollama_model}
