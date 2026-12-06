# PROYECTO 3 – Arquitectura de Agentes con Serverless y Tools
## "LLM Agentic Architecture with Serverless Tools Integration" — Plataforma Khronos

**Curso:** Diseño de Infraestructura Escalable — BSG Institute  
**Profesor:** Msc, PgP, Andrés Felipe Rojas Parra  
**Nivel:** Avanzado | **Modalidad:** LLM Agents + Azure Serverless + Tool-Calling + Durable Workflows  
**Fecha de verificación en vivo:** 2026-12-05 (`eastus2`)

---

## Matriz de Cumplimiento (12 Pasos Formales — 100 Puntos)

| # | Componente del Proyecto | Implementación Verificada en el Repositorio | Puntaje |
|---|---|---|---|
| 1 | **Definición del Caso de Uso y KPIs** | Agente de Ventas, Inventario y Logística de Pedidos (**Khronos**), flujos completos, contratos JSON y 5 KPIs instrumentados en vivo | **10** |
| 2 | **Selección del Modelo + Infraestructura** | Azure OpenAI (`gpt-5.1-prospectora`) + Small-First (`max_tokens=64`, `T=0.0` / `AZURE_OPENAI_SMALL_DEPLOYMENT_NAME`) + Ollama local | **10** |
| 3 | **Patrón de Diseño LLM (ReAct / Agentic)** | LangGraph `StateGraph`: ReAct + Input/Output Guardrails + Memory (`CosmosDBSaver` / `DynamoDBSaver` vía Puerto) + LLM-as-a-Judge + Max Steps (`8`) | **10** |
| 4 | **Docker / Contenerización** | 3 Dockerfiles multi-stage (`python:3.12-slim`, `nginxinc/nginx-unprivileged:alpine`), `non-root`, `HEALTHCHECK`, **ACR (`acrkhronosp35f98`)** y **Azure Container Apps** | **8** |
| 5 | **Tooling Serverless** | Azure Functions v4 (`DFApp` Python 3.12, Flex Consumption en `eastus2`), 5 endpoints HTTP con contratos Pydantic JSON e idempotencia | **8** |
| 6 | **Arquitectura de la Solución** | Arquitectura Hexagonal + Microservicios + Azure Functions + Durable Functions + Key Vault + Application Insights (diagramas Mermaid) | **10** |
| 7 | **Diseño del Conjunto de Tools** | 5 tools formales (`check_inventory`, `get_faq_and_policies`, `calculate_shipping_quote`, `create_order`, `manage_order_fulfillment`) + `/api/agent/tools-schema` | **10** |
| 8 | **Workflows Serverless** | Azure Durable Functions (`order_fulfillment_orchestrator`) con `RetryOptions` exponencial y **Patrón Saga** (compensación automática de stock) | **6** |
| 9 | **CI/CD Completo** | `.github/workflows/ci-cd.yml`: `pytest` offline, Docker multi-stage + Trivy (`HIGH,CRITICAL`) y deploy OIDC a **Azure Functions** + **ACR / Container Apps** | **6** |
| 10 | **Optimización de Costos y Performance** | FinOps: Small-First, Caché TTL (`120s`, **25,797.5x** speedup), recorte de contexto (`16` msgs), límite ReAct (`8`) y tabla comparativa cuantitativa | **7** |
| 11 | **Observabilidad, Logs y Auditoría** | Logs JSON sanitizados con `trace_id`, `/api/metrics` (5 KPIs + auditoría) y `azure-monitor-opentelemetry` hacia Application Insights | **7** |
| 12 | **Documentación Final, Seguridad, HA/DR y Pruebas** | `README.md`, `docs/GUIA_USUARIO.md`, `docs/GUIA_ADMINISTRADOR.md`, `docs/REPORTE_PRUEBAS_E2E.md`, Bicep/PS IaC y `pytest` (`20/20` offline, `29/29` E2E live verificado) | **8** |

---

## 1. Definición Avanzada del Caso de Uso y KPIs

### 1.1 Escenario Real: Agente Comercial, Inventario y Logística "Khronos"
**Khronos** es una tienda 100% online en Perú especializada en tazas personalizadas. El agente inteligente **KhronosGen** automatiza el ciclo completo de preventa, cotización logística, registro idempotente de pedidos y activación de fulfillment:

