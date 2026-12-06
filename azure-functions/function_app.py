"""Azure Functions App (Python V2 + Durable Functions) para las 5 Tools y Workflow de Khronos."""
from __future__ import annotations

import json
import logging
import os
import sys
import uuid
from datetime import timedelta
from typing import Any, Dict

_APP_DIR = os.path.dirname(os.path.abspath(__file__))
for _candidate_path in (
    "/home/site/wwwroot",
    os.path.dirname(os.path.realpath(__file__)),
    _APP_DIR,
):
    if _candidate_path and os.path.isdir(_candidate_path) and _candidate_path not in sys.path:
        sys.path.insert(0, _candidate_path)

import azure.durable_functions as df
import azure.functions as func

from shared.schemas import FulfillmentStartRequest, error_response
from shared.storage import KhronosTableRepository
from shared.tool_handlers import (
    activity_compensate_order,
    activity_reserve_inventory,
    activity_send_notification,
    activity_validate_order,
    activity_verify_payment,
    handle_calculate_quote,
    handle_create_order,
    handle_get_catalog,
    handle_get_faq,
    handle_get_order,
)

app = df.DFApp(http_auth_level=func.AuthLevel.FUNCTION)

_repo: KhronosTableRepository | None = None


def get_repo() -> KhronosTableRepository:
    global _repo
    if _repo is None:
        _repo = KhronosTableRepository()
    return _repo


def _trace_id(req: func.HttpRequest) -> str:
    return req.headers.get("X-Trace-Id") or str(uuid.uuid4())


def _json_response(status_code: int, body: Dict[str, Any], trace_id: str) -> func.HttpResponse:
    return func.HttpResponse(
        body=json.dumps(body, ensure_ascii=False, default=str),
        status_code=status_code,
        mimetype="application/json",
        headers={"X-Trace-Id": trace_id},
    )


def _parse_body(req: func.HttpRequest) -> Dict[str, Any]:
    raw = req.get_body()
    if not raw:
        return {}
    return json.loads(raw.decode("utf-8"))


# ---------------- HTTP TOOLS ----------------

