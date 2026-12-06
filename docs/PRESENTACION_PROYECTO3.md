# Presentación — Proyecto 3: Arquitectura de Agentes con Serverless y Tools

## Plataforma Agéntica Khronos (LLM Agents + Azure Functions + Durable Workflows + Cosmos DB)

---

## Slide 1 — Portada

**Título:** Khronos: Plataforma Agéntica con Serverless Tools y Durable Workflows  
**Subtítulo:** Proyecto 3 — Diseño de Infraestructura Escalable (BSG Institute)  
**Docente:** Msc, PgP, Andrés Felipe Rojas Parra  
**Stack Principal:** LangGraph (ReAct) · Azure OpenAI · Azure Functions v4 · Azure Durable Functions · Azure Cosmos DB Serverless · Application Insights

> **Nota de expositor:** Presentamos la evolución de Khronos hacia una arquitectura agéntica empresarial desplegada en vivo en Azure (`eastus2`), con 5 herramientas serverless, orquestación Saga, persistencia hexagonal y observabilidad end-to-end.

---

## Slide 2 — Caso de Uso Avanzado y Canales

**Título:** Agente Comercial, Inventario y Logística de Pedidos ("Khronos")

- **Escenario real:** Tienda 100% online en Perú de tazas personalizadas; automatiza de punta a punta catálogo, cotización logística, creación idempotente de órdenes y seguimiento de fulfillment.
- **Usuarios objetivo:**
  - **Clientes finales:** vía **WhatsApp Cloud API** y **API REST** (`/api/agent/chat`).
  - **Asesores humanos:** vía **Admin Dashboard** (Angular 22 + WebSockets) para _human handoff_ y coordinación final de diseño.
  - **Operadores/Admin:** monitoreo vía `/api/metrics` y **Azure Application Insights**.
- **Límites del sistema:**
  - Sin recojo en tienda física (solo delivery Lima/Callao u Olva Courier provincias).
  - Adelanto obligatorio del **50%** para iniciar producción (2–3 días hábiles; entregas Miércoles y Sábados).
  - Máximo **8 pasos ReAct** por turno, ventana de **16 mensajes** y rate limit de **60 req/min**.

> **Nota de expositor:** El agente resuelve toda la preventa y transacción de forma autónoma y transfiere al asesor humano únicamente cuando el cliente ya confirmó su orden o solicita atención humana.

---

## Slide 3 — KPIs Definidos vs. Resultados Reales Medidos

**Título:** Métricas de Éxito Instrumentadas en Vivo

| KPI                          | Objetivo     | Resultado Medido en Vivo (Azure `eastus2`)                             |
| ---------------------------- | ------------ | ---------------------------------------------------------------------- |
| **Task Success Rate**        | `>= 95%`     | **100.0%** (`29/29` tests en `pytest`, `12/12` E2E Happy/Unhappy Path) |
| **Tool-Call Success Rate**   | `>= 95%`     | **100.0%** en prueba de carga (`100/100` HTTP) y E2E live              |
| **Latencia de Tools (P50)**  | `< 500 ms`   | **`147–150 ms`** en Azure Functions (`0.04 ms` con caché TTL)          |
| **Pasos Promedio por Tarea** | `<= 4` pasos | **2.0–3.0 pasos** por turno (`check_inventory` → `quote` → respuesta)  |
| **Errores Contenidos**       | `100%`       | **100%** (guardrails + `ERR_*` recuperables + Saga `COMPENSATED`)      |

> **Nota de expositor:** Todos los KPIs no son teóricos: se calculan en tiempo real desde `MetricsRegistry` en `/api/metrics` y se verifican contra la nube de Azure.

---

## Slide 4 — Selección del Modelo LLM e Infraestructura

**Título:** Estrategia Dual: Azure OpenAI + _Small-First_ + Ollama Local

| Rol                                  | Modelo / Proveedor                                        | Justificación Técnica y FinOps                                                                  |
| ------------------------------------ | --------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| **Cerebro ReAct (`assistant_node`)** | **Azure OpenAI** (`gpt-5.1` / `gpt-4o`)                   | Tool-calling JSON estricto, razonamiento multi-paso y autorecuperación ante errores `404`/`422` |
| **Nodos Auxiliares (_Small-First_)** | **Azure OpenAI** (`gpt-4o-mini` / `T=0.0, max_tokens=64`) | Clasificación de intención y juez anti-alucinación ~**16x más económico** y menor latencia      |
| **Entorno Local / Dev**              | **Ollama** (`qwen3-vl:8b`)                                | Pruebas offline sin costo de API (`ENVIRONMENT=local`)                                          |

