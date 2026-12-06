"""Observabilidad estructurada JSON, métricas de KPIs (Proyecto 3) y exportación opcional a Azure Monitor."""
from __future__ import annotations

import json
import logging
import math
import os
import re
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional


_SECRET_KEYS = ("key", "token", "secret", "password", "connection_string", "authorization")
_telemetry_configured = False
_logger = logging.getLogger("khronos.agent")


def configure_observability(appinsights_conn_str: str = "") -> None:
    """Configura logging JSON en stdout y, si está presente, OpenTelemetry para Azure Monitor."""
    global _telemetry_configured
    if _telemetry_configured:
        return
    _logger.setLevel(logging.INFO)
    if not _logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        _logger.addHandler(handler)
        _logger.propagate = False

    if appinsights_conn_str:
        try:
            from azure.monitor.opentelemetry import configure_azure_monitor

            configure_azure_monitor(connection_string=appinsights_conn_str)
            log_event("observability_azure_monitor_enabled", trace_id="system")
        except Exception as exc:
            log_event("observability_azure_monitor_fallback", trace_id="system", reason=str(exc))
    _telemetry_configured = True


def _sanitize(obj: Any) -> Any:
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            if any(s in str(k).lower() for s in _SECRET_KEYS):
                cleaned[k] = "***REDACTED***"
            else:
                cleaned[k] = _sanitize(v)
        return cleaned
    if isinstance(obj, list):
        return [_sanitize(item) for item in obj]
    if isinstance(obj, str):
        return re.sub(r"(AccountKey|SharedAccessKey|api-key)=[^;\s]+", r"\1=***REDACTED***", obj)
    return obj


def log_event(event: str, trace_id: str = "", level: str = "INFO", **fields: Any) -> None:
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "event": event,
        "trace_id": trace_id or "none",
        **_sanitize(fields),
    }
    line = json.dumps(payload, ensure_ascii=False, default=str)
    if level == "ERROR":
        _logger.error(line)
    elif level == "WARNING":
        _logger.warning(line)
    else:
        _logger.info(line)


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


