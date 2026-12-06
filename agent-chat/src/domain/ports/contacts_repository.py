"""Puerto (Hexagonal Architecture) para el repositorio de contactos."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict, List, Optional


class ContactsRepositoryPort(ABC):
    """Define las operaciones de persistencia de contactos independientes del motor de BD."""

    @abstractmethod
    def upsert_contact(self, phone_number: str, profile_name: str = "Desconocido") -> None:
        pass

    @abstractmethod
    def update_bot_status(self, phone_number: str, status: str) -> None:
        pass

    @abstractmethod
    def update_terms_accepted(self, phone_number: str, accepted: bool) -> None:
        pass

    @abstractmethod
    def reset_terms(self, phone_number: str) -> None:
        pass

    @abstractmethod
    def get_contact(self, phone_number: str) -> Optional[Dict]:
        pass

    @abstractmethod
    def get_all_contacts(self) -> List[Dict]:
        pass
