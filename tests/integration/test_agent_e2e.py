"""Pruebas de integración E2E del grafo LangGraph + pruebas opcionales contra Azure Functions en vivo."""
from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List
import httpx
import pytest
from langchain_core.messages import AIMessage, BaseMessage

os.environ["ENVIRONMENT"] = "test"
os.environ["SERVERLESS_MODE"] = "local_fallback"
os.environ["USE_INMEMORY_STORAGE"] = "true"
os.environ["USE_MEMORY_CHECKPOINTER"] = "true"

AGENT_DIR = Path(__file__).resolve().parents[2] / "agent-chat"
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from fastapi.testclient import TestClient
from main import app
from src.application.services.chatbot_orchestrator import ChatbotOrchestrator
from src.infrastructure.input.agent_controller import set_orchestrator_for_tests
from src.infrastructure.observability.telemetry import get_metrics_registry
from src.infrastructure.output.serverless_client import ServerlessToolsClient, reset_serverless_client


class _ScriptedAgentLLM:
    """LLM determinista capaz de simular tool-calling ReAct completo sobre LangGraph."""

    def __init__(self):
        self.turn = 0

    def bind_tools(self, _tools):
        return self

    def invoke(self, messages: List[BaseMessage]) -> AIMessage:
        last = messages[-1]
        # Paso 1: Si el último mensaje es HumanMessage, llamar check_inventory
        if last.type == "human":
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_cat_1",
                        "name": "check_inventory",
                        "args": {"query": "corazon"},
                    }
                ],
                usage_metadata={"input_tokens": 120, "output_tokens": 25, "total_tokens": 145},
            )
        # Paso 2: Si llegó ToolMessage de inventario, calcular cotización en Surco
        if last.type == "tool" and getattr(last, "name", "") == "check_inventory":
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_quote_1",
                        "name": "calculate_shipping_quote",
                        "args": {"product_id": "PROD-003", "district": "Surco", "quantity": 1},
                    }
                ],
                usage_metadata={"input_tokens": 180, "output_tokens": 30, "total_tokens": 210},
            )
        # Paso 3: Emitir respuesta final con datos reales devueltos por la tool
        return AIMessage(
            content=(
                "La Taza Mágica 11 oz Asa Corazón (PROD-003) cuesta S/. 14.50 + envío a Surco S/. 10.00 = "
                "Total S/. 24.50 (adelanto 50%: S/. 12.25)."
            ),
            usage_metadata={"input_tokens": 220, "output_tokens": 45, "total_tokens": 265},
        )


class _ScriptedSmallLLM:
    def invoke(self, messages: List[BaseMessage]) -> AIMessage:
        text = str(messages[0].content)
        if "clasificador de intenciones" in text:
            return AIMessage(content="NORMAL", usage_metadata={"input_tokens": 60, "output_tokens": 2, "total_tokens": 62})
        return AIMessage(content="SEGURO", usage_metadata={"input_tokens": 80, "output_tokens": 2, "total_tokens": 82})