- **Usuarios objetivo:**
  - *Clientes finales* vía WhatsApp Cloud API y API REST (`/api/agent/chat`).
  - *Asesores humanos* vía Admin Dashboard (Angular 22 + WebSockets) para validación final de diseño personalizado y casos escalados (*human handoff*).
  - *Operadores/Administradores* vía `/api/metrics` y Azure Application Insights.
- **Flujo completo de tareas del agente:**
  1. Validación de Términos y Condiciones (en canal WhatsApp).
  2. Clasificación de seguridad (*Input Guardrail*) para filtrar *prompt injection*, violencia, spam repetitivo o derivación explícita.
  3. Razonamiento **ReAct**: consulta catálogo (`check_inventory`, sin exponer IDs internos `PROD-xxx` al cliente) y políticas (`get_faq_and_policies`).
  4. Cotización logística exacta (`calculate_shipping_quote`) con tarifa por zona (Lima Zonas 1/2/3 o Provincia vía Olva Courier), adelanto del 50% y próxima fecha de entrega (miércoles o sábado).
  5. Registro idempotente de orden (`create_order`) generando `ORD-YYYYMMDD-XXXXXX` y cuentas oficiales de pago (Yape/Plin/BCP).
  6. Ejecución del workflow multi-paso (`manage_order_fulfillment`) en Azure Durable Functions y **pausa automática a `human_handoff`** al recibir el comprobante para que el asesor/diseñador coordine el diseño personalizado.
  7. Auditoría anti-alucinación (*Output Guardrail*) antes de responder al usuario.
- **Límites del sistema:**
  - Máximo `8` iteraciones ReAct por turno (`AGENT_MAX_REACT_STEPS=8`).
  - Ventana de contexto acotada a `16` mensajes recientes (`AGENT_CONTEXT_WINDOW_MESSAGES=16`).
  - Sin recojo en tienda física; adelanto obligatorio del 50%; coordinación fina de diseño delegada al asesor humano tras el pago.
  - Rate limit de `60 req/min` por IP en `/api/agent/chat`.

### 1.2 KPIs Definidos e Instrumentados en `/api/metrics`

| KPI | Definición Operativa | Objetivo | Medición en Vivo (`MetricsRegistry` / Benchmark) |
|---|---|---|---|
| **Task Success Rate** | `%` de tareas completadas sin alucinación ni fallo no manejado | `>= 95%` | **100.0%** (`29/29` en `pytest` incluyendo `12/12` E2E Happy/Unhappy Path live con Azure OpenAI + Functions + Cosmos DB) |
| **Tool-Call Success Rate** | `%` de invocaciones HTTP/Durable exitosas (`2xx`) sobre total | `>= 95%` | **100.0%** en prueba de carga (`100/100` requests sobre 4 endpoints) y **100.0%** (`2/2`) en prueba E2E live |
| **Latencia de Resolución** | Tiempo E2E (`p50` / `p95`) por tool serverless y por turno agéntico | Tools `< 500 ms` (`p95`) | Tools HTTP `p50 = 147–150 ms`, `p95 = 306–611 ms`; Caché hit `0.04 ms`; Turno E2E completo `22.23 s` |
| **Pasos Promedio por Tarea** | Iteraciones del nodo `assistant` por solicitud | `<= 4` pasos | **3.0 pasos** (`check_inventory` → `calculate_shipping_quote` → respuesta final) |
| **Errores Detectados y Manipulados** | Guardrails + errores `4xx/5xx` de tools + compensaciones Saga capturadas | `100%` contenidos | `100%` contenidos (guardrails + `ERR_*` + Saga `COMPENSATED` restaurando stock) |

---

## 2. Selección del Modelo + Requerimientos de Infraestructura

### 2.1 Comparativa de Modelos Evaluados

