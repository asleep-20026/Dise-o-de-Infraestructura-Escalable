"""Lógica pura de las 5 Tools Serverless y Actividades Durable (Saga Pattern)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple
from pydantic import ValidationError

from shared.schemas import (
    CatalogRequest,
    CreateOrderRequest,
    FaqRequest,
    QuoteRequest,
    error_response,
)
from shared.shipping import (
    calculate_shipping_rate,
    next_delivery_window,
    normalize_text,
    suggested_districts,
)
from shared.storage import KhronosTableRepository


PAYMENT_INSTRUCTIONS = {
    "yape_plin": "992198356",
    "bcp_account": "19198765432098",
    "bcp_cci": "00219100987654321056",
    "advance_rule": "50% de adelanto para iniciar producción (2-3 días hábiles).",
}


def handle_get_catalog(
    payload: Dict[str, Any], repo: KhronosTableRepository, trace_id: str
) -> Tuple[int, Dict[str, Any]]:
    try:
        req = CatalogRequest(**(payload or {}))
    except ValidationError as exc:
        return error_response("ERR_INVALID_PAYLOAD", str(exc), trace_id)

    products = repo.list_products()
    q_norm = normalize_text(req.query)
    filtered: List[Dict[str, Any]] = []
    for p in products:
        if req.only_in_stock and int(p.get("stock", 0)) <= 0:
            continue
        if req.max_price is not None and float(p["price"]) > req.max_price:
            continue
        if req.capacity_oz is not None and int(p.get("capacity_oz", 0)) != req.capacity_oz:
            continue
        if q_norm:
            haystack = normalize_text(f"{p['id']} {p['name']} {p.get('description', '')}")
            tokens = [t for t in q_norm.split() if len(t) > 1]
            if tokens and not any(t in haystack for t in tokens):
                continue
        filtered.append(p)

    # Si el filtro por texto libre no dio match, retornar catálogo disponible marcado como fallback
    fallback_all = False
    if not filtered and q_norm:
        filtered = [p for p in products if (not req.only_in_stock or int(p.get("stock", 0)) > 0)]
        fallback_all = True

    repo.append_audit({"event_type": "TOOL_CATALOG", "trace_id": trace_id, "count": len(filtered)})
    return 200, {
        "ok": True,
        "trace_id": trace_id,
        "count": len(filtered),
        "fallback_full_catalog": fallback_all,
        "products": filtered,
    }


def handle_get_faq(
    payload: Dict[str, Any], repo: KhronosTableRepository, trace_id: str
) -> Tuple[int, Dict[str, Any]]:
    try:
        req = FaqRequest(**(payload or {}))
    except ValidationError as exc:
        return error_response("ERR_INVALID_PAYLOAD", str(exc), trace_id)

    faqs = repo.list_faqs()
    q_norm = normalize_text(req.query)
    if q_norm:
        tokens = [t for t in q_norm.split() if len(t) > 2]
        matched = []
        for item in faqs:
            text = normalize_text(f"{item['pregunta']} {item['respuesta']}")
            if any(tok in text for tok in tokens):
                matched.append(item)
        results = matched if matched else faqs
    else:
        results = faqs

    repo.append_audit({"event_type": "TOOL_FAQ", "trace_id": trace_id, "count": len(results)})
    return 200, {
        "ok": True,
        "trace_id": trace_id,
        "count": len(results),
        "faqs": results,
    }


def handle_calculate_quote(
    payload: Dict[str, Any], repo: KhronosTableRepository, trace_id: str
) -> Tuple[int, Dict[str, Any]]:
    try:
        req = QuoteRequest(**(payload or {}))
    except ValidationError as exc:
        return error_response("ERR_INVALID_PAYLOAD", str(exc), trace_id)

    product = repo.get_product(req.product_id)
    if not product:
        return error_response(
            "ERR_PRODUCT_NOT_FOUND",
            f"No se encontró el producto '{req.product_id}'.",
            trace_id,
        )

    if int(product.get("stock", 0)) < req.quantity:
        return error_response(
            "ERR_OUT_OF_STOCK",
            f"Stock insuficiente para {product['name']}. Disponible: {product.get('stock', 0)}.",
            trace_id,
            details={"available_stock": int(product.get("stock", 0)), "requested": req.quantity},
        )

    shipping = calculate_shipping_rate(req.district, is_province=req.is_province)
    if not shipping:
        return error_response(
            "ERR_INVALID_DISTRICT",
            f"Distrito o destino '{req.district}' no reconocido. Si es provincia marca is_province=true.",
            trace_id,
            details={"suggested_districts": suggested_districts()},
        )

    unit_price = round(float(product["price"]), 2)
    subtotal = round(unit_price * req.quantity, 2)
    shipping_cost = round(float(shipping["shipping_cost"]), 2)
    total = round(subtotal + shipping_cost, 2)
    advance_payment = round(total * 0.5, 2)
    schedule = next_delivery_window()

    quote = {
        "ok": True,
        "trace_id": trace_id,
        "product": {
            "id": product["id"],
            "name": product["name"],
            "unit_price_pen": unit_price,
            "quantity": req.quantity,
            "available_stock": int(product["stock"]),
        },
        "shipping": {
            "district": req.district,
            "zone": shipping["zone"],
            "courier": shipping["courier"],
            "shipping_cost_pen": shipping_cost,
            "payment_mode": shipping["payment_mode"],
        },
        "pricing": {
            "currency": "PEN",
            "subtotal_pen": subtotal,
            "shipping_cost_pen": shipping_cost,
            "total_pen": total,
            "advance_50_percent_pen": advance_payment,
            "balance_on_delivery_pen": round(total - advance_payment, 2),
        },
        "schedule": schedule,
    }
    repo.append_audit({"event_type": "TOOL_QUOTE", "trace_id": trace_id, "product_id": product["id"], "total": total})
    return 200, quote


def handle_create_order(
    payload: Dict[str, Any], repo: KhronosTableRepository, trace_id: str
) -> Tuple[int, Dict[str, Any]]:
    try:
        req = CreateOrderRequest(**(payload or {}))
    except ValidationError as exc:
        return error_response("ERR_INVALID_PAYLOAD", str(exc), trace_id)

    # Idempotencia: retornar exactamente la respuesta previa si ya se procesó esa clave
    cached = repo.get_idempotency(req.idempotency_key)
    if cached:
        replay_body = dict(cached["body"])
        replay_body["idempotent_replay"] = True
        replay_body["trace_id"] = trace_id
        return cached["status_code"], replay_body

    status_code, quote_res = handle_calculate_quote(
        {
            "product_id": req.product_id,
            "district": req.district,
            "quantity": req.quantity,
            "is_province": req.is_province,
        },
        repo,
        trace_id,
    )
    if status_code != 200:
        return status_code, quote_res

    now_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    order_id = f"ORD-{now_str}-{uuid.uuid4().hex[:6].upper()}"

    order_doc = {
        "order_id": order_id,
        "idempotency_key": req.idempotency_key,
        "customer_phone": req.customer_phone,
        "product_id": quote_res["product"]["id"],
        "product_name": quote_res["product"]["name"],
        "quantity": req.quantity,
        "color": req.color or "Estándar",
        "district": req.district,
        "address": req.address,
        "reference": req.reference,
        "is_province": req.is_province,
        "pricing": quote_res["pricing"],
        "shipping": quote_res["shipping"],
        "schedule": quote_res["schedule"],
        "status": "PENDING_FULFILLMENT",
        "stock_reserved": False,
        "payment_verified": False,
        "tracking_code": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    repo.upsert_order(order_doc)
    repo.append_audit({"event_type": "ORDER_CREATED", "trace_id": trace_id, "order_id": order_id})

    response_body = {
        "ok": True,
        "idempotent_replay": False,
        "trace_id": trace_id,
        "order": order_doc,
        "payment_instructions": PAYMENT_INSTRUCTIONS,
    }
    repo.save_idempotency(req.idempotency_key, 201, response_body)
    return 201, response_body


def handle_get_order(
    order_id: str, repo: KhronosTableRepository, trace_id: str
) -> Tuple[int, Dict[str, Any]]:
    order = repo.get_order((order_id or "").strip())
    if not order:
        return error_response("ERR_ORDER_NOT_FOUND", f"Orden '{order_id}' no encontrada.", trace_id)
    return 200, {"ok": True, "trace_id": trace_id, "order": order}


# --- Actividades del Durable Workflow (con soporte de retry idempotente y Saga rollback) ---

_TRANSIENT_ATTEMPTS: Dict[str, int] = {}


def activity_validate_order(order_data: Dict[str, Any], repo: KhronosTableRepository) -> Dict[str, Any]:
    order_id = order_data.get("order_id", "")
    order = repo.get_order(order_id)
    if not order:
        raise ValueError(f"Orden {order_id} no existe en almacenamiento.")
    product = repo.get_product(order["product_id"])
    if not product:
        raise ValueError(f"Producto {order['product_id']} no existe.")
    if not order.get("stock_reserved") and int(product.get("stock", 0)) < int(order["quantity"]):
        raise ValueError(f"Stock insuficiente para {order['product_id']}.")
    order["status"] = "VALIDATED"
    repo.upsert_order(order)
    repo.append_audit({"event_type": "WF_VALIDATED", "order_id": order_id})
    return {**order_data, "validated": True}


def activity_reserve_inventory(order_data: Dict[str, Any], repo: KhronosTableRepository) -> Dict[str, Any]:
    order_id = order_data["order_id"]
    order = repo.get_order(order_id)
    if not order:
        raise ValueError(f"Orden {order_id} no encontrada.")

    # Guard idempotente: no descontar dos veces si la actividad se reintenta
    if not order.get("stock_reserved"):
        updated_product = repo.adjust_stock(order["product_id"], -int(order["quantity"]))
        if not updated_product:
            raise ValueError(f"No se pudo reservar stock para {order['product_id']}.")
        order["stock_reserved"] = True
        order["status"] = "STOCK_RESERVED"
        repo.upsert_order(order)
        repo.append_audit({
            "event_type": "WF_STOCK_RESERVED",
            "order_id": order_id,
            "remaining_stock": updated_product["stock"],
        })
    return {**order_data, "stock_reserved": True}


def activity_verify_payment(order_data: Dict[str, Any], repo: KhronosTableRepository) -> Dict[str, Any]:
    order_id = order_data["order_id"]
    order = repo.get_order(order_id)
    if not order:
        raise ValueError(f"Orden {order_id} no encontrada.")

    # Simulación controlada de fallos transitorios para probar RetryOptions de Durable Functions
    sim_transient = int(order_data.get("simulate_transient_failures", 0))
    if sim_transient > 0:
        attempts = _TRANSIENT_ATTEMPTS.get(order_id, 0) + 1
        _TRANSIENT_ATTEMPTS[order_id] = attempts
        if attempts <= sim_transient:
            raise RuntimeError(f"Fallo transitorio simulado de pasarela ({attempts}/{sim_transient}).")

    if order_data.get("simulate_payment_failure"):
        raise ValueError("ERR_PAYMENT_VALIDATION_FAILED: Voucher rechazado o monto inválido.")

    payment_ref = str(order_data.get("payment_reference", "")).strip()
    if not payment_ref or len(payment_ref) < 4:
        raise ValueError("ERR_PAYMENT_VALIDATION_FAILED: Referencia de pago vacía o inválida.")

    order["payment_verified"] = True
    order["payment_reference"] = payment_ref
    order["status"] = "PAYMENT_VERIFIED"
    repo.upsert_order(order)
    repo.append_audit({"event_type": "WF_PAYMENT_VERIFIED", "order_id": order_id, "payment_reference": payment_ref})
    return {**order_data, "payment_verified": True}


def activity_send_notification(order_data: Dict[str, Any], repo: KhronosTableRepository) -> Dict[str, Any]:
    order_id = order_data["order_id"]
    order = repo.get_order(order_id)
    if not order:
        raise ValueError(f"Orden {order_id} no encontrada.")

    tracking = order.get("tracking_code") or f"KHR-TRK-{order_id[-6:]}"
    order["tracking_code"] = tracking
    order["status"] = "CONFIRMED"
    repo.upsert_order(order)
    repo.append_audit({"event_type": "WF_CONFIRMED", "order_id": order_id, "tracking_code": tracking})
    return {
        "order_id": order_id,
        "status": "CONFIRMED",
        "tracking_code": tracking,
        "customer_phone": order["customer_phone"],
        "estimated_delivery_date": order["schedule"]["estimated_delivery_date"],
    }


def activity_compensate_order(order_data: Dict[str, Any], repo: KhronosTableRepository) -> Dict[str, Any]:
    order_id = order_data["order_id"]
    reason = str(order_data.get("reason", "Workflow failure"))
    order = repo.get_order(order_id)
    restored = False
    if order:
        if order.get("stock_reserved"):
            repo.adjust_stock(order["product_id"], int(order["quantity"]))
            order["stock_reserved"] = False
            restored = True
        order["status"] = "COMPENSATED"
        order["compensation_reason"] = reason
        repo.upsert_order(order)
    repo.append_audit({
        "event_type": "WF_COMPENSATED",
        "order_id": order_id,
        "stock_restored": restored,
        "reason": reason,
    })
    return {
        "order_id": order_id,
        "status": "COMPENSATED",
        "stock_restored": restored,
        "reason": reason,
    }
