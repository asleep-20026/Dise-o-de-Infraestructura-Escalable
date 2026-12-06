from typing import Annotated, Sequence, TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    messages: Annotated[Sequence[BaseMessage], add_messages]
    rejected: bool
    request_handoff: bool
    violence_count: int
    prompt_injection_count: int
    evasion_count: int
    repetitive_count: int
    trace_id: str
    thread_id: str
    react_steps: int
    tool_calls_count: int
    tool_errors_count: int
    hallucination_detected: bool
