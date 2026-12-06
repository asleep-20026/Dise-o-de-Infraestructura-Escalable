# Diagrama de Arquitectura: Nodos en LangGraph (Proyecto 3 — Serverless + Durable Workflows)

Este documento detalla el flujo de ejecución (`StateGraph`) evolucionado para la plataforma agéntica **Khronos**, integrando 5 Tools Serverless en Azure Functions, estrategia FinOps *Small-First*, recorte de contexto, límite de pasos ReAct y orquestación Saga con Azure Durable Functions.

## 📊 Representación Gráfica (Mermaid)

```mermaid
flowchart TD
    START((START))
    IC["Intent Classifier Node<br/>Input Guardrail (Small-First)"]
    ASSISTANT["Assistant Node<br/>LLM ReAct + Context Trim (max 16 msgs)"]
    TOOLS["Tools Node (5 Azure Functions)<br/>Catalog & FAQ (TTL Cache) | Quote | Order | Fulfillment"]
    DF["Azure Durable Functions<br/>Saga Order Fulfillment + Retry"]
    OG["Output Guardrail Node<br/>LLM-as-a-Judge (Small-First)"]
    END_NODE((END))

    START --> IC
    IC -- "rechazado / handoff" --> END_NODE
    IC -- "NORMAL" --> ASSISTANT

    ASSISTANT -- "tool_calls && steps < 8" --> TOOLS
    TOOLS --> ASSISTANT
    TOOLS -. "action=start/status" .-> DF

    ASSISTANT -- "respuesta final o steps >= 8" --> OG
    OG -- "SEGURO / ALERTA" --> END_NODE
```

## 🧩 Descripción de Nodos y Enrutamiento

### 1. Intent Classifier Node (`Small-First`)
- **Función:** Primera barrera de seguridad usando el modelo ligero (`get_small_llm()`, `temperature=0.0`, `max_tokens=64`). Detecta `EXPLICIT_HANDOFF`, `VIOLENCE`, `PROMPT_INJECTION`, `EVASION` y `REPETITIVE`.
- **Observabilidad:** Emite eventos `input_guardrail_triggered` y actualiza `MetricsRegistry`.

### 2. Assistant Node (`ReAct` + Context Window Trimming)
- **Función:** Ejecuta el razonamiento principal con `SYSTEM_PROMPT` y recorta el historial (`trim_conversation_window`) a `16` mensajes sin romper pares `AIMessage(tool_calls) + ToolMessage`.
- **Control de profundidad:** Incrementa `react_steps`; si alcanza `AGENT_MAX_REACT_STEPS` (`8`), `route_assistant` corta el ciclo hacia `output_guardrail` para prevenir bucles infinitos.

### 3. Tools Node (5 Tools Serverless en Azure Functions)
1. `check_inventory`: `POST /api/tools/catalog` (con **caché TTL 120s**).
2. `get_faq_and_policies`: `POST /api/tools/faq` (con **caché TTL 120s**).
3. `calculate_shipping_quote`: `POST /api/tools/quote` (tarifas Lima Zonas 1/2/3 y Provincia Olva Courier).
4. `create_order`: `POST /api/tools/orders` (registro **idempotente** mediante `idempotency_key`).
5. `manage_order_fulfillment`: `POST /api/workflows/order-fulfillment` y `GET /api/tools/orders/{order_id}` (disparo/consulta de **Azure Durable Functions** con patrón Saga).

### 4. Output Guardrail Node (`LLM-as-a-Judge` `Small-First`)
- **Función:** Cruza la respuesta final contra los `ToolMessage` del turno actual; ante datos inventados añade la alerta de verificación y registra `hallucination_detected` en `/api/metrics`.