@app.route(route="health", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def health_check(req: func.HttpRequest) -> func.HttpResponse:
    trace_id = _trace_id(req)
    try:
        storage_status = get_repo().ping()
        return _json_response(
            200,
            {
                "status": "ok",
                "service": "khronos-serverless-tools",
                "runtime": "azure-functions-v4",
                "storage": storage_status,
                "trace_id": trace_id,
            },
            trace_id,
        )
    except Exception as exc:
        logging.exception("Health check failed")
        status, err = error_response("ERR_INTERNAL", str(exc), trace_id)
        return _json_response(status, err, trace_id)


@app.route(route="tools/seed", methods=["POST"])
def seed_data(req: func.HttpRequest) -> func.HttpResponse:
    trace_id = _trace_id(req)
    try:
        body = _parse_body(req)
        overwrite = bool(body.get("overwrite", False))
        result = get_repo().seed_all(overwrite=overwrite)
        return _json_response(200, {"ok": True, "trace_id": trace_id, **result}, trace_id)
    except Exception as exc:
        status, err = error_response("ERR_INTERNAL", str(exc), trace_id)
        return _json_response(status, err, trace_id)


@app.route(route="tools/catalog", methods=["POST", "GET"])
def tool_catalog(req: func.HttpRequest) -> func.HttpResponse:
    trace_id = _trace_id(req)
    try:
        body = _parse_body(req) if req.method == "POST" else dict(req.params)
    except ValueError as exc:
        status, err = error_response("ERR_INVALID_PAYLOAD", f"JSON inválido: {exc}", trace_id)
        return _json_response(status, err, trace_id)
    status, payload = handle_get_catalog(body, get_repo(), trace_id)
    return _json_response(status, payload, trace_id)


@app.route(route="tools/faq", methods=["POST", "GET"])
def tool_faq(req: func.HttpRequest) -> func.HttpResponse:
    trace_id = _trace_id(req)
    try:
        body = _parse_body(req) if req.method == "POST" else dict(req.params)
    except ValueError as exc:
        status, err = error_response("ERR_INVALID_PAYLOAD", f"JSON inválido: {exc}", trace_id)
        return _json_response(status, err, trace_id)
    status, payload = handle_get_faq(body, get_repo(), trace_id)
    return _json_response(status, payload, trace_id)


@app.route(route="tools/quote", methods=["POST"])
def tool_quote(req: func.HttpRequest) -> func.HttpResponse:
    trace_id = _trace_id(req)
    try:
        body = _parse_body(req)
    except ValueError as exc:
        status, err = error_response("ERR_INVALID_PAYLOAD", f"JSON inválido: {exc}", trace_id)
        return _json_response(status, err, trace_id)
    status, payload = handle_calculate_quote(body, get_repo(), trace_id)
    return _json_response(status, payload, trace_id)


@app.route(route="tools/orders", methods=["POST"])
def tool_create_order(req: func.HttpRequest) -> func.HttpResponse:
    trace_id = _trace_id(req)
    try:
        body = _parse_body(req)
    except ValueError as exc:
        status, err = error_response("ERR_INVALID_PAYLOAD", f"JSON inválido: {exc}", trace_id)
        return _json_response(status, err, trace_id)
    status, payload = handle_create_order(body, get_repo(), trace_id)
    return _json_response(status, payload, trace_id)


@app.route(route="tools/orders/{order_id}", methods=["GET"])
def tool_get_order(req: func.HttpRequest) -> func.HttpResponse:
    trace_id = _trace_id(req)
    order_id = req.route_params.get("order_id", "")
    status, payload = handle_get_order(order_id, get_repo(), trace_id)
    return _json_response(status, payload, trace_id)


# ---------------- DURABLE WORKFLOWS (SAGA) ----------------

@app.route(route="workflows/order-fulfillment", methods=["POST"])
@app.durable_client_input(client_name="client")
async def start_order_fulfillment(
    req: func.HttpRequest, client: df.DurableOrchestrationClient
) -> func.HttpResponse:
    trace_id = _trace_id(req)
    try:
        body = _parse_body(req)
        wf_req = FulfillmentStartRequest(**body)
    except Exception as exc:
        status, err = error_response("ERR_INVALID_PAYLOAD", str(exc), trace_id)
        return _json_response(status, err, trace_id)

    order = get_repo().get_order(wf_req.order_id)
    if not order:
        status, err = error_response("ERR_ORDER_NOT_FOUND", f"Orden '{wf_req.order_id}' no existe.", trace_id)
        return _json_response(status, err, trace_id)

    instance_id = f"fulfill-{wf_req.order_id}"
    existing = await client.get_status(instance_id)
    if existing and existing.runtime_status in (
        df.OrchestrationRuntimeStatus.Running,
        df.OrchestrationRuntimeStatus.Pending,
        df.OrchestrationRuntimeStatus.Completed,
    ):
        return _json_response(
            200,
            {
                "ok": True,
                "idempotent_replay": True,
                "instance_id": instance_id,
                "order_id": wf_req.order_id,
                "runtime_status": existing.runtime_status.name if existing.runtime_status else "Unknown",
                "output": existing.output,
                "trace_id": trace_id,
            },
            trace_id,
        )

    await client.start_new(
        "order_fulfillment_orchestrator",
        instance_id=instance_id,
        client_input={**wf_req.model_dump(), "trace_id": trace_id},
    )
    logging.info("Started Durable Orchestration instance_id=%s trace_id=%s", instance_id, trace_id)
    return _json_response(
        202,
        {
            "ok": True,
            "idempotent_replay": False,
            "instance_id": instance_id,
            "order_id": wf_req.order_id,
            "runtime_status": "Pending",
            "status_endpoint": f"/api/workflows/order-fulfillment/{instance_id}",
            "trace_id": trace_id,
        },
        trace_id,
    )


@app.route(route="workflows/order-fulfillment/{instance_id}", methods=["GET"])
@app.durable_client_input(client_name="client")
async def get_order_fulfillment_status(
    req: func.HttpRequest, client: df.DurableOrchestrationClient
) -> func.HttpResponse:
    trace_id = _trace_id(req)
    instance_id = req.route_params.get("instance_id", "")
    status = await client.get_status(instance_id, show_history=True)
    if not status or not status.runtime_status:
        code, err = error_response("ERR_ORDER_NOT_FOUND", f"Instancia '{instance_id}' no encontrada.", trace_id)
        return _json_response(code, err, trace_id)

    return _json_response(
        200,
        {
            "ok": True,
            "instance_id": instance_id,
            "runtime_status": status.runtime_status.name,
            "custom_status": status.custom_status,
            "output": status.output,
            "created_time": status.created_time.isoformat() if status.created_time else None,
            "last_updated_time": status.last_updated_time.isoformat() if status.last_updated_time else None,
            "trace_id": trace_id,
        },
        trace_id,
    )


@app.orchestration_trigger(context_name="context")
def order_fulfillment_orchestrator(context: df.DurableOrchestrationContext):
    payload: Dict[str, Any] = context.get_input() or {}
    retry_options = df.RetryOptions(
        first_retry_interval_in_milliseconds=2000,
        max_number_of_attempts=3,
    )
    retry_options.backoff_coefficient = 2.0
    retry_options.retry_timeout = timedelta(seconds=30)

    stock_reserved = False
    try:
        context.set_custom_status("VALIDATING_ORDER")
        payload = yield context.call_activity_with_retry("validate_order_activity", retry_options, payload)

        context.set_custom_status("RESERVING_INVENTORY")
        payload = yield context.call_activity_with_retry("reserve_inventory_activity", retry_options, payload)
        stock_reserved = bool(payload.get("stock_reserved", True))

        context.set_custom_status("VERIFYING_PAYMENT")
        payload = yield context.call_activity_with_retry("verify_payment_activity", retry_options, payload)

        context.set_custom_status("SENDING_NOTIFICATION")
        final_result = yield context.call_activity_with_retry("send_notification_activity", retry_options, payload)
        context.set_custom_status("COMPLETED")
        return final_result
    except Exception as exc:
        if stock_reserved:
            context.set_custom_status("COMPENSATING_SAGA")
            comp_result = yield context.call_activity(
                "compensate_order_activity",
                {"order_id": payload.get("order_id"), "reason": str(exc)},
            )
            return {**comp_result, "compensated": True, "error": str(exc)}
        context.set_custom_status("FAILED")
        return {
            "order_id": payload.get("order_id"),
            "status": "FAILED",
            "compensated": False,
            "error": str(exc),
        }


@app.activity_trigger(input_name="orderData")
def validate_order_activity(orderData: Dict[str, Any]) -> Dict[str, Any]:
    return activity_validate_order(orderData, get_repo())


@app.activity_trigger(input_name="orderData")
def reserve_inventory_activity(orderData: Dict[str, Any]) -> Dict[str, Any]:
    return activity_reserve_inventory(orderData, get_repo())


@app.activity_trigger(input_name="orderData")
def verify_payment_activity(orderData: Dict[str, Any]) -> Dict[str, Any]:
    return activity_verify_payment(orderData, get_repo())


@app.activity_trigger(input_name="orderData")
def send_notification_activity(orderData: Dict[str, Any]) -> Dict[str, Any]:
    return activity_send_notification(orderData, get_repo())


@app.activity_trigger(input_name="orderData")
def compensate_order_activity(orderData: Dict[str, Any]) -> Dict[str, Any]:
    return activity_compensate_order(orderData, get_repo())
