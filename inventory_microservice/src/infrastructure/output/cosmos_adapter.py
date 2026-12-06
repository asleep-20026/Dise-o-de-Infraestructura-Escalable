"""Adaptador de Inventario sobre Azure Cosmos DB implementando el puerto InventoryRepository."""
from __future__ import annotations

import os
from typing import Any, List, Optional

from src.domain.models import Product
from src.domain.ports.inventory_repository import InventoryRepository


class CosmosDBInventoryAdapter(InventoryRepository):
    """Implementa InventoryRepository sobre Azure Cosmos DB (contenedor /id)."""

    def __init__(self, container_client: Any = None):
        if container_client is not None:
            self._container = container_client
        else:
            from azure.cosmos import CosmosClient, PartitionKey

            endpoint = os.getenv("AZURE_COSMOS_ENDPOINT") or os.getenv("COSMOSDB_ENDPOINT", "")
            key = os.getenv("AZURE_COSMOS_KEY") or os.getenv("COSMOSDB_KEY", "")
            db_name = os.getenv("AZURE_COSMOS_DATABASE", "khronos-db")
            container_name = os.getenv("AZURE_COSMOS_CONTAINER_PRODUCTS", "TazasProducts")

            if not endpoint:
                raise ValueError("AZURE_COSMOS_ENDPOINT no está configurado.")
            if key:
                client = CosmosClient(endpoint, key)
            else:
                from azure.identity import DefaultAzureCredential

                client = CosmosClient(endpoint, credential=DefaultAzureCredential())
            db = client.create_database_if_not_exists(id=db_name)
            self._container = db.create_container_if_not_exists(
                id=container_name,
                partition_key=PartitionKey(path="/id"),
            )

    @staticmethod
    def _to_product(item: dict) -> Product:
        return Product(
            id=item.get("id", ""),
            name=item.get("name", ""),
            price=float(item.get("price", 0.0)),
            description=item.get("description"),
            colors=item.get("colors"),
            capacity_oz=int(item["capacity_oz"]) if item.get("capacity_oz") is not None else None,
            image_url=item.get("image_url"),
        )

    def get_all_products(self) -> List[Product]:
        try:
            items = list(
                self._container.query_items(
                    query="SELECT * FROM c",
                    enable_cross_partition_query=True,
                )
            )
            return [self._to_product(i) for i in items]
        except Exception as exc:
            print(f"Error fetching products from Cosmos DB: {exc}")
            return []

    def get_product_by_id(self, product_id: str) -> Optional[Product]:
        try:
            item = self._container.read_item(item=product_id, partition_key=product_id)
            return self._to_product(dict(item))
        except Exception:
            return None
