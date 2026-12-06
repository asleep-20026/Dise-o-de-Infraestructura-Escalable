"""Adaptador de Checkpointer sobre Azure Cosmos DB usando langgraph-checkpoint-cosmosdb."""
from __future__ import annotations

import os
from langgraph_checkpoint_cosmosdb import CosmosDBSaver

from src.providers.config import get_settings


def build_cosmos_checkpointer(settings=None) -> CosmosDBSaver:
    """Construye CosmosDBSaver leyendo AZURE_COSMOS_* (y puenteando a COSMOSDB_*)."""
    cfg = settings or get_settings()
    if cfg.azure_cosmos_endpoint:
        os.environ.setdefault("COSMOSDB_ENDPOINT", cfg.azure_cosmos_endpoint)
    if cfg.azure_cosmos_key:
        os.environ.setdefault("COSMOSDB_KEY", cfg.azure_cosmos_key)

    return CosmosDBSaver(
        database_name=cfg.azure_cosmos_database,
        container_name=cfg.azure_cosmos_container_memory,
    )
