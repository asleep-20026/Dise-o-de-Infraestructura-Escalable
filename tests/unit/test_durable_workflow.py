"""Pruebas unitarias para el Durable Workflow (camino feliz, reintentos y Saga rollback)."""
from __future__ import annotations

import sys
from pathlib import Path
import pytest

AF_DIR = Path(__file__).resolve().parents[2] / "azure-functions"
if str(AF_DIR) not in sys.path:
    sys.path.insert(0, str(AF_DIR))

from shared.storage import KhronosTableRepository
from shared.tool_handlers import (
    activity_compensate_order,
    activity_reserve_inventory,
    activity_send_notification,
    activity_validate_order,
    activity_verify_payment,
    handle_create_order,
)


def _create_sample_order(repo: KhronosTableRepository, key: str, qty: int = 3) -> str:
    status, res = handle_create_order(
        {
            "customer_phone": "51988777666",
            "product_id": "PROD-002",
            "quantity": qty,
            "district": "San Borja",
            "address": "Av. Aviación 2400",
            "idempotency_key": key,
        },
        repo,
        "tr-wf",
    )
    assert status == 201
    return res["order"]["order_id"]


def test_durable_workflow_happy_path_and_idempotent_reserve():
    repo = KhronosTableRepository(in_memory=True)
    initial_stock = repo.get_product("PROD-002")["stock"]
    order_id = _create_sample_order(repo, "wf-happy-1", qty=3)

    data = {"order_id": order_id, "payment_reference": "YAPE-998877"}
    data = activity_validate_order(data, repo)
    data = activity_reserve_inventory(data, repo)
    # Re-ejecutar reserve_inventory no debe descontar stock dos veces
    data = activity_reserve_inventory(data, repo)
    assert repo.get_product("PROD-002")["stock"] == initial_stock - 3

    data = activity_verify_payment(data, repo)
    final_out = activity_send_notification(data, repo)

    assert final_out["status"] == "CONFIRMED"
    assert final_out["tracking_code"].startswith("KHR-TRK-")
    assert repo.get_order(order_id)["status"] == "CONFIRMED"


def test_durable_workflow_transient_retry_and_saga_compensation():
    repo = KhronosTableRepository(in_memory=True)
    initial_stock = repo.get_product("PROD-002")["stock"]
    order_id = _create_sample_order(repo, "wf-retry-1", qty=4)

    # Caso 1: fallo transitorio recuperado al 2do intento
    data = {"order_id": order_id, "payment_reference": "PLIN-112233", "simulate_transient_failures": 1}
    data = activity_validate_order(data, repo)
    data = activity_reserve_inventory(data, repo)
    assert repo.get_product("PROD-002")["stock"] == initial_stock - 4

    with pytest.raises(RuntimeError):
        activity_verify_payment(data, repo)

    # Segundo intento debe pasar
    verified = activity_verify_payment(data, repo)
    assert verified["payment_verified"] is True

    # Caso 2: fallo permanente de pago dispara compensación Saga y restaura stock
    order_fail = _create_sample_order(repo, "wf-saga-2", qty=5)
    stock_before_fail = repo.get_product("PROD-002")["stock"]
    fail_data = {"order_id": order_fail, "payment_reference": "YAPE-BAD", "simulate_payment_failure": True}
    fail_data = activity_validate_order(fail_data, repo)
    fail_data = activity_reserve_inventory(fail_data, repo)
    assert repo.get_product("PROD-002")["stock"] == stock_before_fail - 5

    with pytest.raises(ValueError):
        activity_verify_payment(fail_data, repo)

    comp = activity_compensate_order({"order_id": order_fail, "reason": "Voucher inválido"}, repo)
    assert comp["status"] == "COMPENSATED"
    assert comp["stock_restored"] is True
    assert repo.get_product("PROD-002")["stock"] == stock_before_fail
    assert repo.get_order(order_fail)["status"] == "COMPENSATED"
