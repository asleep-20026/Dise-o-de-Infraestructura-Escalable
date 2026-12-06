import os
from fastapi import FastAPI
from src.infrastructure.input.api_controller import router
from src.infrastructure.output.cosmos_adapter import CosmosDBInventoryAdapter
from src.infrastructure.output.dynamodb_adapter import DynamoDBAdapter
from src.application.inventory_service import InventoryService


def _select_inventory_repository():
    provider = os.getenv("PERSISTENCE_PROVIDER", "auto").strip().lower()
    has_cosmos = bool(os.getenv("AZURE_COSMOS_ENDPOINT") or os.getenv("COSMOSDB_ENDPOINT"))
    if provider in ("azure_cosmos", "cosmos", "azure") or (provider == "auto" and has_cosmos):
        return CosmosDBInventoryAdapter()
    return DynamoDBAdapter()


def create_app() -> FastAPI:
    # 1. Instanciar Base de Datos según puerto/proveedor configurado (Infrastructure Output)
    db_adapter = _select_inventory_repository()

    # 2. Inyectar dependencias en el Servicio (Application)
    inventory_service = InventoryService(repository=db_adapter)

    # 3. Crear aplicación FastAPI y montar rutas (Infrastructure Input)
    app = FastAPI(title="Inventory Microservice (Hexagonal)", version="2.0.0")

    app.state.inventory_service = inventory_service
    app.include_router(router)

    return app


app = create_app()
