"""Pruebas unitarias de Arquitectura Hexagonal (Puertos, Adaptadores Cosmos DB, DynamoDB e InMemory)."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

os.environ["ENVIRONMENT"] = "test"

ROOT = Path(__file__).resolve().parents[2]
AGENT_DIR = ROOT / "agent-chat"
INV_DIR = ROOT / "inventory_microservice"


class _FakeCosmosContainer:
    """Stub en memoria que emula las llamadas de ContainerProxy de azure-cosmos."""

    def __init__(self):
        self.docs = {}

    def read_item(self, item: str, partition_key: str):
        if item not in self.docs:
            raise KeyError(item)
        return dict(self.docs[item])

    def upsert_item(self, body: dict):
        self.docs[body["id"]] = dict(body)
        return dict(body)

    def delete_item(self, item: str, partition_key: str):
        self.docs.pop(item, None)

    def query_items(self, query: str, enable_cross_partition_query: bool = True):
        return [dict(v) for v in self.docs.values()]


def test_contacts_port_cosmos_and_inmemory_adapters():
    if str(AGENT_DIR) not in sys.path:
        sys.path.insert(0, str(AGENT_DIR))

    from src.domain.ports.contacts_repository import ContactsRepositoryPort
    from src.infrastructure.output.cosmos_contacts_adapter import (
        CosmosDBContactsAdapter,
        InMemoryContactsAdapter,
    )

    for adapter in (CosmosDBContactsAdapter(container_client=_FakeCosmosContainer()), InMemoryContactsAdapter()):
        assert isinstance(adapter, ContactsRepositoryPort)
        adapter.upsert_contact("51911222333", "Ana")
        c = adapter.get_contact("51911222333")
        assert c is not None
        assert c["profile_name"] == "Ana"
        assert c["bot_status"] == "bot_active"

        adapter.update_terms_accepted("51911222333", True)
        assert adapter.get_contact("51911222333")["terms_accepted"] is True

        adapter.update_bot_status("51911222333", "human_handoff")
        assert adapter.get_contact("51911222333")["bot_status"] == "human_handoff"

        adapter.reset_terms("51911222333")
        assert "terms_accepted" not in adapter.get_contact("51911222333")
        assert len(adapter.get_all_contacts()) == 1


def test_persistence_factory_provider_resolution():
    if str(AGENT_DIR) not in sys.path:
        sys.path.insert(0, str(AGENT_DIR))

    from src.infrastructure.output.persistence_factory import PersistenceFactory

    f_mem = PersistenceFactory(
        SimpleNamespace(
            use_memory_checkpointer=True,
            environment="prod",
            persistence_provider="azure_cosmos",
            azure_cosmos_endpoint="https://example.documents.azure.com:443/",
        )
    )
    assert f_mem.resolve_provider() == "memory"

    f_cosmos = PersistenceFactory(
        SimpleNamespace(
            use_memory_checkpointer=False,
            environment="production",
            persistence_provider="auto",
            azure_cosmos_endpoint="https://example.documents.azure.com:443/",
        )
    )
    assert f_cosmos.resolve_provider() == "azure_cosmos"

    f_dynamo = PersistenceFactory(
        SimpleNamespace(
            use_memory_checkpointer=False,
            environment="production",
            persistence_provider="aws_dynamodb",
            azure_cosmos_endpoint="https://example.documents.azure.com:443/",
        )
    )
    assert f_dynamo.resolve_provider() == "aws_dynamodb"


def test_inventory_cosmos_adapter_implements_port():
    # Cargar aisladamente inventory_microservice para evitar colisión de nombre 'src' con agent-chat
    import importlib.util

    port_spec = importlib.util.spec_from_file_location(
        "inv_port", str(INV_DIR / "src" / "domain" / "ports" / "inventory_repository.py")
    )
    models_spec = importlib.util.spec_from_file_location(
        "inv_models", str(INV_DIR / "src" / "domain" / "models.py")
    )
    inv_models = importlib.util.module_from_spec(models_spec)
    sys.modules["src.domain.models"] = inv_models
    models_spec.loader.exec_module(inv_models)

    inv_port = importlib.util.module_from_spec(port_spec)
    sys.modules["src.domain.ports.inventory_repository"] = inv_port
    port_spec.loader.exec_module(inv_port)

    adapter_spec = importlib.util.spec_from_file_location(
        "inv_cosmos", str(INV_DIR / "src" / "infrastructure" / "output" / "cosmos_adapter.py")
    )
    inv_cosmos = importlib.util.module_from_spec(adapter_spec)
    adapter_spec.loader.exec_module(inv_cosmos)

    fake_container = _FakeCosmosContainer()
    fake_container.upsert_item(
        {"id": "PROD-003", "name": "TAZA MAGICA CORAZON", "price": 14.5, "capacity_oz": 11}
    )

    repo = inv_cosmos.CosmosDBInventoryAdapter(container_client=fake_container)
    assert isinstance(repo, inv_port.InventoryRepository)
    items = repo.get_all_products()
    assert len(items) == 1
    assert items[0].id == "PROD-003"
    assert repo.get_product_by_id("PROD-003").price == 14.5
    assert repo.get_product_by_id("MISSING") is None