@pytest.mark.asyncio
async def test_e2e_langgraph_react_flow_and_rest_api():
    get_metrics_registry().reset()
    reset_serverless_client(
        ServerlessToolsClient(
            settings=type(
                "S",
                (),
                {
                    "serverless_mode": "local_fallback",
                    "azure_functions_base_url": "",
                    "azure_functions_key": "",
                    "tool_cache_ttl_seconds": 120,
                },
            )()
        )
    )
    orch = ChatbotOrchestrator(
        llm=_ScriptedAgentLLM(),
        small_llm=_ScriptedSmallLLM(),
        use_memory_saver=True,
    )
    set_orchestrator_for_tests(orch)

    client = TestClient(app)
    resp = client.post(
        "/api/agent/chat",
        json={"message": "Quiero cotizar la taza mágica asa corazón a Surco", "thread_id": "test-e2e-1"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["tool_calls"] == 2
    assert body["steps"] == 3
    assert body["hallucination_detected"] is False
    assert "24.50" in body["response"]

    metrics_resp = client.get("/api/metrics")
    assert metrics_resp.status_code == 200
    m = metrics_resp.json()
    assert m["kpis"]["task_success_rate"] == 1.0
    assert m["kpis"]["tool_call_success_rate"] == 1.0
    assert m["counters"]["tasks_total"] == 1

    schema_resp = client.get("/api/agent/tools-schema")
    assert schema_resp.status_code == 200
    assert schema_resp.json()["tools_count"] == 5


@pytest.mark.live_azure
def test_live_azure_functions_tools_and_durable_workflow():
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    base_url = os.getenv("AZURE_FUNCTIONS_BASE_URL", "").rstrip("/")
    func_key = os.getenv("AZURE_FUNCTIONS_KEY", "")
    if not base_url or not func_key:
        pytest.skip("AZURE_FUNCTIONS_BASE_URL / AZURE_FUNCTIONS_KEY no configurados")

    headers = {"x-functions-key": func_key, "Content-Type": "application/json"}
    with httpx.Client(timeout=30.0) as http:
        h = http.get(f"{base_url}/api/health")
        assert h.status_code == 200

        seed = http.post(f"{base_url}/api/tools/seed", headers=headers, json={"overwrite": False})
        assert seed.status_code == 200

        cat = http.post(f"{base_url}/api/tools/catalog", headers=headers, json={"query": "corazon"})
        assert cat.status_code == 200 and cat.json()["ok"] is True

        quote = http.post(
            f"{base_url}/api/tools/quote",
            headers=headers,
            json={"product_id": "PROD-003", "district": "Surco", "quantity": 1},
        )
        assert quote.status_code == 200
        assert quote.json()["pricing"]["total_pen"] == 24.50

        idem = f"live-test-{uuid.uuid4().hex[:8]}"
        order_payload = {
            "customer_phone": "51999000111",
            "product_id": "PROD-003",
            "quantity": 1,
            "district": "Surco",
            "address": "Av. Benavides 1500",
            "idempotency_key": idem,
        }
        o1 = http.post(f"{base_url}/api/tools/orders", headers=headers, json=order_payload)
        o2 = http.post(f"{base_url}/api/tools/orders", headers=headers, json=order_payload)
        assert o1.status_code == 201 and o1.json()["idempotent_replay"] is False
        assert o2.status_code == 201 and o2.json()["idempotent_replay"] is True
        order_id = o1.json()["order"]["order_id"]

        wf = http.post(
            f"{base_url}/api/workflows/order-fulfillment",
            headers=headers,
            json={"order_id": order_id, "payment_reference": "YAPE-LIVE-TEST"},
        )
        assert wf.status_code in (200, 202)
        instance_id = wf.json()["instance_id"]

        import time
        final_status = None
        for _ in range(30):
            st = http.get(f"{base_url}/api/workflows/order-fulfillment/{instance_id}", headers=headers)
            if st.status_code == 200 and st.json().get("runtime_status") in ("Completed", "Failed", "Terminated"):
                final_status = st.json()
                break
            time.sleep(2)

        assert final_status is not None
        assert final_status["runtime_status"] == "Completed"
        assert final_status["output"]["status"] == "CONFIRMED"


@pytest.mark.live_azure
@pytest.mark.asyncio
async def test_live_azure_cosmos_persistence_and_memory():
    from dotenv import load_dotenv
    from src.infrastructure.output.persistence_factory import PersistenceFactory
    from src.providers.config import Settings

    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    endpoint = os.getenv("AZURE_COSMOS_ENDPOINT", "")
    key = os.getenv("AZURE_COSMOS_KEY", "")
    if not endpoint or not key:
        pytest.skip("AZURE_COSMOS_ENDPOINT / AZURE_COSMOS_KEY no configurados")

    settings = Settings(
        environment="production",
        use_memory_checkpointer=False,
        persistence_provider="azure_cosmos",
        azure_cosmos_endpoint=endpoint,
        azure_cosmos_key=key,
        azure_cosmos_database=os.getenv("AZURE_COSMOS_DATABASE", "khronos-db"),
        azure_cosmos_container_memory=os.getenv("AZURE_COSMOS_CONTAINER_MEMORY", "TazasChatHistory"),
        azure_cosmos_container_contacts=os.getenv("AZURE_COSMOS_CONTAINER_CONTACTS", "TazasContacts"),
    )
    factory = PersistenceFactory(settings)
    assert factory.resolve_provider() == "azure_cosmos"

    # 1. Validar ContactsRepositoryPort en Cosmos DB real
    contacts_repo = factory.get_contacts_repository()
    test_phone = f"51999{uuid.uuid4().hex[:6]}"
    contacts_repo.upsert_contact(test_phone, "Cliente Cosmos Test")
    c = contacts_repo.get_contact(test_phone)
    assert c is not None and c["profile_name"] == "Cliente Cosmos Test"
    contacts_repo.update_terms_accepted(test_phone, True)
    contacts_repo.update_bot_status(test_phone, "human_handoff")
    assert contacts_repo.get_contact(test_phone)["bot_status"] == "human_handoff"
    contacts_repo.reset_terms(test_phone)
    assert "terms_accepted" not in contacts_repo.get_contact(test_phone)
    contacts_repo.delete_contact(test_phone)

    # 2. Validar Checkpointer LangGraph en Cosmos DB real entre 2 instancias distintas
    os.environ["COSMOSDB_ENDPOINT"] = endpoint
    os.environ["COSMOSDB_KEY"] = key
    saver = factory.get_checkpointer(force_memory=False)
    thread_id = f"cosmos-thread-{uuid.uuid4().hex[:8]}"

    orch1 = ChatbotOrchestrator(
        llm=_ScriptedAgentLLM(),
        small_llm=_ScriptedSmallLLM(),
        checkpointer=saver,
    )
    out = await orch1.ainvoke_with_metadata("Quiero taza corazón para Surco", thread_id=thread_id)
    assert "24.50" in out["response"]

    # Nueva instancia limpia del orquestador lee el estado persistido en Cosmos DB
    orch2 = ChatbotOrchestrator(
        llm=_ScriptedAgentLLM(),
        small_llm=_ScriptedSmallLLM(),
        checkpointer=factory.get_checkpointer(force_memory=False),
    )
    state = orch2.app.get_state({"configurable": {"thread_id": thread_id}})
    assert state and len(state.values.get("messages", [])) >= 4

    saver.delete_thread(thread_id)
    cleared = orch2.app.get_state({"configurable": {"thread_id": thread_id}})
    assert not cleared.values

