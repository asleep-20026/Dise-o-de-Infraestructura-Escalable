"""Cliente HTTP resiliente + caché TTL + fallback local para las Tools Serverless en Azure."""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import httpx

from src.infrastructure.observability.telemetry import get_metrics_registry, log_event
from src.providers.config import get_settings


def _ensure_shared_functions_on_path() -> None:
    repo_root = Path(__file__).resolve().parents[4]
    af_dir = repo_root / "azure-functions"
    if af_dir.exists() and str(af_dir) not in sys.path:
        sys.path.insert(0, str(af_dir))


class TTLCache:
    """Caché en memoria thread-safe con expiración por clave (FinOps)."""

    def __init__(self, ttl_seconds: int = 120):
        self.ttl_seconds = max(0, int(ttl_seconds))
        self._lock = threading.RLock()
        self._store: Dict[str, Tuple[float, Dict[str, Any]]] = {}

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        if self.ttl_seconds <= 0:
            return None
        with self._lock:
            item = self._store.get(key)
            if not item:
                return None
            expires_at, value = item
            if time.monotonic() > expires_at:
                del self._store[key]
                return None
            return dict(value)

    def set(self, key: str, value: Dict[str, Any]) -> None:
        if self.ttl_seconds <= 0:
            return
        with self._lock:
            self._store[key] = (time.monotonic() + self.ttl_seconds, dict(value))

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


