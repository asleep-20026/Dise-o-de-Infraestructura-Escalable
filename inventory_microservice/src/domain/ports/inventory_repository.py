from abc import ABC, abstractmethod
from typing import List, Optional
from src.domain.models import Product

class InventoryRepository(ABC):
    @abstractmethod
    def get_all_products(self) -> List[Product]:
        """Recupera todos los productos."""
        pass

    @abstractmethod
    def get_product_by_id(self, product_id: str) -> Optional[Product]:
        """Recupera un producto por su ID."""
        pass
