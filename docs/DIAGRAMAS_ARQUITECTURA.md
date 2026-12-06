# Diagramas de Arquitectura — Plataforma Agéntica Khronos (Proyecto 3)

Archivo independiente con todos los diagramas en formato **Mermaid** listos para exportar a PNG/SVG (por ejemplo en [Mermaid Live Editor](https://mermaid.live/) o VS Code) y pegarlos como imágenes en [PRESENTACION_PROYECTO3.md](PRESENTACION_PROYECTO3.md).

---

## 1. Arquitectura General Cloud y Capas (Slide 6)

```mermaid
flowchart TB
    subgraph CHANNELS["1. Canales e Interfaces"]
        WA["Cliente WhatsApp (Meta Cloud API)"]
        API["Cliente REST / Swagger (/api/agent/chat)"]
        DASH["Admin Dashboard (Angular 22 + WebSockets)"]
    end

    subgraph APP["2. Capa de Aplicacion Contenerizada (Docker non-root)"]
        ORQ["Orquestador Agentic (agent-chat: FastAPI + LangGraph) - Rate Limit, X-API-Key, Cache TTL 120s"]
        INV["Inventory Microservice (FastAPI - API interna /api/v1/products)"]
    end

    subgraph LLM["3. Capa de Inferencia LLM (Small-First)"]
        AOAI_MAIN["Azure OpenAI Principal (ReAct + Tool Calling)"]
        AOAI_SMALL["Azure OpenAI Small-First (Guardrails + LLM-as-a-Judge)"]
        OLLAMA["Ollama Local (qwen3-vl:8b - modo local)"]
    end

    subgraph SERVERLESS["4. Capa Serverless y Workflows (Azure eastus2)"]
        AF["Azure Functions v4 Flex Consumption (func-khronos-p3-5f98) - 5 Tools HTTP"]
        DF["Azure Durable Functions (KhronosOrderHub) - Patron Saga"]
    end

    subgraph DATA["5. Persistencia (Puertos y Adaptadores Hexagonales)"]
        COSMOS["Azure Cosmos DB Serverless (cosmos-khronos-p3-5f98 / khronos-db)"]
        DDB["Amazon DynamoDB (Adaptador alternativo via PERSISTENCE_PROVIDER)"]
        TABLES["Azure Table Storage (stkhronosp35f98: Products, FAQ, Orders, Idempotency, Audit)"]
    end

    subgraph CROSS["6. Seguridad, Observabilidad y CI/CD"]
        KV["Azure Key Vault (kv-khronos-p3-5f98 - RBAC + Managed Identity)"]
        APPI["Application Insights + Log Analytics (appi-khronos-p3-5f98 / /api/metrics)"]
        CICD["GitHub Actions (Pytest + Docker + Trivy + Deploy OIDC)"]
    end

    WA --> ORQ
    API --> ORQ
    DASH <-->|"REST + WS /api/admin/ws"| ORQ

    ORQ --> AOAI_MAIN
    ORQ --> AOAI_SMALL
    ORQ -. "ENVIRONMENT=local" .-> OLLAMA

    ORQ -->|"HTTPS + x-functions-key + X-Trace-Id"| AF
    AF -->|"Start / Query"| DF
    AF --> TABLES
    DF --> TABLES

    ORQ -->|"Puerto Hexagonal (Checkpointer + Contactos)"| COSMOS
    ORQ -. "Fallback AWS" .-> DDB
    INV -->|"Puerto InventoryRepository"| COSMOS
    INV -. "Fallback AWS" .-> DDB

    AF -->|"Managed Identity"| KV
    ORQ -->|"Logs JSON + OpenTelemetry"| APPI
    AF -->|"Host & Worker Telemetry"| APPI
    CICD -. "Build / Scan / Deploy" .-> AF
    CICD -. "Build / Scan / Deploy" .-> ORQ
```

---

## 2. Arquitectura Agéntica a Nivel de Flujo (Slide 5)

```mermaid
flowchart TD
    IN(["Mensaje del Usuario (WhatsApp / REST)"]) --> PRE["Pre-procesamiento: trace_id, Rate Limit, X-API-Key, T&C y bot_status"]
    PRE -- "human_handoff o falta T&C" --> BYPASS(["Fin / Botonera T&C (Costo $0 LLM)"])
    PRE -- "bot_active" --> MEM_LOAD["Carga Memoria Conversacional (CosmosDBSaver por thread_id)"]

    MEM_LOAD --> IC["Nodo 1: intent_classifier_node (Input Guardrail - Small-First)"]
    IC -- "Bloqueo (1-2) o Handoff (3er / explicito)" --> SAVE_END["Persiste Estado + KPIs (MetricsRegistry + App Insights)"]

    IC -- "NORMAL" --> AST["Nodo 2: assistant_node (ReAct LLM Principal - Context Trim 16 + customer_phone)"]
    AST --> ROUTE{"route_assistant: tool_calls y react_steps < 8?"}

    ROUTE -- "SI (Ciclo ReAct)" --> TNODE["Nodo 3: ToolNode (handle_tool_errors=True)"]

    TNODE --> READ_TOOLS["Lectura con Cache TTL 120s: check_inventory | get_faq_and_policies"]
    TNODE --> TX_TOOLS["Transaccionales: calculate_shipping_quote | create_order | manage_order_fulfillment"]

    READ_TOOLS -->|"Hit 0.04ms / Miss Azure Func"| TMSG["ToolMessage (JSON o ERR_*)"]
    TX_TOOLS -->|"HTTPS Azure Functions"| TMSG
    TMSG -->|"Observacion al LLM (autorecuperacion)"| AST

    TX_TOOLS -. "action=start (202 Asincrono)" .-> SAGA["Azure Durable Functions (Patron Saga)"]

    ROUTE -- "NO (Respuesta final o corte en 8 pasos)" --> OG["Nodo 4: output_guardrail_node (LLM-as-a-Judge Small-First)"]
    OG -- "SEGURO" --> SAVE_END
    OG -- "ALUCINACION" --> WARN["Adjunta Alerta de Verificacion + hallucinations_caught"]
    WARN --> SAVE_END

    SAVE_END --> OUT(["Respuesta al Usuario (REST JSON / WhatsApp texto + .jpg / WS Dashboard)"])
```

---

## 3. Workflow Serverless con Azure Durable Functions — Patrón Saga (Slide 9)

<!--  -->

```mermaid
stateDiagram-v2
    [*] --> Pending: "POST /api/workflows/order-fulfillment (instance_id=fulfill-ORD)"
    Pending --> ValidateOrder: "validate_order_activity"
    ValidateOrder --> ReserveInventory: "Orden y stock validos"
    ValidateOrder --> Failed: "Orden o producto invalido"
    ReserveInventory --> VerifyPayment: "reserve_inventory_activity (idempotente via stock_reserved)"
    VerifyPayment --> VerifyPayment: "RetryOptions exponencial (2s, hasta 3 intentos)"
    VerifyPayment --> SendNotification: "Pago verificado"
    VerifyPayment --> CompensateSaga: "Fallo permanente (ERR_PAYMENT_VALIDATION_FAILED)"
    SendNotification --> Confirmed: "CONFIRMED + KHR-TRK-..."
    CompensateSaga --> Compensated: "compensate_order_activity (Restaura stock -> COMPENSATED)"
    Confirmed --> [*]
    Compensated --> [*]
    Failed --> [*]
```

---

## 4. Pipeline CI/CD Completo — GitHub Actions (Slide 12)

```mermaid
flowchart LR
    PUSH["Push / PR a main"] --> J1["Job 1: test-and-lint (compileall + pytest unit/integration/e2e offline)"]
    J1 --> J2["Job 2: docker-build-and-scan (3 imagenes multi-stage + Trivy CRITICAL/HIGH)"]
    J2 -->|"Solo push a main"| J3["Job 3: deploy-azure-functions (Azure Login OIDC + Remote Build + Smoke /api/health)"]
    J3 --> J4["Job 4: deploy-orchestrator (Webhook / ACA con GitHub Secrets)"]
```

---

## 5. Arquitectura Hexagonal de Persistencia (Slide 7)

```mermaid
flowchart LR
    DOM["Capa de Aplicacion (ChatbotOrchestrator, message_processor, controllers, InventoryService)"] --> P1["Puerto: ContactsRepositoryPort"]
    DOM --> P2["Puerto: CheckpointerPort"]
    DOM --> P3["Puerto: InventoryRepository"]

    FAC["PersistenceFactory (PERSISTENCE_PROVIDER)"] --> P1
    FAC --> P2

    P1 --> A1["CosmosDBContactsAdapter (TazasContacts)"]
    P1 --> A2["DynamoDBContactsAdapter"]
    P1 --> A3["InMemoryContactsAdapter (Tests)"]

    P2 --> B1["CosmosDBSaver (TazasChatHistory)"]
    P2 --> B2["DynamoDBSaver"]
    P2 --> B3["MemorySaver (Tests)"]

    P3 --> C1["CosmosDBInventoryAdapter (TazasProducts)"]
    P3 --> C2["DynamoDBAdapter"]
```