| Criterio | Azure OpenAI (`gpt-5.1` / `gpt-4o`) — **Principal** | Azure OpenAI (`gpt-4o-mini`) — **Small-First** | Ollama (`qwen3-vl:8b`) — **Local/Dev** |
|---|---|---|---|
| **Razonamiento & ReAct** | Excelente en multi-step tool calling y seguimiento de 11 reglas | Suficiente para clasificación y validación binaria | Bueno para pruebas locales; menor precisión en esquemas complejos |
| **Soporte Tool-Calling** | Nativo JSON Schema estricto | Nativo JSON Schema | Soportado vía `langchain-ollama` |
| **Costo referencial (1k tokens)** | `$0.0025` input / `$0.0100` output | `$0.00015` input / `$0.00060` output (~16x menor) | `$0.00` (infraestructura local GPU/CPU) |
| **Latencia esperada** | `0.8s – 2.5s` por paso | `0.2s – 0.6s` por clasificación | `2s – 6s` según hardware |
| **Rol en Khronos** | Cerebro ReAct (`assistant_node`) | `intent_classifier_node` y `output_guardrail_node` | Modo `ENVIRONMENT=local` sin costo cloud |

**Justificación:** Se eligió **Azure OpenAI** por su soporte nativo de *tool-calling* estructurado, baja latencia regional y cumplimiento empresarial en Azure, combinado con una estrategia **Small-First** (`LLMFactory.get_small_llm()`) que reduce drásticamente el costo de los dos nodos auxiliares (`intent_classifier` y `output_guardrail`), mientras **Ollama** permite desarrollo local offline.

---

## 3. Patrón de Diseño LLM (Agentic)

### 3.1 Patrones Implementados
- **Patrón Principal:** **ReAct (Reason + Act) + Tool-Calling** implementado en LangGraph (`StateGraph`).
- **Patrones Complementarios:**
  1. **Guardrail Pattern (Input & Output):** `intent_classifier_node` bloquea *prompt injection*, violencia y spam con contadores progresivos hacia *human handoff*; `output_guardrail_node` valida fidelidad al contexto.
  2. **LLM-as-a-Judge:** `output_guardrail_node` audita la salida del asistente contra el `SYSTEM_PROMPT`, hasta los últimos `8` mensajes del cliente y hasta `6` `ToolMessage` etiquetados con `[tool_name]`.
  3. **Memory Pattern (Hexagonal Ports & Adapters):** Persistencia conversacional por `thread_id` seleccionable vía `PERSISTENCE_PROVIDER` entre **Azure Cosmos DB Serverless** (`CosmosDBSaver` en `cosmos-khronos-p3-5f98`), **Amazon DynamoDB** (`DynamoDBSaver`) o `MemorySaver` en pruebas, junto al puerto `ContactsRepositoryPort` (`CosmosDBContactsAdapter`, `DynamoDBContactsAdapter`, `InMemoryContactsAdapter`).
  4. **Small-First Routing & Context Trimming:** `trim_conversation_window()` preserva pares `AIMessage(tool_calls) + ToolMessage` sin superar `16` mensajes y `route_assistant` corta bucles en `max_react_steps = 8`.

### 3.2 Diagrama del Flujo ReAct en LangGraph

```mermaid
flowchart TD
    START((START)) --> IC["intent_classifier_node (Small-First)"]
    IC -- "EXPLICIT_HANDOFF / Bloqueo" --> END_NODE((END))
    IC -- "NORMAL" --> AST["assistant_node (ReAct + Context Trim)"]
    AST -- "tool_calls && steps < 8" --> TOOLS["ToolNode (5 Azure Functions + TTL Cache)"]
    TOOLS --> AST
    AST -- "Respuesta final o steps >= 8" --> OG["output_guardrail_node (LLM-as-a-Judge)"]
    OG -- "SEGURO / ALERTA" --> END_NODE
```

### 3.3 Trade-offs del Patrón ReAct + Guardrails
- **Ventaja:** Autonomía real para recuperarse de errores (comprobado en vivo: el agente falló una llamada `404` por ID aproximado, consultó `check_inventory`, obtuvo `PROD-003` y completó la cotización).
- **Costo/Latencia:** Cada ciclo ReAct + juez de salida agrega 1 llamada LLM (~`0.8–1.5s`). Se mitiga con límite `max_react_steps=8`, `small_llm` (`max_tokens=64`, `T=0.0`) y caché TTL en tools de lectura.
- **Riesgo conocido y mitigado (`v3`):** El juez estricto originalmente generaba falsos positivos cuando el asistente citaba reglas del *System Prompt* o temáticas personalizadas mencionadas en turnos previos; quedó mitigado inyectando literalmente `SYSTEM_PROMPT`, hasta 8 mensajes recientes del cliente y los `[tool_name]` en `output_guardrail_node`.

---

## 4. Contenerización con Docker y Seguridad de Imágenes

