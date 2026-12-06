from typing import List, Optional
from src.domain.models import Product
from src.domain.ports.inventory_repository import InventoryRepository

class InventoryService:
    def __init__(self, repository: InventoryRepository):
        self.repository = repository

    def get_all_products(self) -> List[Product]:
        """Obtiene la lista completa de productos disponibles."""
        return self.repository.get_all_products()

    def get_product(self, product_id: str) -> Optional[Product]:
        """Busca un producto específico por su identificador."""
        return self.repository.get_product_by_id(product_id)
