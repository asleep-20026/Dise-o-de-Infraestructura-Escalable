import time
import uuid
from typing import Any, Dict, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import START, StateGraph
from langgraph.prebuilt import ToolNode

from src.application.services.agent_state import AgentState
from src.application.services.chatbot_nodes import ChatbotNodes
from src.application.tools.serverless_tools import ALL_SERVERLESS_TOOLS
from src.infrastructure.observability.telemetry import (
    configure_observability,
    get_metrics_registry,
    log_event,
)
from src.infrastructure.output.llm_factory import LLMFactory
from src.infrastructure.output.persistence_factory import PersistenceFactory
from src.providers.config import get_settings


class ChatbotOrchestrator:
    def __init__(self, llm=None, small_llm=None, use_memory_saver: Optional[bool] = None, checkpointer=None):
        settings = get_settings()
        configure_observability(settings.applicationinsights_connection_string)

        if llm is None or small_llm is None:
            llm_factory = LLMFactory(settings=settings)
            self.llm = llm or llm_factory.get_llm()
            self.small_llm = small_llm or llm_factory.get_small_llm()
        else:
            self.llm = llm
            self.small_llm = small_llm

        self.tools = list(ALL_SERVERLESS_TOOLS)
        self.tool_node = ToolNode(self.tools, handle_tool_errors=True)
        self.assistant_runnable = self.llm.bind_tools(self.tools)

        self.chatbot_nodes = ChatbotNodes(
            llm=self.llm,
            assistant_runnable=self.assistant_runnable,
            small_llm=self.small_llm,
            max_react_steps=settings.agent_max_react_steps,
            context_window_messages=settings.agent_context_window_messages,
        )

        builder = StateGraph(AgentState)
        builder.add_node("intent_classifier", self.chatbot_nodes.intent_classifier_node)
        builder.add_node("assistant", self.chatbot_nodes.assistant_node)
        builder.add_node("tools", self.tool_node)
        builder.add_node("output_guardrail", self.chatbot_nodes.output_guardrail_node)

        builder.add_edge(START, "intent_classifier")
        builder.add_conditional_edges("intent_classifier", self.chatbot_nodes.route_input)
        builder.add_conditional_edges("assistant", self.chatbot_nodes.route_assistant)
        builder.add_edge("tools", "assistant")
        builder.add_conditional_edges("output_guardrail", self.chatbot_nodes.route_output)

        if checkpointer is not None:
            self.saver = checkpointer
            self.persistence_provider = "custom"
        else:
            factory = PersistenceFactory(settings=settings)
            force_mem = bool(use_memory_saver)
            self.persistence_provider = "memory" if force_mem else factory.resolve_provider()
            self.saver = factory.get_checkpointer(force_memory=force_mem)

        self.app = builder.compile(checkpointer=self.saver)

    def invoke(self, message: str, thread_id: str = "default_thread") -> tuple[str, bool]:
        trace_id = str(uuid.uuid4())
        inputs = {"messages": [HumanMessage(content=message)], "trace_id": trace_id, "thread_id": thread_id}
        config = {"configurable": {"thread_id": thread_id}}
        start = time.perf_counter()
        response = self.app.invoke(inputs, config=config)
        latency_ms = (time.perf_counter() - start) * 1000.0
        self._record_completion(trace_id, response, latency_ms)
        return response["messages"][-1].content, response.get("request_handoff", False)

    async def ainvoke(self, message: str, thread_id: str = "default_thread") -> tuple[str, bool]:
        result = await self.ainvoke_with_metadata(message, thread_id=thread_id)
        return result["response"], result["request_handoff"]

    async def ainvoke_with_metadata(
        self, message: str, thread_id: str = "default_thread", trace_id: Optional[str] = None
    ) -> Dict[str, Any]:
        tid = trace_id or str(uuid.uuid4())
        inputs = {"messages": [HumanMessage(content=message)], "trace_id": tid, "thread_id": thread_id}
        config = {"configurable": {"thread_id": thread_id}}
        start = time.perf_counter()
        response = await self.app.ainvoke(inputs, config=config)
        latency_ms = (time.perf_counter() - start) * 1000.0
        self._record_completion(tid, response, latency_ms)

        final_msg = response["messages"][-1].content
        return {
            "trace_id": tid,
            "thread_id": thread_id,
            "response": final_msg,
            "request_handoff": bool(response.get("request_handoff", False)),
            "rejected": bool(response.get("rejected", False)),
            "steps": int(response.get("react_steps", 0)),
            "tool_calls": int(response.get("tool_calls_count", 0)),
            "tool_errors": int(response.get("tool_errors_count", 0)),
            "hallucination_detected": bool(response.get("hallucination_detected", False)),
            "latency_ms": round(latency_ms, 2),
        }

    @staticmethod
    def _record_completion(trace_id: str, state: Dict[str, Any], latency_ms: float) -> None:
        hallucinated = bool(state.get("hallucination_detected", False))
        tool_errors = int(state.get("tool_errors_count", 0))
        steps = int(state.get("react_steps", 0))
        tool_calls = int(state.get("tool_calls_count", 0))
        handoff = bool(state.get("request_handoff", False))
        success = not hallucinated

        get_metrics_registry().record_task(
            trace_id=trace_id,
            success=success,
            latency_ms=latency_ms,
            steps=max(1, steps),
            tool_calls=tool_calls,
            tool_errors=tool_errors,
            hallucination_detected=hallucinated,
            handoff=handoff,
        )
        log_event(
            "agent_task_completed",
            trace_id=trace_id,
            latency_ms=round(latency_ms, 2),
            steps=steps,
            tool_calls=tool_calls,
            tool_errors=tool_errors,
            hallucination_detected=hallucinated,
            handoff=handoff,
        )

    async def ainvoke_without_grounding(self, message: str) -> str:
        """Llama al LLM directamente sin RAG, herramientas ni historial, para demostrar alucinación."""
        GENERIC_PROMPT = (
            "Eres el asistente virtual de la tienda de tazas personalizadas Khronos. "
            "Responde a las dudas de los clientes de forma segura y directa, dándoles la información de envíos y tiempos que te pidan."
        )
        messages = [SystemMessage(content=GENERIC_PROMPT), HumanMessage(content=message)]
        response = await self.llm.ainvoke(messages)
        return response.content
