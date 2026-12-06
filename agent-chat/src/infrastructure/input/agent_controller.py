"""Controlador REST del Agente (chat JSON, schemas de tools, health y KPIs en tiempo real)."""
from __future__ import annotations

import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from src.application.services.chatbot_orchestrator import ChatbotOrchestrator
from src.application.tools.serverless_tools import get_tools_openapi_documentation
from src.infrastructure.observability.telemetry import get_metrics_registry
from src.infrastructure.output.persistence_factory import PersistenceFactory
from src.infrastructure.output.serverless_client import get_serverless_client
from src.providers.config import get_settings

router = APIRouter(tags=["Agentic Serverless & Observability"])

_orchestrator: Optional[ChatbotOrchestrator] = None


def get_orchestrator() -> ChatbotOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = ChatbotOrchestrator()
    return _orchestrator


def set_orchestrator_for_tests(orchestrator: Optional[ChatbotOrchestrator]) -> None:
    global _orchestrator
    _orchestrator = orchestrator


def verify_api_key(x_api_key: Optional[str] = Header(default=None)):
    configured = get_settings().api_access_key
    if configured and x_api_key != configured:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


class AgentChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    thread_id: Optional[str] = Field(default=None, description="ID de sesión/teléfono para memoria persistente.")


@router.get("/health")
def health_check():
    client = get_serverless_client()
    settings = get_settings()
    return {
        "status": "ok",
        "service": "khronos-agent-orchestrator",
        "serverless_mode": client.mode,
        "serverless_configured": bool(settings.azure_functions_base_url),
        "persistence_provider": PersistenceFactory(settings).resolve_provider(),
    }


@router.post("/api/agent/chat", dependencies=[Depends(verify_api_key)])
async def agent_chat(request: Request, body: AgentChatRequest):
    trace_id = getattr(request.state, "trace_id", str(uuid.uuid4()))
    thread_id = body.thread_id or f"api-{uuid.uuid4().hex[:10]}"
    result = await get_orchestrator().ainvoke_with_metadata(
        body.message, thread_id=thread_id, trace_id=trace_id
    )
    return result


@router.get("/api/agent/tools-schema")
def tools_schema():
    return get_tools_openapi_documentation()


@router.get("/api/metrics", dependencies=[Depends(verify_api_key)])
def metrics_dashboard():
    return get_metrics_registry().snapshot()