class MetricsRegistry:
    """Almacén en memoria thread-safe para los 5 KPIs obligatorios y costos FinOps."""

    # Precios referenciales USD por 1M tokens (Azure OpenAI GPT-4o vs GPT-4o mini)
    MAIN_INPUT_USD_PER_1K = 0.0025
    MAIN_OUTPUT_USD_PER_1K = 0.0100
    SMALL_INPUT_USD_PER_1K = 0.00015
    SMALL_OUTPUT_USD_PER_1K = 0.00060

    def __init__(self):
        self._lock = threading.RLock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._tasks_total = 0
            self._tasks_succeeded = 0
            self._task_latencies_ms: List[float] = []
            self._task_steps: List[int] = []
            self._errors_detected_and_handled = 0
            self._guardrail_blocks = 0
            self._hallucinations_caught = 0
            self._tools: Dict[str, Dict[str, Any]] = {}
            self._tokens = {
                "main_input": 0,
                "main_output": 0,
                "small_input": 0,
                "small_output": 0,
            }
            self._audit_trail: Deque[Dict[str, Any]] = deque(maxlen=50)

    def record_tool_call(
        self,
        tool_name: str,
        latency_ms: float,
        success: bool,
        cache_hit: bool = False,
        trace_id: str = "",
        error_code: str = "",
    ) -> None:
        with self._lock:
            entry = self._tools.setdefault(
                tool_name,
                {"calls": 0, "successes": 0, "errors": 0, "cache_hits": 0, "latencies_ms": []},
            )
            entry["calls"] += 1
            if success:
                entry["successes"] += 1
            else:
                entry["errors"] += 1
                self._errors_detected_and_handled += 1
            if cache_hit:
                entry["cache_hits"] += 1
            entry["latencies_ms"].append(round(latency_ms, 2))
            self._audit_trail.append(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "type": "tool_call",
                    "trace_id": trace_id,
                    "tool": tool_name,
                    "success": success,
                    "cache_hit": cache_hit,
                    "latency_ms": round(latency_ms, 2),
                    "error_code": error_code,
                }
            )

    def record_tokens(self, model_tier: str, input_tokens: int, output_tokens: int) -> None:
        with self._lock:
            prefix = "small" if model_tier == "small" else "main"
            self._tokens[f"{prefix}_input"] += max(0, int(input_tokens))
            self._tokens[f"{prefix}_output"] += max(0, int(output_tokens))

    def record_guardrail_event(self, kind: str, trace_id: str = "") -> None:
        with self._lock:
            self._errors_detected_and_handled += 1
            if kind == "hallucination":
                self._hallucinations_caught += 1
            else:
                self._guardrail_blocks += 1
            self._audit_trail.append(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "type": f"guardrail_{kind}",
                    "trace_id": trace_id,
                }
            )

    def record_task(
        self,
        trace_id: str,
        success: bool,
        latency_ms: float,
        steps: int,
        tool_calls: int,
        tool_errors: int,
        hallucination_detected: bool,
        handoff: bool,
    ) -> None:
        with self._lock:
            self._tasks_total += 1
            if success:
                self._tasks_succeeded += 1
            self._task_latencies_ms.append(round(latency_ms, 2))
            self._task_steps.append(max(1, int(steps)))
            self._audit_trail.append(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "type": "agent_task",
                    "trace_id": trace_id,
                    "success": success,
                    "latency_ms": round(latency_ms, 2),
                    "steps": steps,
                    "tool_calls": tool_calls,
                    "tool_errors": tool_errors,
                    "hallucination_detected": hallucination_detected,
                    "handoff": handoff,
                }
            )

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            total_calls = sum(v["calls"] for v in self._tools.values())
            total_ok = sum(v["successes"] for v in self._tools.values())
            total_cache_hits = sum(v["cache_hits"] for v in self._tools.values())

            tool_breakdown: Dict[str, Any] = {}
            for name, v in self._tools.items():
                lats = v["latencies_ms"]
                tool_breakdown[name] = {
                    "calls": v["calls"],
                    "successes": v["successes"],
                    "errors": v["errors"],
                    "cache_hits": v["cache_hits"],
                    "success_rate": round(v["successes"] / v["calls"], 4) if v["calls"] else 1.0,
                    "avg_latency_ms": round(sum(lats) / len(lats), 2) if lats else 0.0,
                    "p95_latency_ms": _percentile(lats, 95),
                }

            est_cost_usd = (
                (self._tokens["main_input"] / 1000.0) * self.MAIN_INPUT_USD_PER_1K
                + (self._tokens["main_output"] / 1000.0) * self.MAIN_OUTPUT_USD_PER_1K
                + (self._tokens["small_input"] / 1000.0) * self.SMALL_INPUT_USD_PER_1K
                + (self._tokens["small_output"] / 1000.0) * self.SMALL_OUTPUT_USD_PER_1K
            )

            return {
                "kpis": {
                    "task_success_rate": round(self._tasks_succeeded / self._tasks_total, 4)
                    if self._tasks_total
                    else 1.0,
                    "tool_call_success_rate": round(total_ok / total_calls, 4)
                    if total_calls
                    else 1.0,
                    "resolution_latency_ms": {
                        "avg": round(sum(self._task_latencies_ms) / len(self._task_latencies_ms), 2)
                        if self._task_latencies_ms
                        else 0.0,
                        "p50": _percentile(self._task_latencies_ms, 50),
                        "p95": _percentile(self._task_latencies_ms, 95),
                    },
                    "avg_steps_per_task": round(sum(self._task_steps) / len(self._task_steps), 2)
                    if self._task_steps
                    else 0.0,
                    "errors_detected_and_handled": self._errors_detected_and_handled,
                },
                "counters": {
                    "tasks_total": self._tasks_total,
                    "tasks_succeeded": self._tasks_succeeded,
                    "tool_calls_total": total_calls,
                    "tool_cache_hits": total_cache_hits,
                    "guardrail_blocks": self._guardrail_blocks,
                    "hallucinations_caught": self._hallucinations_caught,
                },
                "tools": tool_breakdown,
                "finops": {
                    **self._tokens,
                    "estimated_cost_usd": round(est_cost_usd, 6),
                },
                "recent_audit_trail": list(self._audit_trail)[-20:],
            }


_global_metrics = MetricsRegistry()


def get_metrics_registry() -> MetricsRegistry:
    return _global_metrics