Todos los servicios cuentan con `Dockerfile` **multi-stage**, ejecución **non-root**, exclusión de secretos vía `.dockerignore` y `HEALTHCHECK`:

| Servicio | Base Builder | Base Producción | Usuario Non-Root | Healthcheck |
|---|---|---|---|---|
| `agent-chat` | `python:3.12-slim` (wheels) | `python:3.12-slim` | `appuser` (system UID) | `GET http://127.0.0.1:8000/health` |
| `inventory_microservice` | `python:3.12-slim` (wheels) | `python:3.12-slim` | `appuser` (system UID) | `GET http://127.0.0.1:8001/docs` |
| `admin-dashboard` | `node:22-alpine` | `nginxinc/nginx-unprivileged:alpine` | `nginx` (UID `101`) | `wget http://127.0.0.1:4200/` |

Además, `docker-compose.yml` aplica `security_opt: ["no-new-privileges:true"]` e inyecta variables y secretos desde entorno externo (sin valores embebidos en imagen). En `.github/workflows/ci-cd.yml` se ejecuta escaneo automático con **Trivy** (`CRITICAL,HIGH`).

---

## 5. Tooling Serverless (Azure Functions v4)

Desplegado realmente en **`https://func-khronos-p3-5f98.azurewebsites.net`** (`eastus2`, Python `3.12`, Plan Flex Consumption `FC1`), respaldado por **Azure Table Storage** (`stkhronosp35f98`):

- **Autenticación:** `AuthLevel.FUNCTION` (`x-functions-key`) en todas las tools y workflows; `AuthLevel.ANONYMOUS` únicamente en `GET /api/health`.
- **Contratos Pydantic v2 (`azure-functions/shared/schemas.py`):** Validación estricta de entrada y salidas JSON uniformes con `trace_id`.
- **Idempotencia:**
  - `POST /api/tools/orders` valida `idempotency_key` contra la tabla `KhronosIdempotency`; reintentos retornan `idempotent_replay: true` con el mismo `order_id` sin duplicar órdenes.
  - `POST /api/workflows/order-fulfillment` usa `instance_id = f"fulfill-{order_id}"`, evitando ejecuciones duplicadas.
  - `reserve_inventory_activity` verifica el flag `stock_reserved` antes de descontar inventario.

---

## 6. Arquitectura Lógica y Cloud del Sistema

```mermaid
flowchart LR
    U["Usuario (WhatsApp Cloud API / REST)"] --> ORQ["Container App: Orquestador FastAPI + LangGraph (ca-khronos-agent-p3-5f98)"]
    OPS["Asesor Humano"] --> ADM["Container App: Admin Dashboard Angular (ca-khronos-admin-p3-5f98)"]
    ADM <-->|"REST + WebSockets"| ORQ
    ACR["Azure Container Registry (acrkhronosp35f98)"] -.->|"Imágenes non-root"| ORQ
    ACR -.->|"Imagen nginx unprivileged"| ADM
    ORQ -->|"Small-First & ReAct"| AOAI["Azure OpenAI (LLM + Judge)"]
    ORQ -->|"Checkpoints & Contactos (Puerto Hexagonal)"| CDB["Azure Cosmos DB Serverless (cosmos-khronos-p3-5f98) / DynamoDB"]
    ORQ -->|"HTTPS + x-functions-key + X-Trace-Id"| AF["Azure Functions v4 (func-khronos-p3-5f98)"]
    AF -->|"5 Tools HTTP"| ATS["Azure Table Storage (stkhronosp35f98)"]
    AF -->|"Start / Query"| DF["Azure Durable Functions (KhronosOrderHub)"]
    DF -->|"Activities + Saga Rollback"| ATS
    AF -->|"Managed Identity (RBAC)"| KV["Azure Key Vault (kv-khronos-p3-5f98)"]
    ORQ -->|"OpenTelemetry"| AI["Application Insights (appi-khronos-p3-5f98)"]
    AF -->|"Host & Worker Telemetry"| AI
```

**Endpoints desplegados en vivo (`eastus2`):**
- **Admin Dashboard:** `https://ca-khronos-admin-p3-5f98.happyrock-123809cc.eastus2.azurecontainerapps.io`
- **Orquestador (`agent-chat`):** `https://ca-khronos-agent-p3-5f98.happyrock-123809cc.eastus2.azurecontainerapps.io`
- **Azure Functions + Durable:** `https://func-khronos-p3-5f98.azurewebsites.net`

