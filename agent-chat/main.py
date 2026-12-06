import time
import uuid
from collections import defaultdict, deque
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.infrastructure.input.admin_controller import router as admin_router
from src.infrastructure.input.agent_controller import router as agent_router
from src.infrastructure.input.evaluation_controller import router as evaluation_router
from src.infrastructure.input.whatsapp_controller import router as whatsapp_router
from src.infrastructure.observability.telemetry import configure_observability
from src.providers.config import get_settings

settings = get_settings()
configure_observability(settings.applicationinsights_connection_string)

app = FastAPI(
    title="Khronos Agentic Platform (Serverless Tools + Durable Workflows)",
    description="Orquestador ReAct con LangGraph, Guardrails, Tools Serverless en Azure Functions y Observabilidad.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Rate limiting simple por IP (60 req/min en /api/agent/chat)
_rate_buckets: dict[str, deque] = defaultdict(deque)
_RATE_LIMIT_PER_MIN = 60


@app.middleware("http")
async def security_and_trace_middleware(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-Id") or str(uuid.uuid4())
    request.state.trace_id = trace_id

    if request.url.path == "/api/agent/chat":
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        bucket = _rate_buckets[client_ip]
        while bucket and now - bucket[0] > 60.0:
            bucket.popleft()
        if len(bucket) >= _RATE_LIMIT_PER_MIN:
            return JSONResponse(
                status_code=429,
                content={"error": "RATE_LIMIT_EXCEEDED", "trace_id": trace_id},
            )
        bucket.append(now)

    response = await call_next(request)
    response.headers["X-Trace-Id"] = trace_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


app.include_router(agent_router)
app.include_router(whatsapp_router)
app.include_router(admin_router)
app.include_router(evaluation_router)


@app.get("/")
def root():
    return {
        "message": "Khronos Agentic Platform Operativa. Visita /docs, /health o /api/metrics.",
        "version": "2.0.0",
    }
