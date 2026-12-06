"""Benchmark de carga concurrente y prueba E2E real contra Azure Functions (+ Azure OpenAI si disponible)."""
from __future__ import annotations

import asyncio
import json
import math
import os
import statistics
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
load_dotenv(ROOT / "agent-chat" / ".env")

AGENT_DIR = ROOT / "agent-chat"
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))


def _pct(vals: List[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = max(0, min(len(s) - 1, math.ceil((p / 100.0) * len(s)) - 1))
    return round(s[idx], 2)


async def benchmark_endpoint(
    client: httpx.AsyncClient,
    name: str,
    method: str,
    url: str,
    headers: Dict[str, str],
    json_payload: Dict[str, Any] | None,
    total_requests: int = 20,
    concurrency: int = 5,
) -> Dict[str, Any]:
    sem = asyncio.Semaphore(concurrency)
    latencies: List[float] = []
    ok_count = 0
    errors = 0

    async def one_call():
        nonlocal ok_count, errors
        async with sem:
            t0 = time.perf_counter()
            try:
                if method == "GET":
                    resp = await client.get(url, headers=headers)
                else:
                    resp = await client.post(url, headers=headers, json=json_payload)
                dt = (time.perf_counter() - t0) * 1000.0
                latencies.append(dt)
                if 200 <= resp.status_code < 300:
                    ok_count += 1
                else:
                    errors += 1
            except Exception:
                latencies.append((time.perf_counter() - t0) * 1000.0)
                errors += 1

    await asyncio.gather(*(one_call() for _ in range(total_requests)))
    return {
        "endpoint": name,
        "requests": total_requests,
        "concurrency": concurrency,
        "successes": ok_count,
        "errors": errors,
        "success_rate": round(ok_count / total_requests, 4),
        "avg_ms": round(statistics.mean(latencies), 2) if latencies else 0.0,
        "p50_ms": _pct(latencies, 50),
        "p95_ms": _pct(latencies, 95),
        "min_ms": round(min(latencies), 2) if latencies else 0.0,
        "max_ms": round(max(latencies), 2) if latencies else 0.0,
    }


async def poll_workflow(
    client: httpx.AsyncClient, base_url: str, headers: Dict[str, str], instance_id: str, timeout_s: int = 60
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout_s:
        resp = await client.get(f"{base_url}/api/workflows/order-fulfillment/{instance_id}", headers=headers)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("runtime_status") in ("Completed", "Failed", "Terminated"):
                data["total_workflow_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                return data
        await asyncio.sleep(1.5)
    return {"runtime_status": "TIMEOUT", "instance_id": instance_id}


async def run_all() -> Dict[str, Any]:
    base_url = os.getenv("AZURE_FUNCTIONS_BASE_URL", "").rstrip("/")
    func_key = os.getenv("AZURE_FUNCTIONS_KEY", "")
    if not base_url or not func_key:
        raise RuntimeError("Faltan AZURE_FUNCTIONS_BASE_URL o AZURE_FUNCTIONS_KEY para ejecutar el benchmark live.")

    headers = {"x-functions-key": func_key, "Content-Type": "application/json"}
    results: Dict[str, Any] = {
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "function_app_url": base_url,
        "load_tests": [],
        "durable_workflows": {},
        "agent_live_e2e": {},
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        # Warmup + Seed
        await client.get(f"{base_url}/api/health")
        await client.post(f"{base_url}/api/tools/seed", headers=headers, json={"overwrite": False})

        results["load_tests"].append(
            await benchmark_endpoint(
                client, "health", "GET", f"{base_url}/api/health", {}, None, total_requests=25, concurrency=5
            )
        )
        results["load_tests"].append(
            await benchmark_endpoint(
                client, "tools_catalog", "POST", f"{base_url}/api/tools/catalog", headers, {"query": "magica"}, total_requests=25, concurrency=5
            )
        )
        results["load_tests"].append(
            await benchmark_endpoint(
                client, "tools_faq", "POST", f"{base_url}/api/tools/faq", headers, {"query": "envio pago"}, total_requests=25, concurrency=5
            )
        )
        results["load_tests"].append(
            await benchmark_endpoint(
                client,
                "tools_quote",
                "POST",
                f"{base_url}/api/tools/quote",
                headers,
                {"product_id": "PROD-003", "district": "Surco", "quantity": 1},
                total_requests=25,
                concurrency=5,
            )
        )

        # Idempotencia + Durable Happy Path
        idem_ok = f"bench-ok-{uuid.uuid4().hex[:8]}"
        o_payload = {
            "customer_phone": "51999888777",
            "product_id": "PROD-003",
            "quantity": 1,
            "district": "Surco",
            "address": "Av. Caminos del Inca 450",
            "idempotency_key": idem_ok,
        }
        r_o1 = await client.post(f"{base_url}/api/tools/orders", headers=headers, json=o_payload)
        r_o2 = await client.post(f"{base_url}/api/tools/orders", headers=headers, json=o_payload)
        order_ok_id = r_o1.json()["order"]["order_id"]

        wf_start = await client.post(
            f"{base_url}/api/workflows/order-fulfillment",
            headers=headers,
            json={"order_id": order_ok_id, "payment_reference": "YAPE-BENCH-001"},
        )
        wf_ok = await poll_workflow(client, base_url, headers, wf_start.json()["instance_id"])

        # Durable Saga Rollback (fallo permanente de pago)
        idem_fail = f"bench-fail-{uuid.uuid4().hex[:8]}"
        o_fail = await client.post(
            f"{base_url}/api/tools/orders",
            headers=headers,
            json={**o_payload, "idempotency_key": idem_fail},
        )
        order_fail_id = o_fail.json()["order"]["order_id"]
        wf_fail_start = await client.post(
            f"{base_url}/api/workflows/order-fulfillment",
            headers=headers,
            json={"order_id": order_fail_id, "payment_reference": "YAPE-FAIL", "simulate_payment_failure": True},
        )
        wf_fail = await poll_workflow(client, base_url, headers, wf_fail_start.json()["instance_id"])

        results["durable_workflows"] = {
            "idempotency_verified": (
                r_o1.json().get("idempotent_replay") is False
                and r_o2.json().get("idempotent_replay") is True
                and order_ok_id == r_o2.json()["order"]["order_id"]
            ),
            "happy_path": {
                "order_id": order_ok_id,
                "runtime_status": wf_ok.get("runtime_status"),
                "output_status": (wf_ok.get("output") or {}).get("status"),
                "duration_ms": wf_ok.get("total_workflow_ms"),
            },
            "saga_compensation": {
                "order_id": order_fail_id,
                "runtime_status": wf_fail.get("runtime_status"),
                "output_status": (wf_fail.get("output") or {}).get("status"),
                "stock_restored": (wf_fail.get("output") or {}).get("stock_restored"),
                "duration_ms": wf_fail.get("total_workflow_ms"),
            },
        }

    # Benchmark de Caché TTL en el cliente del orquestador + Prueba E2E con Azure OpenAI real
    from src.infrastructure.observability.telemetry import get_metrics_registry
    from src.infrastructure.output.serverless_client import get_serverless_client, reset_serverless_client
    from src.application.services.chatbot_orchestrator import ChatbotOrchestrator

    os.environ["SERVERLESS_MODE"] = "azure"
    os.environ["USE_MEMORY_CHECKPOINTER"] = "true"
    get_metrics_registry().reset()
    reset_serverless_client(None)
    sc = get_serverless_client()

    t_cold = time.perf_counter()
    sc.call_tool("check_inventory", "POST", "/api/tools/catalog", {"query": "corazon"}, cacheable=True, trace_id="cache-1")
    cold_ms = round((time.perf_counter() - t_cold) * 1000.0, 2)

    t_warm = time.perf_counter()
    warm_res = sc.call_tool("check_inventory", "POST", "/api/tools/catalog", {"query": "corazon"}, cacheable=True, trace_id="cache-2")
    warm_ms = round((time.perf_counter() - t_warm) * 1000.0, 2)
    results["cache_benchmark"] = {
        "cold_azure_ms": cold_ms,
        "warm_cache_ms": warm_ms,
        "cache_hit": bool(warm_res.get("cache_hit")),
        "speedup_factor": round(cold_ms / max(warm_ms, 0.01), 1),
    }

    try:
        orch = ChatbotOrchestrator(use_memory_saver=True)
        thread_id = f"live-bench-{uuid.uuid4().hex[:6]}"
        r1 = await orch.ainvoke_with_metadata(
            "Hola, quiero cotizar 1 taza mágica de 11 oz asa corazón para Surco en Av. Benavides 1230 frente al parque.",
            thread_id=thread_id,
        )
        results["agent_live_e2e"] = {
            "status": "ok",
            "steps": r1["steps"],
            "tool_calls": r1["tool_calls"],
            "tool_errors": r1["tool_errors"],
            "hallucination_detected": r1["hallucination_detected"],
            "latency_ms": r1["latency_ms"],
            "metrics_snapshot": get_metrics_registry().snapshot()["kpis"],
        }
    except Exception as exc:
        results["agent_live_e2e"] = {"status": "error", "error": str(exc)}

    out_path = ROOT / "tests" / "load" / "benchmark_results.json"
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return results


if __name__ == "__main__":
    asyncio.run(run_all())
