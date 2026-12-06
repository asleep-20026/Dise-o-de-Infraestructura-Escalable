from fastapi import APIRouter, HTTPException, Request
from typing import List
from src.domain.models import Product

router = APIRouter(prefix="/api/v1/products", tags=["Inventory"])

@router.get("", response_model=List[Product])
def get_products(request: Request):
    """Retorna todos los productos del catálogo."""
    service = request.app.state.inventory_service
    return service.get_all_products()

@router.get("/{product_id}", response_model=Product)
def get_product(product_id: str, request: Request):
    """Busca un producto por su ID."""
    service = request.app.state.inventory_service
    product = service.get_product(product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product