class ServerlessToolsClient:
    """Invoca Azure Functions HTTP o fallback local determinista (para CI/tests)."""

    def __init__(self, settings=None, cache: Optional[TTLCache] = None):
        self.settings = settings or get_settings()
        self.cache = cache or TTLCache(ttl_seconds=self.settings.tool_cache_ttl_seconds)
        self._local_repo = None
        self._local_workflows: Dict[str, Dict[str, Any]] = {}

    @property
    def mode(self) -> str:
        configured = (self.settings.serverless_mode or "auto").lower()
        if configured == "local_fallback":
            return "local_fallback"
        if configured == "azure" or self.settings.azure_functions_base_url:
            return "azure"
        return "local_fallback"

    def _get_local_repo(self):
        if self._local_repo is None:
            _ensure_shared_functions_on_path()
            from shared.storage import KhronosTableRepository

            self._local_repo = KhronosTableRepository(in_memory=True)
        return self._local_repo

    def _invoke_local(
        self, method: str, path: str, payload: Optional[Dict[str, Any]], trace_id: str
    ) -> Tuple[int, Dict[str, Any]]:
        _ensure_shared_functions_on_path()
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

        repo = self._get_local_repo()
        data = payload or {}

        if path == "/api/tools/catalog":
            return handle_get_catalog(data, repo, trace_id)
        if path == "/api/tools/faq":
            return handle_get_faq(data, repo, trace_id)
        if path == "/api/tools/quote":
            return handle_calculate_quote(data, repo, trace_id)
        if path == "/api/tools/orders" and method == "POST":
            return handle_create_order(data, repo, trace_id)
        if path.startswith("/api/tools/orders/") and method == "GET":
            order_id = path.rsplit("/", 1)[-1]
            return handle_get_order(order_id, repo, trace_id)
        if path == "/api/workflows/order-fulfillment" and method == "POST":
            order_id = str(data.get("order_id", ""))
            instance_id = f"fulfill-{order_id}"
            if instance_id in self._local_workflows:
                return 200, {**self._local_workflows[instance_id], "idempotent_replay": True}
            stock_reserved = False
            try:
                wf_payload = activity_validate_order(data, repo)
                wf_payload = activity_reserve_inventory(wf_payload, repo)
                stock_reserved = True
                wf_payload = activity_verify_payment(wf_payload, repo)
                final_out = activity_send_notification(wf_payload, repo)
                record = {
                    "ok": True,
                    "idempotent_replay": False,
                    "instance_id": instance_id,
                    "order_id": order_id,
                    "runtime_status": "Completed",
                    "custom_status": "COMPLETED",
                    "output": final_out,
                    "trace_id": trace_id,
                }
                self._local_workflows[instance_id] = record
                return 202, record
            except Exception as exc:
                comp = (
                    activity_compensate_order({"order_id": order_id, "reason": str(exc)}, repo)
                    if stock_reserved
                    else {"order_id": order_id, "status": "FAILED", "stock_restored": False}
                )
                record = {
                    "ok": True,
                    "idempotent_replay": False,
                    "instance_id": instance_id,
                    "order_id": order_id,
                    "runtime_status": "Completed",
                    "custom_status": "COMPENSATED" if stock_reserved else "FAILED",
                    "output": {**comp, "error": str(exc)},
                    "trace_id": trace_id,
                }
                self._local_workflows[instance_id] = record
                return 202, record
        if path.startswith("/api/workflows/order-fulfillment/") and method == "GET":
            instance_id = path.rsplit("/", 1)[-1]
            wf = self._local_workflows.get(instance_id)
            if not wf:
                return 404, {"ok": False, "error": {"code": "ERR_ORDER_NOT_FOUND", "message": "No encontrada"}}
            return 200, wf

        return 404, {"ok": False, "error": {"code": "ERR_INTERNAL", "message": f"Ruta no soportada: {path}"}}

    def _invoke_http(
        self, method: str, path: str, payload: Optional[Dict[str, Any]], trace_id: str
    ) -> Tuple[int, Dict[str, Any]]:
        base = self.settings.azure_functions_base_url.rstrip("/")
        url = f"{base}{path}"
        headers = {
            "Content-Type": "application/json",
            "X-Trace-Id": trace_id,
        }
        if self.settings.azure_functions_key:
            headers["x-functions-key"] = self.settings.azure_functions_key

        last_exc: Optional[Exception] = None
        for attempt in range(3):
            try:
                with httpx.Client(timeout=15.0) as client:
                    if method == "GET":
                        resp = client.get(url, headers=headers)
                    else:
                        resp = client.post(url, headers=headers, json=payload or {})
                try:
                    data = resp.json()
                except Exception:
                    data = {"ok": False, "error": {"code": "ERR_INTERNAL", "message": resp.text}}
                if resp.status_code >= 500 and attempt < 2:
                    time.sleep(0.4 * (2**attempt))
                    continue
                return resp.status_code, data
            except Exception as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(0.4 * (2**attempt))

        return 503, {
            "ok": False,
            "error": {"code": "ERR_INTERNAL", "message": f"Fallo de conexión serverless: {last_exc}"},
            "trace_id": trace_id,
        }

    def call_tool(
        self,
        tool_name: str,
        method: str,
        path: str,
        payload: Optional[Dict[str, Any]] = None,
        cacheable: bool = False,
        trace_id: str = "",
    ) -> Dict[str, Any]:
        tid = trace_id or str(uuid.uuid4())
        metrics = get_metrics_registry()
        cache_key = f"{tool_name}:{json.dumps(payload or {}, sort_keys=True)}" if cacheable else ""

        start = time.perf_counter()
        if cacheable:
            cached = self.cache.get(cache_key)
            if cached is not None:
                latency_ms = (time.perf_counter() - start) * 1000.0
                metrics.record_tool_call(tool_name, latency_ms, success=True, cache_hit=True, trace_id=tid)
                log_event("tool_cache_hit", trace_id=tid, tool=tool_name, latency_ms=round(latency_ms, 2))
                return {**cached, "cache_hit": True}

        if self.mode == "azure":
            status_code, data = self._invoke_http(method, path, payload, tid)
        else:
            status_code, data = self._invoke_local(method, path, payload, tid)

        latency_ms = (time.perf_counter() - start) * 1000.0
        success = 200 <= status_code < 300 and bool(data.get("ok", True))
        error_code = "" if success else str((data.get("error") or {}).get("code", f"HTTP_{status_code}"))

        metrics.record_tool_call(
            tool_name,
            latency_ms,
            success=success,
            cache_hit=False,
            trace_id=tid,
            error_code=error_code,
        )
        log_event(
            "tool_invocation",
            trace_id=tid,
            level="INFO" if success else "WARNING",
            tool=tool_name,
            mode=self.mode,
            status_code=status_code,
            success=success,
            latency_ms=round(latency_ms, 2),
            error_code=error_code,
        )

        if success and cacheable:
            self.cache.set(cache_key, data)

        return data


_client_singleton: Optional[ServerlessToolsClient] = None


def get_serverless_client() -> ServerlessToolsClient:
    global _client_singleton
    if _client_singleton is None:
        _client_singleton = ServerlessToolsClient()
    return _client_singleton


def reset_serverless_client(client: Optional[ServerlessToolsClient] = None) -> None:
    global _client_singleton
    _client_singleton = client
