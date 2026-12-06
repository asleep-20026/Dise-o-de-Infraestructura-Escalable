"""Pruebas unitarias para las 5 Tools Serverless (contratos JSON, validaciones e idempotencia)."""
from __future__ import annotations

import sys
from pathlib import Path

AF_DIR = Path(__file__).resolve().parents[2] / "azure-functions"
if str(AF_DIR) not in sys.path:
    sys.path.insert(0, str(AF_DIR))

from shared.storage import KhronosTableRepository
from shared.tool_handlers import (
    handle_calculate_quote,
    handle_create_order,
    handle_get_catalog,
    handle_get_faq,
    handle_get_order,
)


def _repo() -> KhronosTableRepository:
    return KhronosTableRepository(in_memory=True)


def test_tool_catalog_filters_and_fallback():
    repo = _repo()
    status, res = handle_get_catalog({"query": "corazon", "max_price": 20.0}, repo, "tr-1")
    assert status == 200
    assert res["ok"] is True
    assert res["count"] >= 1
    assert any("PROD-003" == p["id"] for p in res["products"])

    # Búsqueda sin match hace fallback controlado al catálogo disponible
    status_fb, res_fb = handle_get_catalog({"query": "zzzzinexistente"}, repo, "tr-2")
    assert status_fb == 200
    assert res_fb["fallback_full_catalog"] is True
    assert res_fb["count"] == 9


def test_tool_faq_search_and_full_list():
    repo = _repo()
    status, res = handle_get_faq({"query": "yape pago"}, repo, "tr-3")
    assert status == 200
    assert res["ok"] is True
    assert any("Yape" in item["respuesta"] for item in res["faqs"])


def test_tool_calculate_quote_lima_province_and_errors():
    repo = _repo()
    # Lima Zona 1: PROD-003 (14.50) x 2 = 29.00 + 10.00 = 39.00 (adelanto 19.50)
    status, res = handle_calculate_quote(
        {"product_id": "PROD-003", "district": "Surco", "quantity": 2}, repo, "tr-4"
    )
    assert status == 200
    assert res["pricing"]["subtotal_pen"] == 29.00
    assert res["pricing"]["shipping_cost_pen"] == 10.00
    assert res["pricing"]["total_pen"] == 39.00
    assert res["pricing"]["advance_50_percent_pen"] == 19.50

    # Provincia Olva Courier
    status_p, res_p = handle_calculate_quote(
        {"product_id": "PROD-001", "district": "Arequipa", "quantity": 1, "is_province": True},
        repo,
        "tr-5",
    )
    assert status_p == 200
    assert res_p["shipping"]["zone"] == "PROVINCIA_OLVA"
    assert res_p["pricing"]["shipping_cost_pen"] == 18.00

    # Distrito desconocido -> ERR_INVALID_DISTRICT
    status_err, res_err = handle_calculate_quote(
        {"product_id": "PROD-001", "district": "Atlantida", "quantity": 1}, repo, "tr-6"
    )
    assert status_err == 422
    assert res_err["error"]["code"] == "ERR_INVALID_DISTRICT"

    # Producto inexistente -> ERR_PRODUCT_NOT_FOUND
    status_404, res_404 = handle_calculate_quote(
        {"product_id": "PROD-999", "district": "Miraflores", "quantity": 1}, repo, "tr-7"
    )
    assert status_404 == 404
    assert res_404["error"]["code"] == "ERR_PRODUCT_NOT_FOUND"


def test_tool_create_order_idempotency_and_get_order():
    repo = _repo()
    payload = {
        "customer_phone": "51999111222",
        "product_id": "PROD-003",
        "quantity": 1,
        "district": "Miraflores",
        "address": "Av. Larco 450",
        "reference": "Frente al parque Kennedy",
        "idempotency_key": "idem-test-001",
    }

    st1, r1 = handle_create_order(payload, repo, "tr-8")
    assert st1 == 201
    assert r1["ok"] is True
    assert r1["idempotent_replay"] is False
    order_id = r1["order"]["order_id"]

    # Repetición con misma idempotency_key debe devolver la misma orden sin duplicar
    st2, r2 = handle_create_order(payload, repo, "tr-9")
    assert st2 == 201
    assert r2["idempotent_replay"] is True
    assert r2["order"]["order_id"] == order_id

    # Consulta por ID
    st_get, r_get = handle_get_order(order_id, repo, "tr-10")
    assert st_get == 200
    assert r_get["order"]["status"] == "PENDING_FULFILLMENT"

    # Orden inexistente -> 404
    st_miss, r_miss = handle_get_order("ORD-NO-EXISTE", repo, "tr-11")
    assert st_miss == 404
    assert r_miss["error"]["code"] == "ERR_ORDER_NOT_FOUND"