**Flujo completo:** `Usuario → Orquestador (Input Guardrail + ReAct) → Azure OpenAI → Tool(s) Serverless (Azure Functions) → Durable Workflow (Saga) → Azure OpenAI (Output Guardrail) → Usuario`.

---

## 7. Diseño del Conjunto de Tools (5 APIs Serverless)

Disponibles dinámicamente vía `GET /api/agent/tools-schema`:

| # | Tool LangChain | Endpoint Azure Functions | Input Schema (Campos Clave) | Output Schema (Resumen) |
|---|---|---|---|---|
| 1 | `check_inventory` | `POST /api/tools/catalog` | `query`, `max_price?`, `capacity_oz?`, `only_in_stock` | `{ok, count, fallback_full_catalog, products[]}` |
| 2 | `get_faq_and_policies` | `POST /api/tools/faq` | `query` | `{ok, count, faqs[{id, pregunta, respuesta}]}` |
| 3 | `calculate_shipping_quote` | `POST /api/tools/quote` | `product_id`, `district`, `quantity`, `is_province` | `{ok, product, shipping{zone, courier, shipping_cost_pen}, pricing{total_pen, advance_50_percent_pen}, schedule}` |
| 4 | `create_order` | `POST /api/tools/orders` | `customer_phone`, `product_id`, `quantity`, `district`, `address`, `reference`, `idempotency_key` | `{ok, idempotent_replay, order{order_id, status, pricing}, payment_instructions}` |
| 5 | `manage_order_fulfillment` | `POST /api/workflows/order-fulfillment` / `GET .../orders/{id}` | `action` (`start`/`status`), `order_id`, `payment_reference` | `{ok, instance_id, runtime_status, output{status, tracking_code, stock_restored}}` |

### Catálogo Oficial de Códigos de Error

| Código | HTTP | Significado y Manejo por el Agente |
|---|---|---|
| `ERR_INVALID_PAYLOAD` | `400` | Parámetros inválidos según Pydantic; el LLM corrige argumentos |
| `ERR_PAYMENT_VALIDATION_FAILED` | `402` | Fallo de pago en workflow; dispara compensación Saga |
| `ERR_PRODUCT_NOT_FOUND` | `404` | Producto inexistente; el agente consulta `check_inventory` para obtener ID real |
| `ERR_ORDER_NOT_FOUND` | `404` | `order_id` o `instance_id` inexistente |
| `ERR_OUT_OF_STOCK` | `409` | Stock menor a `quantity`; el agente sugiere alternativas |
| `ERR_INVALID_DISTRICT` | `422` | Distrito no reconocido; devuelve lista sugerida para aclaración |
| `ERR_WORKFLOW_FAILED` / `ERR_INTERNAL` | `500` | Reintento exponencial en cliente HTTP / Durable `RetryOptions` |

### Ejemplo de Tool Schema JSON Expuesto al LLM (`GET /api/agent/tools-schema`)

```json
{
  "name": "create_order",
  "description": "Registra de forma idempotente un pedido confirmado y devuelve order_id y datos oficiales de pago.",
  "serverless_endpoint": "POST /api/tools/orders",
  "input_schema": {
    "type": "object",
    "required": ["customer_phone", "product_id", "district", "address", "idempotency_key"],
    "properties": {
      "customer_phone": { "type": "string", "description": "Teléfono o identificador del cliente (thread_id)." },
      "product_id": { "type": "string", "description": "ID del producto elegido (ej. 'PROD-003')." },
      "quantity": { "type": "integer", "minimum": 1, "maximum": 100, "default": 1 },
      "district": { "type": "string", "description": "Distrito o ciudad de entrega." },
      "address": { "type": "string", "description": "Dirección exacta (Av./Jr./Calle y número)." },
      "reference": { "type": "string", "default": "Sin referencia adicional" },
      "is_province": { "type": "boolean", "default": false },
      "idempotency_key": { "type": "string", "description": "Clave determinista única por intento de pedido." }
    }
  }
}
```

---

## 8. Administración de Workflows con Azure Durable Functions (Saga)

El orquestador `order_fulfillment_orchestrator` ejecuta 4 actividades secuenciales con `RetryOptions(first_retry=2000ms, max_attempts=3, backoff=2.0, timeout=30s)`:

