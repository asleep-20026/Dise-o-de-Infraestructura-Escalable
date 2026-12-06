"""Contratos JSON (Pydantic v2) y catálogo de códigos de error para Tools Serverless."""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


ERROR_CODES: Dict[str, Dict[str, Any]] = {
    "ERR_INVALID_PAYLOAD": {
        "http_status": 400,
        "description": "El payload JSON no cumple el schema esperado o faltan campos obligatorios.",
    },
    "ERR_PRODUCT_NOT_FOUND": {
        "http_status": 404,
        "description": "No se encontró el producto solicitado en el catálogo.",
    },
    "ERR_OUT_OF_STOCK": {
        "http_status": 409,
        "description": "Stock insuficiente para la cantidad solicitada.",
    },
    "ERR_INVALID_DISTRICT": {
        "http_status": 422,
        "description": "El distrito o destino de envío no es válido o está vacío.",
    },
    "ERR_ORDER_NOT_FOUND": {
        "http_status": 404,
        "description": "No existe una orden con el order_id indicado.",
    },
    "ERR_PAYMENT_VALIDATION_FAILED": {
        "http_status": 402,
        "description": "La verificación del comprobante de pago falló y disparó compensación Saga.",
    },
    "ERR_WORKFLOW_FAILED": {
        "http_status": 500,
        "description": "Error en la ejecución o consulta del workflow de Durable Functions.",
    },
    "ERR_INTERNAL": {
        "http_status": 500,
        "description": "Error interno inesperado en la función serverless.",
    },
}


class CatalogRequest(BaseModel):
    query: str = Field(default="", description="Texto libre para filtrar por nombre o descripción.")
    max_price: Optional[float] = Field(default=None, gt=0, description="Precio máximo en soles (PEN).")
    capacity_oz: Optional[int] = Field(default=None, gt=0, description="Capacidad exacta en onzas.")
    only_in_stock: bool = Field(default=True, description="Si true, excluye productos con stock=0.")


class FaqRequest(BaseModel):
    query: str = Field(default="", description="Consulta o palabra clave sobre envíos, pagos, producción o garantías.")


class QuoteRequest(BaseModel):
    product_id: str = Field(..., min_length=1, description="ID o nombre del producto (ej. PROD-003).")
    district: str = Field(..., min_length=2, description="Distrito de Lima o ciudad de provincia.")
    quantity: int = Field(default=1, ge=1, le=100, description="Cantidad de unidades.")
    is_province: bool = Field(default=False, description="Indica si el envío es a provincia vía Olva Courier.")


class CreateOrderRequest(BaseModel):
    customer_phone: str = Field(..., min_length=6, description="Teléfono o identificador del cliente.")
    product_id: str = Field(..., min_length=1, description="ID o nombre del producto.")
    quantity: int = Field(default=1, ge=1, le=100, description="Cantidad de unidades.")
    district: str = Field(..., min_length=2, description="Distrito o ciudad de destino.")
    address: str = Field(..., min_length=5, description="Dirección exacta (Av./Jr./Calle).")
    reference: str = Field(default="Sin referencia adicional", description="Referencia del domicilio.")
    color: Optional[str] = Field(default=None, description="Color elegido si aplica.")
    is_province: bool = Field(default=False, description="Indica si es envío a provincia.")
    idempotency_key: str = Field(..., min_length=4, max_length=128, description="Clave única de idempotencia.")


class FulfillmentStartRequest(BaseModel):
    order_id: str = Field(..., min_length=4, description="ID de la orden a procesar.")
    payment_reference: str = Field(default="YAPE-PENDIENTE", description="Código/referencia del voucher de pago.")
    simulate_transient_failures: int = Field(
        default=0,
        ge=0,
        le=5,
        description="Solo pruebas: número de fallos transitorios simulados antes de tener éxito.",
    )
    simulate_payment_failure: bool = Field(
        default=False,
        description="Solo pruebas: fuerza fallo permanente de pago para probar Saga rollback.",
    )


def error_response(
    code: str,
    message: str,
    trace_id: str,
    status_code: Optional[int] = None,
    details: Optional[Dict[str, Any]] = None,
) -> tuple[int, Dict[str, Any]]:
    meta = ERROR_CODES.get(code, ERROR_CODES["ERR_INTERNAL"])
    code_status = status_code or meta["http_status"]
    payload: Dict[str, Any] = {
        "ok": False,
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        },
        "trace_id": trace_id,
    }
    return code_status, payload