- **Riesgos y mitigación:** Dependencia de latencia de inferencia (~`0.8–2.5s`/llamada) mitigada con caché TTL, límite de profundidad ReAct (`8`) y ventana de contexto acotada (`16` mensajes).

> **Nota de expositor:** Usar un modelo grande solo donde se razona y un modelo ligero para clasificar y auditar optimiza costos sin sacrificar precisión en el tool-calling.

---

## Slide 5 — Patrón Agentic (Flujo ReAct + Guardrails)

**Título:** Orquestación Cognitiva con LangGraph (`StateGraph`)

> **[INSERTAR IMAGEN: Diagrama de Flujo Agéntico (LangGraph ReAct + Guardrails + Durable Saga)]**

- **Patrón principal:** **ReAct (Reason + Act) + Tool-Calling** con recuperación autónoma ante errores de herramientas.
- **Patrones complementarios:**
  1. **Input Guardrail (`intent_classifier_node`):** Bloquea _prompt injection_, violencia, spam y deriva a humano con contadores progresivos (`EXPLICIT_HANDOFF` / 3er bloqueo).
  2. **Output Guardrail (`LLM-as-a-Judge`):** Audita la respuesta contra el `SYSTEM_PROMPT`, el último mensaje del cliente y los resultados `[tool_name]` antes de responder.
  3. **Memory Pattern:** Persistencia por `thread_id` entre turnos y reinicios del servidor.
  4. **Context Trimming + Max Steps:** Recorte de historial preservando pares `AIMessage + ToolMessage` y corte seguro en `8` pasos.

> **Nota de expositor:** La inclusión del nombre de herramienta y el mensaje del cliente en el juez eliminó falsos positivos manteniendo 0% de alucinaciones en las pruebas E2E.

---

## Slide 6 — Arquitectura General de la Solución (Azure Cloud)

**Título:** Arquitectura End-to-End Desplegada en Azure (`eastus2`)

> **[INSERTAR IMAGEN: Diagrama de Arquitectura General Cloud y Capas del Sistema]**

- **Canales:** WhatsApp Cloud API, API REST (`/api/agent/chat`) y Admin Dashboard Angular (WebSockets).
- **Orquestador (`agent-chat`):** FastAPI + LangGraph (`thread_id` inyectado automáticamente como `customer_phone`).
- **Serverless (`func-khronos-p3-5f98`):** Azure Functions v4 (Python 3.12, Flex Consumption `FC1`) + **Azure Durable Functions** (`KhronosOrderHub`).
- **Persistencia:** **Azure Cosmos DB Serverless** (`cosmos-khronos-p3-5f98`) + **Azure Table Storage** (`stkhronosp35f98`).
- **Transversales:** **Azure Key Vault** (`kv-khronos-p3-5f98`) + **Application Insights** (`appi-khronos-p3-5f98`) + **GitHub Actions CI/CD**.

> **Nota de expositor:** El agente se comunica directamente con Azure Functions en la misma región `eastus2` (`22–27 ms` internos), evitando saltos innecesarios hacia APIs internas legadas.

---

## Slide 7 — Arquitectura Hexagonal (Puertos y Adaptadores)

**Título:** Desacoplamiento Total del Motor de Base de Datos

- **Problema resuelto:** El proyecto original estaba acoplado a **AWS DynamoDB**; al migrar a **Azure**, en lugar de reescribir la lógica de negocio, aplicamos **Puertos y Adaptadores**.
- **Puertos definidos:**
  - `ContactsRepositoryPort` (contactos, aceptación de T&C, `bot_status`).
  - `CheckpointerPort` (memoria conversacional de LangGraph por `thread_id`).
  - `InventoryRepository` (catálogo en `inventory_microservice`).
- **Adaptadores intercambiables por configuración (`PERSISTENCE_PROVIDER`):**
  - `azure_cosmos`: **Azure Cosmos DB Serverless** (`CosmosDBSaver` + `CosmosDBContactsAdapter` + `CosmosDBInventoryAdapter`).
  - `aws_dynamodb`: **Amazon DynamoDB** (`DynamoDBSaver` + `DynamoDBContactsAdapter`).
  - `memory`: `MemorySaver` + `InMemoryContactsAdapter` para CI/tests deterministas.