```mermaid
stateDiagram-v2
    [*] --> ValidateOrder: "start_new(instance_id=fulfill-ORD)"
    ValidateOrder --> ReserveInventory: "OK"
    ValidateOrder --> Failed: "Error validación"
    ReserveInventory --> VerifyPayment: "Stock descontado (idempotente)"
    VerifyPayment --> VerifyPayment: "Retry exponencial (hasta 3 intentos)"
    VerifyPayment --> SendNotification: "Pago verificado"
    VerifyPayment --> CompensateSaga: "Fallo permanente (ERR_PAYMENT_VALIDATION_FAILED)"
    SendNotification --> Confirmed: "CONFIRMED + KHR-TRK-..."
    CompensateSaga --> Compensated: "Stock restaurado + COMPENSATED"
    Confirmed --> [*]
    Compensated --> [*]
    Failed --> [*]
```

---

## 9. CI/CD Completo y Gestión de Secretos / Seguridad

- **Pipeline (`.github/workflows/ci-cd.yml`):**
  1. `test-and-lint`: `compileall` + `pytest tests/unit tests/integration -m "not live_azure"` con cobertura.
  2. `docker-build-and-scan`: build multi-stage de las 3 imágenes + escaneo **Trivy** (`CRITICAL,HIGH`).
  3. `deploy-azure-functions`: autenticación **OIDC sin contraseñas** (`azure/login@v2`), remote build en Azure y smoke test HTTP en `/api/health`.
  4. `deploy-container-apps`: login OIDC + `az acr login` en `acrkhronosp35f98`, build/push `linux/amd64` de `agent-chat` y `admin-dashboard` (con `API_BASE_URL` y `WS_BASE_URL` apuntando al orquestador en Azure), `az containerapp update` en `ca-khronos-agent-p3-5f98` / `ca-khronos-admin-p3-5f98` y smoke tests HTTP.
- **Secretos e Identidad:** Cero claves en el repositorio (`.gitignore` excluye `.env`, `local.settings.json`, `*.zip`). En Azure, `kv-khronos-p3-5f98` almacena `FunctionAppHostKey` y `AppInsightsConnectionString` con acceso RBAC por **Managed Identity** (`Key Vault Secrets User`). En el orquestador, `API_ACCESS_KEY` protege endpoints administrativos y `telemetry.py` enmascara secretos en logs.

---

## 10. Optimización de Costos (FinOps) y Performance

### 10.1 Costos Unitarios y Comparativa de Escenarios

| Concepto | Tarifa Base Referencial | Impacto en Khronos |
|---|---|---|
| LLM Principal (`gpt-4o` / `gpt-5.1`) | `$0.0025` / 1k in, `$0.0100` / 1k out | Solo para razonamiento ReAct (~1,200 in + 250 out/turno = `$0.0055`/turno) |
| LLM Auxiliar (`gpt-4o-mini` Small-First) | `$0.00015` / 1k in, `$0.00060` / 1k out | Guardrails entrada + salida (~300 in + 15 out = `$0.000054`/turno) |
| Azure Functions (Flex Consumption) | `$0.20` / 1M ejecuciones + `$0.000026`/GB-s | Primeras 250k invocaciones gratuitas; costo marginal `~$0.00` hasta ~100k chats/mes |
| Azure Table Storage (`Standard_LRS`) | `$0.045`/GB + `$0.00036`/10k transacciones | `< $0.50`/mes para operaciones de catálogo, órdenes e idempotencia |

### 10.2 Proyección Mensual: Todo Modelo Grande vs Arquitectura Optimizada (Small-First + Caché TTL)

*Supuesto: 4 turnos por conversación, 2 guardrails por turno y 2 consultas de catálogo/FAQ por conversación.*

| Volumen Mensual | Sin Optimización (Solo Modelo Grande, sin Caché) | Con Small-First + Caché TTL (`120s`) + Context Trim | Ahorro Estimado |
|---|---|---|---|
| **1,000 chats/mes** | `~$34.00 / mes` | `~$22.50 / mes` | **~34%** |
| **10,000 chats/mes** | `~$340.00 / mes` | `~$224.00 / mes` | **~34%** |
| **100,000 chats/mes** | `~$3,405.00 / mes` | `~$2,245.00 / mes` | **~34% (~1,160 USD/mes ahorrados)** |

