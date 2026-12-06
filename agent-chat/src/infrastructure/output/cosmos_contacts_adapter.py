"""Adaptadores Azure Cosmos DB y en memoria implementando ContactsRepositoryPort."""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional

from src.domain.ports.contacts_repository import ContactsRepositoryPort
from src.providers.config import get_settings


class CosmosDBContactsAdapter(ContactsRepositoryPort):
    """Adaptador de salida sobre Azure Cosmos DB (NoSQL API, partition key /phone_number)."""

    def __init__(self, settings=None, container_client: Any = None):
        self.settings = settings or get_settings()
        if container_client is not None:
            self._container = container_client
        else:
            from azure.cosmos import CosmosClient, PartitionKey

            endpoint = self.settings.azure_cosmos_endpoint
            key = self.settings.azure_cosmos_key
            if not endpoint:
                raise ValueError("AZURE_COSMOS_ENDPOINT no está configurado.")
            if key:
                client = CosmosClient(endpoint, key)
            else:
                from azure.identity import DefaultAzureCredential

                client = CosmosClient(endpoint, credential=DefaultAzureCredential())
            db = client.create_database_if_not_exists(id=self.settings.azure_cosmos_database)
            self._container = db.create_container_if_not_exists(
                id=self.settings.azure_cosmos_container_contacts,
                partition_key=PartitionKey(path="/phone_number"),
            )

    def _read_item(self, phone_number: str) -> Optional[Dict[str, Any]]:
        try:
            return dict(self._container.read_item(item=phone_number, partition_key=phone_number))
        except Exception:
            return None

    def upsert_contact(self, phone_number: str, profile_name: str = "Desconocido") -> None:
        current_time = str(int(time.time()))
        existing = self._read_item(phone_number) or {}
        doc = {
            **existing,
            "id": phone_number,
            "phone_number": phone_number,
            "profile_name": profile_name,
            "last_active": current_time,
            "bot_status": existing.get("bot_status", "bot_active"),
        }
        self._container.upsert_item(doc)

    def update_bot_status(self, phone_number: str, status: str) -> None:
        existing = self._read_item(phone_number) or {"id": phone_number, "phone_number": phone_number}
        existing["bot_status"] = status
        self._container.upsert_item(existing)

    def update_terms_accepted(self, phone_number: str, accepted: bool) -> None:
        existing = self._read_item(phone_number) or {
            "id": phone_number,
            "phone_number": phone_number,
            "bot_status": "bot_active",
        }
        existing["terms_accepted"] = bool(accepted)
        self._container.upsert_item(existing)

    def reset_terms(self, phone_number: str) -> None:
        existing = self._read_item(phone_number)
        if existing and "terms_accepted" in existing:
            del existing["terms_accepted"]
            self._container.upsert_item(existing)

    def delete_contact(self, phone_number: str) -> None:
        try:
            self._container.delete_item(item=phone_number, partition_key=phone_number)
        except Exception:
            pass

    def get_contact(self, phone_number: str) -> Optional[Dict]:
        return self._read_item(phone_number)

    def get_all_contacts(self) -> List[Dict]:
        items = list(
            self._container.query_items(
                query="SELECT * FROM c",
                enable_cross_partition_query=True,
            )
        )
        items.sort(key=lambda x: str(x.get("last_active", "0")), reverse=True)
        return items


class InMemoryContactsAdapter(ContactsRepositoryPort):
    """Adaptador en memoria para pruebas unitarias y CI sin infraestructura cloud."""

    def __init__(self):
        self._lock = threading.RLock()
        self._items: Dict[str, Dict[str, Any]] = {}

    def upsert_contact(self, phone_number: str, profile_name: str = "Desconocido") -> None:
        with self._lock:
            existing = self._items.get(phone_number, {})
            self._items[phone_number] = {
                **existing,
                "phone_number": phone_number,
                "profile_name": profile_name,
                "last_active": str(int(time.time())),
                "bot_status": existing.get("bot_status", "bot_active"),
            }

    def update_bot_status(self, phone_number: str, status: str) -> None:
        with self._lock:
            item = self._items.setdefault(phone_number, {"phone_number": phone_number})
            item["bot_status"] = status

    def update_terms_accepted(self, phone_number: str, accepted: bool) -> None:
        with self._lock:
            item = self._items.setdefault(
                phone_number, {"phone_number": phone_number, "bot_status": "bot_active"}
            )
            item["terms_accepted"] = bool(accepted)

    def reset_terms(self, phone_number: str) -> None:
        with self._lock:
            if phone_number in self._items:
                self._items[phone_number].pop("terms_accepted", None)

    def get_contact(self, phone_number: str) -> Optional[Dict]:
        with self._lock:
            item = self._items.get(phone_number)
            return dict(item) if item else None

    def get_all_contacts(self) -> List[Dict]:
        with self._lock:
            items = [dict(v) for v in self._items.values()]
        items.sort(key=lambda x: str(x.get("last_active", "0")), reverse=True)
        return items