> **Nota de expositor:** Cambiar entre Azure Cosmos DB y AWS DynamoDB requiere únicamente cambiar una variable de entorno (`PERSISTENCE_PROVIDER`), sin tocar una línea del agente.

---

## Slide 8 — Diseño del Conjunto de Tools Serverless (5 APIs)

**Título:** Contratos JSON, Idempotencia y Manejo de Errores

| #   | Tool (`LangChain`)         | Endpoint (`Azure Functions`)                                    | Propósito y Garantía                                                              |
| --- | -------------------------- | --------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| 1   | `check_inventory`          | `POST /api/tools/catalog`                                       | Filtra catálogo/stock en tiempo real (**Caché TTL 120s**)                         |
| 2   | `get_faq_and_policies`     | `POST /api/tools/faq`                                           | Políticas de envío, pagos y garantías (**Caché TTL 120s**)                        |
| 3   | `calculate_shipping_quote` | `POST /api/tools/quote`                                         | Tarifa exacta Lima Zonas 1/2/3 o Olva Courier + adelanto 50% + fecha              |
| 4   | `create_order`             | `POST /api/tools/orders`                                        | Crea orden `ORD-...` **idempotente** vía `idempotency_key` (`KhronosIdempotency`) |
| 5   | `manage_order_fulfillment` | `POST /api/workflows/order-fulfillment` · `GET .../orders/{id}` | Inicia el workflow Durable (`instance_id = fulfill-<order_id>`) o consulta estado |

- **Códigos de error estandarizados:** `400 ERR_INVALID_PAYLOAD`, `402 ERR_PAYMENT_VALIDATION_FAILED`, `404 ERR_PRODUCT_NOT_FOUND`, `404 ERR_ORDER_NOT_FOUND`, `409 ERR_OUT_OF_STOCK`, `422 ERR_INVALID_DISTRICT`.
- **Documentación viva para el LLM:** Expuesta dinámicamente vía Pydantic Schemas y `GET /api/agent/tools-schema`.

> **Nota de expositor:** Los errores de negocio no rompen el flujo: devuelven un JSON estructurado con detalles (ej. distritos sugeridos) para que el agente ReAct se corrija solo.

---

## Slide 9 — Workflows Serverless (Azure Durable Functions + Saga)

**Título:** Orquestación Multi-Paso Resiliente con Compensación Automática

> **[INSERTAR IMAGEN: Diagrama de Workflow Durable Functions (Patrón Saga + RetryOptions)]**

- **Orquestador (`order_fulfillment_orchestrator`):**
  1. `validate_order_activity`: Verifica existencia de orden y disponibilidad.
  2. `reserve_inventory_activity`: Descuenta stock de forma **idempotente** (flag `stock_reserved` evita doble descuento en reintentos).
  3. `verify_payment_activity`: Valida referencia de pago con `RetryOptions` exponencial (`2s`, hasta `3` intentos).
  4. `send_notification_activity`: Marca orden `CONFIRMED` y genera código de seguimiento `KHR-TRK-...`.
- **Compensación Saga (`compensate_order_activity`):**
  - Ante fallo permanente de pago (`ERR_PAYMENT_VALIDATION_FAILED`), devuelve automáticamente el stock reservado y marca la orden como `COMPENSATED`.
- **Tiempos reales medidos en Azure:** Caso feliz **`1.88 s`** (`CONFIRMED`) · Compensación Saga **`5.02–6.73 s`** (`COMPENSATED`, stock restaurado al 100%).

> **Nota de expositor:** Este flujo garantiza consistencia transaccional sin bloqueos distribuidos: si falla el pago, nunca queda stock fantasma descontado.

---

## Slide 10 — Contenerización Endurecida con Docker

**Título:** Imágenes Multi-Stage, Livianas y `Non-Root`

| Servicio                 | Builder → Runtime                                       | Endurecimiento Aplicado                                        |
| ------------------------ | ------------------------------------------------------- | -------------------------------------------------------------- |
| `agent-chat`             | `python:3.12-slim` (wheels)                             | Usuario `appuser`, `HEALTHCHECK` en `/health`, `.dockerignore` |
| `inventory_microservice` | `python:3.12-slim` (wheels)                             | Usuario `appuser`, `HEALTHCHECK` en `/docs`, `.dockerignore`   |
| `admin-dashboard`        | `node:22-alpine` → `nginxinc/nginx-unprivileged:alpine` | Puerto `4200` sin privilegios (UID `101`), `HEALTHCHECK` HTTP  |