**Medición real del Caché TTL (`120s`) en Azure:**
- Llamada fría a `POST /api/tools/catalog` en Azure: **`1,031.90 ms`**.
- Llamada subsecuente desde caché TTL en el orquestador: **`0.04 ms`** (**aceleración de 25,797.5x** y 0 invocaciones serverless redundantes).

---

## 11. Observabilidad, Alta Disponibilidad (HA/DR) y Escalabilidad

### 11.1 Observabilidad Verificada en Vivo
- **Logs estructurados JSON:** Cada paso `react_step`, `tool_invocation`, `tool_cache_hit`, `input_guardrail_triggered`, `output_guardrail_hallucination` y `agent_task_completed` incluye `trace_id` correlacionado con el header HTTP `X-Trace-Id`.
- **Telemetría real capturada en `AppRequests` (Application Insights `appi-khronos-p3-5f98`):**
  - `tool_catalog`: `6/6` OK, promedio servidor `27.41 ms`
  - `tool_quote`: `6/6` OK, promedio servidor `24.46 ms`
  - `tool_faq`: `5/5` OK, promedio servidor `21.90 ms`
  - `tool_create_order`: `2/2` OK, promedio servidor `49.09 ms`
  - `start_order_fulfillment`: `1/1` OK, `730.21 ms`
  - `get_order_fulfillment_status`: `2/2` OK, `70.54 ms`

**Consultas KQL en Azure Application Insights / Log Analytics (`law-khronos-p3-5f98`):**
```kusto
AppRequests
| where TimeGenerated > ago(24h)
| summarize count=count(), ok=countif(Success == true), p95_ms=percentile(DurationMs, 95) by Name
| extend success_rate = round(todouble(ok) / count * 100, 2)
```
```kusto
union AppTraces, AppExceptions
| where TimeGenerated > ago(24h) and (Message contains "Orchestration" or Message contains "COMPENSATING")
| project TimeGenerated, SeverityLevel, Message
```

### 11.2 Escalabilidad, HA y Disaster Recovery
- **Escalado horizontal:** Azure Functions Flex Consumption escala hasta `40–100` instancias automáticas; el orquestador escala stateless apoyado en el **Puerto Hexagonal de Checkpointer** (`CosmosDBSaver` sobre Azure Cosmos DB Serverless `cosmos-khronos-p3-5f98`, intercambiable con `DynamoDBSaver`).
- **Objetivos DR:**
  - **RPO:** `< 15 min` (persistencia inmediata en Azure Table Storage y Azure Cosmos DB).
  - **RTO:** `< 10 min` (re-aprovisionamiento automatizado con `infra/main.bicep` / `infra/deploy_azure.ps1` + re-seed idempotente `/api/tools/seed` y seed `TazasProducts` en Cosmos DB).
  - **Recomendación Prod Crítica:** Migrar Storage de `Standard_LRS` a `Standard_GRS`/`ZRS`, habilitar geo-replicación multi-región en Cosmos DB y configurar *always-ready* = `1` en Flex Consumption para eliminar cold-starts de `~4.2s`.

---

## 12. Pruebas, Resultados Medidos y Riesgos

### 12.1 Resultados de la Suite `pytest` (`20/20` Offline Actual · `29/29 PASSED` en Ejecución Completa Live)

- **Unitarias (`tests/unit/` — 16 tests):**
  - `test_serverless_tools.py` (`4/4`), `test_durable_workflow.py` (`2/2`), `test_agent_nodes_and_finops.py` (`7/7`, incluyendo contexto multi-turno del juez y *handoff* automático tras pago), `test_hexagonal_persistence.py` (`3/3`).
- **Integración (`tests/integration/` — 3 tests):**
  - `test_e2e_langgraph_react_flow_and_rest_api`, `test_live_azure_functions_tools_and_durable_workflow` y `test_live_azure_cosmos_persistence_and_memory`.
