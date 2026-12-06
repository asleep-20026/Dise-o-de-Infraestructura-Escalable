"""Definición formal de las 5 Tools Serverless con Pydantic Schemas y manejo controlado de errores."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Literal, Optional
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from src.infrastructure.output.serverless_client import get_serverless_client


class CatalogInput(BaseModel):
    query: str = Field(default="", description="Término de búsqueda (ej. 'mágica', 'corazón', '15 oz', 'tumbler').")
    max_price: Optional[float] = Field(default=None, description="Precio máximo en soles (PEN).")
    capacity_oz: Optional[int] = Field(default=None, description="Capacidad exacta en onzas (ej. 11, 15, 20).")


class FaqInput(BaseModel):
    query: str = Field(default="", description="Pregunta o palabra clave sobre envíos, pagos, tiempos de producción o garantías.")


class QuoteInput(BaseModel):
    product_id: str = Field(..., description="ID del producto (ej. 'PROD-003') o nombre aproximado.")
    district: str = Field(..., description="Distrito de Lima (ej. 'Surco', 'Miraflores') o ciudad de provincia.")
    quantity: int = Field(default=1, ge=1, le=100, description="Cantidad de unidades a cotizar.")
    is_province: bool = Field(default=False, description="True si el destino es provincia del Perú vía Olva Courier.")


class CreateOrderInput(BaseModel):
    customer_phone: str = Field(..., description="Teléfono o identificador del cliente (thread_id).")
    product_id: str = Field(..., description="ID del producto elegido (ej. 'PROD-003').")
    quantity: int = Field(default=1, ge=1, le=100, description="Cantidad de tazas.")
    district: str = Field(..., description="Distrito o ciudad de entrega.")
    address: str = Field(..., description="Dirección exacta (Av./Jr./Calle y número).")
    reference: str = Field(default="Sin referencia adicional", description="Referencia para el repartidor.")
    color: Optional[str] = Field(default=None, description="Color elegido si el producto tiene variantes.")
    is_province: bool = Field(default=False, description="True si el envío es a provincia.")
    idempotency_key: str = Field(..., description="Clave determinista única por intento de pedido para evitar duplicados.")


class FulfillmentInput(BaseModel):
    action: Literal["start", "status"] = Field(
        default="start",
        description="'start' inicia el workflow de reserva y pago; 'status' consulta el estado actual del pedido/workflow.",
    )
    order_id: str = Field(..., description="ID de la orden (ej. 'ORD-20261205-ABC123').")
    payment_reference: str = Field(
        default="YAPE-PENDIENTE",
        description="Código de operación o referencia del comprobante Yape/Plin/BCP.",
    )


@tool(args_schema=CatalogInput)
def check_inventory(
    query: str = "", max_price: Optional[float] = None, capacity_oz: Optional[int] = None
) -> str:
    """Consulta el catálogo en tiempo real y stock disponible en Azure Functions (con caché TTL)."""
    client = get_serverless_client()
    payload: Dict[str, Any] = {"query": query, "only_in_stock": True}
    if max_price is not None:
        payload["max_price"] = max_price
    if capacity_oz is not None:
        payload["capacity_oz"] = capacity_oz

    res = client.call_tool("check_inventory", "POST", "/api/tools/catalog", payload=payload, cacheable=True)
    if not res.get("ok"):
        return json.dumps(res, ensure_ascii=False)

    products = res.get("products", [])
    if not products:
        return "Actualmente no hay productos disponibles con esos criterios."

    lines = ["Catálogo de Tazas Disponibles:"]
    for p in products:
        lines.append(
            f"- [{p['id']}] {p['name']}: S/. {p['price']:.2f} "
            f"(Capacidad: {p.get('capacity_oz', 11)} oz | Stock: {p.get('stock', 0)})"
        )
        if p.get("description"):
            lines.append(f"  Descripción: {p['description']}")
        if p.get("colors"):
            lines.append(f"  Colores disponibles: {', '.join(p['colors'])}")
        if p.get("image_url"):
            lines.append(f"  Imagen: {p['image_url']}")
    return "\n".join(lines)


@tool(args_schema=FaqInput)
def get_faq_and_policies(query: str = "") -> str:
    """Consulta políticas de envíos, métodos de pago, tiempos de producción y garantías desde Azure Functions."""
    client = get_serverless_client()
    res = client.call_tool(
        "get_faq_and_policies", "POST", "/api/tools/faq", payload={"query": query}, cacheable=True
    )
    if not res.get("ok"):
        return json.dumps(res, ensure_ascii=False)

    faqs = res.get("faqs", [])
    if not faqs:
        return "Actualmente no hay políticas registradas."

    blocks = ["Políticas y Preguntas Frecuentes:"]
    for item in faqs:
        blocks.append(f"P: {item.get('pregunta')}\nR: {item.get('respuesta')}\n")
    return "\n".join(blocks)


@tool(args_schema=QuoteInput)
def calculate_shipping_quote(
    product_id: str, district: str, quantity: int = 1, is_province: bool = False
) -> str:
    """Calcula la cotización oficial (precio producto, envío por zona, total, adelanto 50% y fecha estimada)."""
    client = get_serverless_client()
    res = client.call_tool(
        "calculate_shipping_quote",
        "POST",
        "/api/tools/quote",
        payload={
            "product_id": product_id,
            "district": district,
            "quantity": quantity,
            "is_province": is_province,
        },
        cacheable=False,
    )
    return json.dumps(res, ensure_ascii=False)


@tool(args_schema=CreateOrderInput)
def create_order(
    customer_phone: str,
    product_id: str,
    district: str,
    address: str,
    idempotency_key: str,
    quantity: int = 1,
    reference: str = "Sin referencia adicional",
    color: Optional[str] = None,
    is_province: bool = False,
) -> str:
    """Registra de forma idempotente un pedido confirmado y devuelve order_id y datos oficiales de pago."""
    client = get_serverless_client()
    res = client.call_tool(
        "create_order",
        "POST",
        "/api/tools/orders",
        payload={
            "customer_phone": customer_phone,
            "product_id": product_id,
            "quantity": quantity,
            "district": district,
            "address": address,
            "reference": reference,
            "color": color,
            "is_province": is_province,
            "idempotency_key": idempotency_key,
        },
        cacheable=False,
    )
    return json.dumps(res, ensure_ascii=False)


@tool(args_schema=FulfillmentInput)
def manage_order_fulfillment(
    order_id: str, action: str = "start", payment_reference: str = "YAPE-PENDIENTE"
) -> str:
    """Dispara el workflow Durable Functions de fulfillment (reserva de stock + pago) o consulta el estado de una orden."""
    client = get_serverless_client()
    if action == "status":
        order_res = client.call_tool(
            "manage_order_fulfillment",
            "GET",
            f"/api/tools/orders/{order_id}",
            cacheable=False,
        )
        wf_res = client.call_tool(
            "manage_order_fulfillment",
            "GET",
            f"/api/workflows/order-fulfillment/fulfill-{order_id}",
            cacheable=False,
        )
        return json.dumps({"order": order_res, "workflow": wf_res}, ensure_ascii=False)

    res = client.call_tool(
        "manage_order_fulfillment",
        "POST",
        "/api/workflows/order-fulfillment",
        payload={"order_id": order_id, "payment_reference": payment_reference},
        cacheable=False,
    )
    return json.dumps(res, ensure_ascii=False)


ALL_SERVERLESS_TOOLS = [
    check_inventory,
    get_faq_and_policies,
    calculate_shipping_quote,
    create_order,
    manage_order_fulfillment,
]


def get_tools_openapi_documentation() -> Dict[str, Any]:
    """Retorna la especificación formal (JSON Schemas + endpoints + códigos de error) de las 5 tools."""
    endpoint_map = {
        "check_inventory": "POST /api/tools/catalog",
        "get_faq_and_policies": "POST /api/tools/faq",
        "calculate_shipping_quote": "POST /api/tools/quote",
        "create_order": "POST /api/tools/orders",
        "manage_order_fulfillment": "POST /api/workflows/order-fulfillment | GET /api/tools/orders/{order_id}",
    }
    tools_doc: List[Dict[str, Any]] = []
    for t in ALL_SERVERLESS_TOOLS:
        schema = t.args_schema.model_json_schema() if t.args_schema else {}
        tools_doc.append(
            {
                "name": t.name,
                "description": t.description,
                "serverless_endpoint": endpoint_map.get(t.name, ""),
                "input_schema": schema,
            }
        )
    return {
        "tools_count": len(tools_doc),
        "tools": tools_doc,
        "error_codes": [
            {"code": "ERR_INVALID_PAYLOAD", "http": 400, "desc": "Schema JSON inválido"},
            {"code": "ERR_PRODUCT_NOT_FOUND", "http": 404, "desc": "Producto no existe"},
            {"code": "ERR_OUT_OF_STOCK", "http": 409, "desc": "Stock insuficiente"},
            {"code": "ERR_INVALID_DISTRICT", "http": 422, "desc": "Distrito o destino inválido"},
            {"code": "ERR_ORDER_NOT_FOUND", "http": 404, "desc": "Orden o workflow no encontrado"},
            {"code": "ERR_PAYMENT_VALIDATION_FAILED", "http": 402, "desc": "Pago inválido — dispara Saga rollback"},
            {"code": "ERR_WORKFLOW_FAILED", "http": 500, "desc": "Fallo en orquestación Durable Functions"},
        ],
    }
