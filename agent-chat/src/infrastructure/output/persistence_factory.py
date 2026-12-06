"""Fábrica Hexagonal de Persistencia: selecciona Cosmos DB, DynamoDB o Memoria según configuración."""
from __future__ import annotations

from typing import Any

import boto3
from langgraph.checkpoint.memory import MemorySaver
from langgraph_checkpoint_aws import DynamoDBSaver

from src.domain.ports.contacts_repository import ContactsRepositoryPort
from src.infrastructure.output.contacts_adapter import DynamoDBContactsAdapter
from src.infrastructure.output.cosmos_checkpointer_adapter import build_cosmos_checkpointer
from src.infrastructure.output.cosmos_contacts_adapter import (
    CosmosDBContactsAdapter,
    InMemoryContactsAdapter,
)
from src.providers.config import get_settings


class PersistenceFactory:
    """Resuelve adaptadores de contactos y memoria conversacional sin acoplar el dominio al proveedor."""

    def __init__(self, settings=None):
        self.settings = settings or get_settings()

    def resolve_provider(self) -> str:
        if self.settings.use_memory_checkpointer or self.settings.environment.lower() == "test":
            return "memory"

        explicit = (self.settings.persistence_provider or "auto").strip().lower()
        if explicit in ("azure_cosmos", "cosmos", "azure"):
            return "azure_cosmos"
        if explicit in ("aws_dynamodb", "dynamodb", "aws"):
            return "aws_dynamodb"
        if explicit == "memory":
            return "memory"

        # Modo auto: prioriza Azure Cosmos DB si está configurado, si no AWS DynamoDB
        if self.settings.azure_cosmos_endpoint:
            return "azure_cosmos"
        return "aws_dynamodb"

    def get_contacts_repository(self) -> ContactsRepositoryPort:
        provider = self.resolve_provider()
        if provider == "memory":
            return InMemoryContactsAdapter()
        if provider == "azure_cosmos":
            return CosmosDBContactsAdapter(settings=self.settings)
        return DynamoDBContactsAdapter(settings=self.settings)

    def get_checkpointer(self, force_memory: bool = False) -> Any:
        if force_memory:
            return MemorySaver()

        provider = self.resolve_provider()
        if provider == "memory":
            return MemorySaver()
        if provider == "azure_cosmos":
            return build_cosmos_checkpointer(settings=self.settings)

        boto_session = boto3.Session(
            aws_access_key_id=self.settings.aws_access_key_id,
            aws_secret_access_key=self.settings.aws_secret_access_key,
            region_name=self.settings.aws_default_region,
        )
        saver_kwargs: dict[str, Any] = {
            "table_name": self.settings.dynamodb_table_memory,
            "session": boto_session,
        }
        if self.settings.environment.lower() == "local":
            saver_kwargs["endpoint_url"] = self.settings.dynamodb_local_endpoint
        return DynamoDBSaver(**saver_kwargs)