- **End-to-End Happy Path & Unhappy Path (`tests/e2e/test_e2e_happy_unhappy_paths.py` — 12 tests):**
  - **6 Happy Path (`TC-E2E-HP-01`..`06`):** Jornada completa de 4 turnos en vivo con Azure OpenAI + Azure Functions + Cosmos DB (`69.99s`), FAQ + caché TTL, cotización Olva Courier, idempotencia de orden/workflow, recuperación ante fallo transitorio en Durable Functions y flujo WhatsApp con T&C + imagen real.
  - **6 Unhappy Path (`TC-E2E-UP-01`..`06`):** Bloqueo progresivo de *prompt injection*, derivación explícita / rechazo de T&C en WhatsApp, fallo permanente de pago con **Saga rollback** y restauración real de stock en Azure, validación de `ERR_*` (`422/404/409`), seguridad `401` + corte anti-bucle ReAct, consulta fuera de dominio en vivo y detección de alucinación.
  - Detalle completo en [docs/REPORTE_PRUEBAS_E2E.md](docs/REPORTE_PRUEBAS_E2E.md). *(Total del repositorio: `31` tests tras incorporar los 2 unitarios de `v3`/`v4`; suite offline CI `20/20` pasando al `100%`.)*

### 12.2 Resultados Reales de Carga y Workflows en Azure (`tests/load/benchmark_results.json`)

Ejecutado el `2026-12-05T23:29:38Z` con `25` peticiones por endpoint (`concurrencia = 5`, `100` peticiones totales):

| Endpoint Serverless | Requests | Éxito | Avg (ms) | P50 (ms) | P95 (ms) | Max (ms) |
|---|---|---|---|---|---|---|
| `GET /api/health` | 25 | **100%** (25/25) | `716.17` | `185.37` | `4301.29`* | `4551.40`* |
| `POST /api/tools/catalog` | 25 | **100%** (25/25) | `200.37` | `149.41` | `611.43` | `633.81` |
| `POST /api/tools/faq` | 25 | **100%** (25/25) | `169.55` | `147.55` | `306.36` | `354.69` |
| `POST /api/tools/quote` | 25 | **100%** (25/25) | `173.96` | `147.86` | `325.28` | `625.12` |

*\*El P95 inicial de `/api/health` refleja el cold-start de escalado en Flex Consumption; una vez caliente, las tools operan con `p50 = 147–150 ms`.*

- **Durable Workflow Caso Feliz (`ORD-20261205-8E2FFA`):** `Completed` -> `CONFIRMED` en **`1,879.49 ms`**.
- **Durable Workflow Saga Rollback (`ORD-20261205-7D25CE`):** `Completed` -> `COMPENSATED` con `stock_restored: true` en **`6,728.37 ms`**.
- **Agente E2E Live con Azure OpenAI + Azure Functions:** **`3` pasos ReAct**, **`2` tool calls** (`0` errores), `hallucination_detected = false`, `task_success_rate = 100%`, `tool_call_success_rate = 100%`, latencia total **`22,232.84 ms`**.

### 12.3 Matriz de Riesgos y Mitigaciones

| Riesgo | Impacto | Probabilidad | Mitigación Implementada |
|---|---|---|---|
| **Cold-start en Flex Consumption (`~4s`)** | Latencia elevada en 1ra petición | Media | Caché TTL `120s` en orquestador + recomendación de `alwaysReady=1` para producción |
| **Duplicación de pedidos/descuentos ante reintentos** | Pérdida de integridad de stock | Media | `idempotency_key` persistida en `KhronosIdempotency` + flag `stock_reserved` + Saga rollback |
| **Bucles infinitos de Tool-Calling o Prompt Injection** | Costo LLM descontrolado / fuga de reglas | Media | `AGENT_MAX_REACT_STEPS=8`, `intent_classifier_node`, rate limit `60 req/min` |
| **Falsos positivos en LLM-as-a-Judge** | Alerta innecesaria al usuario | Baja (Mitigado) | Mitigado en `v3`: `output_guardrail_node` recibe `SYSTEM_PROMPT`, últimos 8 mensajes del cliente y `[tool_name]` de las tools |
| **Exposición de secretos en código o logs** | Compromiso de cuentas cloud | Baja | Key Vault + Managed Identity + `.gitignore`/`.dockerignore` + `_sanitize()` en logs JSON |

---

## Anexos: Documentación Complementaria
- [Reporte de Pruebas E2E (Happy & Unhappy Path)](docs/REPORTE_PRUEBAS_E2E.md)
- [Guía de Usuario](docs/GUIA_USUARIO.md)
- [Guía de Administrador](docs/GUIA_ADMINISTRADOR.md)
- [Resultados Raw del Benchmark](tests/load/benchmark_results.json)