- **Docker Compose:** `security_opt: ["no-new-privileges:true"]`, variables inyectadas desde entorno externo y exclusión total de `.env` / `local.settings.json` / `*.zip` en `.gitignore` y `.dockerignore`.

> **Nota de expositor:** Ningún contenedor corre como `root` ni empaqueta secretos dentro de las capas de la imagen.

---

## Slide 11 — Seguridad, Secretos e Identidad

**Título:** Cero Claves en Código y Defensa en Profundidad

- **Gestión de secretos (`kv-khronos-p3-5f98`):** Almacena `FunctionAppHostKey`, `AppInsightsConnectionString`, `CosmosDbEndpoint` y `CosmosDbKey`.
- **Identidad y RBAC:** `func-khronos-p3-5f98` utiliza **System-Assigned Managed Identity** con privilegios mínimos (`Key Vault Secrets User`, `Storage Blob/Queue/Table`).
- **Control de acceso en APIs:**
  - Azure Functions protegidas con `AuthLevel.FUNCTION` (`x-functions-key` → `401` si falta).
  - Orquestador protegido con `X-API-Key` opcional, headers HTTP (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`) y rate limiting (`60 req/min` por IP → `429`).
- **Privacidad en logs:** Sanitización automática (`***REDACTED***`) en `telemetry.py` para claves, tokens y connection strings.

> **Nota de expositor:** Validamos con pruebas automatizadas que cualquier petición sin credenciales válidas es rechazada con `401 Unauthorized`.

---

## Slide 12 — Pipeline CI/CD Completo (GitHub Actions)

**Título:** Entrega Continua Automatizada y Escaneo de Vulnerabilidades

> **[INSERTAR IMAGEN: Diagrama del Pipeline CI/CD (Pytest → Docker + Trivy → OIDC Deploy Azure)]**

- **Job 1 (`test-and-lint`):** Validación de sintaxis (`compileall`) + `pytest` determinista (unitarias + integración + E2E offline) con cobertura.
- **Job 2 (`docker-build-and-scan`):** Build multi-stage de las 3 imágenes + escaneo de vulnerabilidades con **Trivy** (`CRITICAL,HIGH`).
- **Job 3 (`deploy-azure-functions`):** Login sin contraseñas mediante **OIDC federado** (`azure/login@v2`), remote build en Azure y smoke test automático contra `/api/health`.
- **Job 4 (`deploy-orchestrator`):** Despliegue continuo del orquestador usando GitHub Secrets.

> **Nota de expositor:** La autenticación OIDC elimina secretos estáticos de larga duración en GitHub y bloquea despliegues si fallan los tests.

---

## Slide 13 — Optimización de Costos (FinOps) y Performance

**Título:** Ahorro del ~34% en Tokens y Aceleración de Caché `25,797x`

- **3 Estrategias implementadas:**
  1. **Small-First:** Enruta `intent_classifier` y `output_guardrail` al modelo económico (~16x menor costo por token).
  2. **Caché TTL (`120s`):** Evita llamadas serverless repetidas en `check_inventory` y `get_faq_and_policies` (**`1,031.90 ms` frío → `0.04 ms` en caché**).
  3. **Acotamiento de contexto y pasos:** Máximo `16` mensajes y `8` pasos ReAct.

| Escenario Mensual (4 turnos/chat) | Sin Optimización (Solo Modelo Grande) | Optimizado (Small-First + Caché TTL) | Ahorro                   |
| --------------------------------- | ------------------------------------- | ------------------------------------ | ------------------------ |
| **1,000 chats/mes**               | `~$34.00 / mes`                       | `~$22.50 / mes`                      | **~34%**                 |
| **10,000 chats/mes**              | `~$340.00 / mes`                      | `~$224.00 / mes`                     | **~34%**                 |
| **100,000 chats/mes**             | `~$3,405.00 / mes`                    | `~$2,245.00 / mes`                   | **~34% (`~$1,160`/mes)** |

> **Nota de expositor:** En la capa serverless (Flex Consumption + Cosmos DB Serverless + Table Storage), el costo bajo tráfico de demo y primeros miles de chats se mantiene prácticamente en `~$0/mes`.

---

## Slide 14 — Observabilidad, Escalabilidad y HA/DR

**Título:** Trazabilidad Completa (`trace_id`) y Continuidad Operativa

- **Observabilidad en vivo:**
  - Logs JSON estructurados correlacionados por `trace_id` / `X-Trace-Id`.
  - Exportación OpenTelemetry a **Application Insights (`appi-khronos-p3-5f98`)** + consultas **KQL** sobre `AppRequests` (`tool_catalog: 27.4 ms`, `tool_quote: 24.5 ms`, `tool_faq: 21.9 ms` promedio en servidor).
  - Dashboard JSON en tiempo real vía `GET /api/metrics`.
- **Escalabilidad:**
  - Azure Functions Flex Consumption escala automáticamente hasta `40–100` instancias; Cosmos DB Serverless y Table Storage escalan por demanda sin aprovisionar RUs fijos.
- **HA / Disaster Recovery:**
  - **RPO `< 15 min`** (persistencia inmediata en Cosmos DB / Table Storage) · **RTO `< 10 min`** (IaC declarativa en `infra/main.bicep` + `deploy_azure.ps1` + `/api/tools/seed` idempotente).

> **Nota de expositor:** Cada mensaje del usuario puede rastrearse desde el webhook hasta la actividad específica de Durable Functions usando un único `trace_id`.

---

## Slide 15 — Pruebas y Resultados Reales Verificados

**Título:** Cobertura Completa: Unitarias, Integración, E2E y Carga

- **Suite `pytest` completa (`29 / 29 PASSED` en `141.76s`):**
  - **14 Unitarias:** Tools serverless, Durable Saga + Retry, Guardrails/FinOps, Puertos y Adaptadores Hexagonales.
  - **3 Integración:** Grafo LangGraph + FastAPI, Azure Functions live y Azure Cosmos DB Serverless live (persistencia entre 2 instancias independientes del orquestador).
  - **12 E2E Formales (6 Happy Path + 6 Unhappy Path):**
    - _Happy Path:_ Compra completa 4 turnos en vivo (`69.99s`), caché TTL, Olva Courier, idempotencia, retry transitorio y flujo WhatsApp T&C + imagen.
    - _Unhappy Path:_ Prompt injection (3er intento → handoff), rechazo T&C WhatsApp, **Saga rollback restaurando stock real**, errores `422/404/409`, seguridad `401` + corte bucle ReAct y detección de alucinaciones.
- **Benchmark de carga (`100` requests, concurrencia `5`):** **100% éxito** en todos los endpoints (`p50 = 147–150 ms` en tools).

> **Nota de expositor:** Tanto la ruta feliz como los fallos de pago, inyecciones de prompt y errores de negocio fueron probados directamente contra los recursos vivos en Azure.

---

## Slide 16 — Riesgos, Mitigaciones y Conclusiones

**Título:** Lecciones Aprendidas y Siguientes Pasos

| Riesgo Identificado                               | Mitigación Aplicada                                                                                 |
| ------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| Cold-start en Flex Consumption (`~4.3s`)          | Caché TTL `120s` en el orquestador (`25,797x` en hits) y opción `alwaysReady=1` en prod             |
| Duplicación de órdenes o descuento doble de stock | `idempotency_key` en `KhronosIdempotency` + flag `stock_reserved` + Saga rollback                   |
| Falsos positivos del juez anti-alucinación        | Inyección de `SYSTEM_PROMPT`, último mensaje del cliente y `[tool_name]` en `output_guardrail_node` |
| Acoplamiento a un único proveedor cloud           | Arquitectura Hexagonal (`PERSISTENCE_PROVIDER`) entre Cosmos DB, DynamoDB y memoria                 |

- **Conclusión:** Khronos cumple los **12 pasos arquitectónicos (100/100)** integrando razonamiento ReAct multi-canal (WhatsApp, REST, Dashboard), herramientas serverless idempotentes, workflows Saga durables y operación FinOps observable y segura en Azure.

> **Nota de expositor:** Agradecer y pasar a la demostración en vivo (Swagger `/docs`, `/api/metrics`, Portal de Azure / Application Insights y ejecución `pytest`).
