"""Puerto de Checkpointer para memoria conversacional de LangGraph."""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class CheckpointerPort(Protocol):
    """Contrato mínimo esperado por ChatbotOrchestrator y los controladores."""

    def delete_thread(self, thread_id: str) -> None:
        ...
