# Guía de Administrador — Khronos Agentic Platform (Azure Serverless)

**Versión:** 2.1  
**Infraestructura Cloud (`rg-khronos-agent-p3`, `eastus2`):** Azure Container Apps (`ca-khronos-agent-p3-5f98`, `ca-khronos-admin-p3-5f98`) + Azure Container Registry (`acrkhronosp35f98`) + Azure Functions (Python 3.12) + Durable Functions + Azure Cosmos DB Serverless + Azure Table Storage + Azure Key Vault + Application Insights + Azure OpenAI

---

## 1. Arquitectura Operativa y Componentes

```mermaid
flowchart LR
    USR["Clientes WhatsApp / API REST"] -->|"HTTPS Webhook"| ACA_ORQ["Container App: agent-chat (ca-khronos-agent-p3-5f98)"]
    OPS["Asesores Humanos"] -->|"HTTPS / WSS"| ACA_ADM["Container App: admin-dashboard (ca-khronos-admin-p3-5f98)"]
    ACA_ADM <-->|"REST + WebSockets"| ACA_ORQ
    ACR["Azure Container Registry (acrkhronosp35f98)"] -.->|"Pull imágenes non-root"| ACA_ORQ
    ACR -.->|"Pull imagen nginx unprivileged"| ACA_ADM
    ACA_ORQ -->|"Small-First & ReAct"| AOAI["Azure OpenAI (gpt-5.1-prospectora)"]
    ACA_ORQ -->|"Checkpoints & Contactos (Puerto Hexagonal)"| CDB["Azure Cosmos DB Serverless (cosmos-khronos-p3-5f98)"]
    ACA_ORQ -->|"HTTPS + x-functions-key"| AF["Azure Functions + Durable Saga (func-khronos-p3-5f98)"]
    AF -->|"Tablas & Task Hub"| ATS["Azure Table Storage (stkhronosp35f98)"]
    AF -->|"Managed Identity (RBAC)"| KV["Azure Key Vault (kv-khronos-p3-5f98)"]
    ACA_ORQ -->|"OpenTelemetry / Trace ID"| AI["Application Insights (appi-khronos-p3-5f98)"]
    AF -->|"AppRequests / AppTraces"| AI
```

| Componente | Tecnología | Ubicación / Recurso en Azure |
|---|---|---|
| **Orquestador Agentic** | FastAPI + LangGraph ReAct + Guardrails (`non-root`) | `agent-chat/` → `ca-khronos-agent-p3-5f98` |
| **Admin Dashboard (UI)** | Angular 22 + Nginx unprivileged (WebSockets) | `admin-dashboard/` → `ca-khronos-admin-p3-5f98` |
| **Registro e Entorno Contenedores** | Azure Container Registry + Container Apps Env | `acrkhronosp35f98` + `cae-khronos-p3-5f98` |
| **Tools Serverless (5) & Saga Workflow** | Azure Functions v4 + Durable Functions (`DFApp`) | `azure-functions/` → `func-khronos-p3-5f98` |
| **Almacenamiento Transaccional** | Azure Table Storage (`KhronosProducts`, `KhronosFAQ`, `KhronosOrders`, `KhronosIdempotency`, `KhronosAuditLogs`) | `azure-functions/shared/storage.py` (`stkhronosp35f98`) |
| **Memoria Conversacional & Contactos (Hexagonal)** | **Azure Cosmos DB Serverless** (`cosmos-khronos-p3-5f98` / `khronos-db`) o **DynamoDB** (vía `PERSISTENCE_PROVIDER`) | `agent-chat/src/infrastructure/output/persistence_factory.py` |
| **Secretos e Identidad** | Managed Identity (RBAC) + Azure Key Vault (`kv-khronos-p3-5f98`) | `infra/main.bicep` |
| **Observabilidad** | Logs JSON + `MetricsRegistry` (`/api/metrics`) + Azure Application Insights | `agent-chat/src/infrastructure/observability/telemetry.py` |
| **CI/CD** | GitHub Actions + Pytest + Docker Build + Trivy Scan + OIDC Deploy (Functions + ACR/ACA) | `.github/workflows/ci-cd.yml` |

**URLs de Producción Activas (`eastus2`):**
- **Frontend Admin Dashboard:** `https://ca-khronos-admin-p3-5f98.happyrock-123809cc.eastus2.azurecontainerapps.io`
- **Backend Orquestador (`agent-chat`):** `https://ca-khronos-agent-p3-5f98.happyrock-123809cc.eastus2.azurecontainerapps.io` (`/docs`, `/health`, `/api/metrics`)
- **Webhook WhatsApp Cloud API:** `https://ca-khronos-agent-p3-5f98.happyrock-123809cc.eastus2.azurecontainerapps.io/whatsapp/webhook`
- **Azure Functions Base URL:** `https://func-khronos-p3-5f98.azurewebsites.net`

---

## 2. Prerrequisitos de Administración

1. **Azure CLI** (`az`) autenticado (`az login`) con permisos de `Contributor` y `User Access Administrator` (o `Owner`) en la suscripción.
2. **Python 3.12+** (localmente probado con `.\venv\Scripts\python.exe`).
3. **Docker Desktop** (para ejecución local de contenedores o pruebas de imágenes endurecidas).
4. **GitHub Secrets / Variables** configurados para el pipeline CI/CD.

---

## 3. Despliegue Inicial o Actualización en Azure (`eastus2`)

### Opción A: Script automatizado PowerShell (Recomendado en Windows)
```powershell
powershell -ExecutionPolicy Bypass -File ".\infra\deploy_azure.ps1"
```
El script ejecuta de forma idempotente:
1. Registra los providers `Microsoft.Storage`, `Microsoft.Web`, `Microsoft.OperationalInsights`, `Microsoft.Insights` y `Microsoft.KeyVault`.
2. Crea el Resource Group `rg-khronos-agent-p3` en `eastus2` (cumpliendo la política regional de suscripción).
3. Aprovisiona Storage Account (`Standard_LRS`, TLS 1.2, sin acceso público a blobs), Log Analytics, Application Insights y Key Vault con RBAC.
4. Crea la Function App `func-khronos-p3-5f98` (Python 3.12, Functions v4) con Managed Identity y asigna roles mínimos (`Storage Blob Data Owner`, `Storage Queue Data Contributor`, `Storage Table Data Contributor`, `Key Vault Secrets User`).
5. Empaqueta `azure-functions/` excluyendo caché y secretos locales, despliega con remote build (`--build-remote true`) y respalda `FunctionAppHostKey` y `AppInsightsConnectionString` en Key Vault.

### Opción B: Plantilla Bicep declarativa
```bash
az deployment group create \
  --resource-group rg-khronos-agent-p3 \
  --template-file infra/main.bicep \
  --parameters infra/parameters.json adminPrincipalObjectId="<TU_OBJECT_ID>"
```

### Sembrado Inicial de Datos (Seed)
Tras el primer despliegue, poblar las tablas `KhronosProducts` (9 productos) y `KhronosFAQ` (11 políticas):
```bash
curl -X POST "https://func-khronos-p3-5f98.azurewebsites.net/api/tools/seed" \
  -H "x-functions-key: <FUNCTION_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"overwrite": false}'
```

### Opción C: Despliegue de Contenedores (`agent-chat` y `admin-dashboard` en ACR + Container Apps)
En suscripciones como *Azure for Students* donde `az acr build` (ACR Tasks) está bloqueado por política, compilar las imágenes en local con **Docker Desktop** (`linux/amd64`), subirlas a **`acrkhronosp35f98.azurecr.io`** y actualizar las Container Apps:
```powershell
az acr login --name acrkhronosp35f98
docker build --platform linux/amd64 -t acrkhronosp35f98.azurecr.io/khronos-agent-chat:v4 ./agent-chat
docker push acrkhronosp35f98.azurecr.io/khronos-agent-chat:v4
az containerapp update -g rg-khronos-agent-p3 -n ca-khronos-agent-p3-5f98 --image acrkhronosp35f98.azurecr.io/khronos-agent-chat:v4
```
*(Para actualizar secretos de WhatsApp/Azure en `ca-khronos-agent-p3-5f98`, usa `az containerapp secret set` seguido de `az containerapp update --set-env-vars ...` para recargar la réplica en entornos Express. Verifica también que tu App de Meta esté suscrita al WABA con `POST https://graph.facebook.com/v22.0/<WABA_ID>/subscribed_apps`.)*

---

## 4. Gestión de Secretos e Identidad (Cero Claves en Código)

- **Nunca** incluir claves reales en `.env.example`, `host.json`, `local.settings.json` ni código fuente.
- **En Azure**:
  - `func-khronos-p3-5f98` usa **System-Assigned Managed Identity** con acceso de solo lectura (`Key Vault Secrets User`) a `kv-khronos-p3-5f98`.
  - Los secretos `FunctionAppHostKey` y `AppInsightsConnectionString` viven en Key Vault; `AZURE_OPENAI_API_KEY` y tokens de WhatsApp se inyectan como variables de entorno seguras en el runtime del orquestador (o referencias `@Microsoft.KeyVault(...)`).
- **En API REST del Orquestador**:
  - Define `API_ACCESS_KEY` para exigir el header `X-API-Key` en `/api/agent/chat` y `/api/metrics`.
  - Todos los logs pasan por `_sanitize()` en `telemetry.py`, enmascarando claves, tokens y connection strings con `***REDACTED***`.

---

## 5. Monitoreo, KPIs y Auditoría

### Endpoints de Salud y Métricas del Orquestador
- `GET /health`: Estado del orquestador y modo serverless (`azure` vs `local_fallback`).
- `GET /api/agent/tools-schema`: Contratos JSON y catálogo oficial de códigos de error.
- `GET /api/metrics`: Snapshot en vivo de:
  - `task_success_rate`, `tool_call_success_rate`, `resolution_latency_ms` (`avg`, `p50`, `p95`), `avg_steps_per_task`, `errors_detected_and_handled`.
  - Desglose por tool (`calls`, `errors`, `cache_hits`, `avg_latency_ms`, `p95_latency_ms`).
  - Consumo FinOps (`main_input`, `main_output`, `small_input`, `small_output`, `estimated_cost_usd`).
  - `recent_audit_trail`: Últimos eventos con `trace_id`.

### Consultas KQL en Azure Application Insights (`appi-khronos-p3-5f98`)
```kusto
// 1. Latencia P95 y tasa de éxito por Function HTTP
requests
| where timestamp > ago(24h)
| summarize total=count(), ok=countif(success == true), p95_ms=percentile(duration, 95) by name
| extend success_rate = round(todouble(ok) / total * 100, 2)
| order by total desc
```
```kusto
// 2. Seguimiento de instancias Durable Functions y fallos
traces
| where timestamp > ago(24h)
| where message contains "Orchestration" or message contains "COMPENSATING"
| project timestamp, severityLevel, message, operation_Id
| order by timestamp desc
```

---

## 6. Escalabilidad, Alta Disponibilidad y Disaster Recovery

- **Escalado Serverless**: Azure Functions escala instancias automáticamente ante ráfagas HTTP/Durable (`maxConcurrentActivityFunctions: 10`, `maxConcurrentOrchestratorFunctions: 10`).
- **Control FinOps**:
  - `TOOL_CACHE_TTL_SECONDS=120`: evita invocaciones repetidas a `catalog` y `faq`.
  - `AZURE_OPENAI_SMALL_DEPLOYMENT_NAME`: enruta `intent_classifier` y `output_guardrail` al modelo económico.
  - `AGENT_MAX_REACT_STEPS=8` y `AGENT_CONTEXT_WINDOW_MESSAGES=16`: acota loops y tamaño del prompt.
- **HA / DR**:
  - Contenedor `ca-khronos-agent-p3-5f98` con `min-replicas=1` (sin cold-start en webhooks de WhatsApp ni WebSockets) y escalado automático hasta `3` réplicas.
  - Almacenamiento redundante (`LRS` en pruebas/dev; migrar a `GRS`/`ZRS` en producción crítica).
  - RPO objetivo: `< 15 min` (Azure Table Storage + checkpoints en **Azure Cosmos DB Serverless**, intercambiable con **DynamoDB** vía `PERSISTENCE_PROVIDER`). RTO objetivo: `< 10 min` (re-despliegue automático vía `infra/deploy_azure.ps1`, Container Apps / ACR y re-seed idempotente).

---

## 7. Operación de CI/CD (`.github/workflows/ci-cd.yml`)

Configura en **GitHub Settings → Secrets and variables → Actions**:
- **Variables**: `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` (para autenticación OIDC sin contraseñas).

Cada `push` a `main` ejecuta:
1. Pruebas unitarias, integración y E2E offline (`pytest -m "not live_azure"`) en modo determinista.
2. Build multi-stage de las 3 imágenes Docker + escaneo de vulnerabilidades con **Trivy** (`CRITICAL,HIGH`).
3. Despliegue de `azure-functions/` a `func-khronos-p3-5f98` y smoke test `/api/health`.
4. Job `deploy-container-apps`: login OIDC + `az acr login` en `acrkhronosp35f98`, build/push `linux/amd64` de `agent-chat` y `admin-dashboard` (inyectando `API_BASE_URL` y `WS_BASE_URL`), `az containerapp update` en `ca-khronos-agent-p3-5f98` / `ca-khronos-admin-p3-5f98` y smoke tests HTTP.

---

## 8. Troubleshooting Rápido

| Síntoma | Causa Probable | Acción Correctiva |
|---|---|---|
| `401 Unauthorized` al llamar a `/api/tools/*` | Falta header `x-functions-key` o clave rotada | Obtener clave desde Key Vault (`FunctionAppHostKey`) o `az functionapp keys list` |
| Durable Workflow queda en `COMPENSATED` | Fallo de verificación de pago (`ERR_PAYMENT_VALIDATION_FAILED`) | Confirmar que el rollback devolvió el stock (`GET /api/tools/orders/{id}`) y solicitar nueva referencia de pago |
| Error de región al desplegar | Política `sys.regionrestriction` de suscripción | Usar únicamente `eastus2`, `eastus`, `southcentralus`, `centralus` o `northcentralus` |
| `TasksOperationsNotAllowed` al usar `az acr build` | Política de suscripción *Azure for Students* deshabilita ACR Tasks | Compilar con Docker local (`docker build --platform linux/amd64` + `az acr login` + `docker push`) |
| Webhook WhatsApp validado (`GET 200`) pero no llegan `POST` | La App de Meta aún no está suscrita al WABA (`subscribed_apps`) | Ejecutar `POST https://graph.facebook.com/v22.0/<WABA_ID>/subscribed_apps` con el `WHATSAPP_TOKEN` |
| `429 RATE_LIMIT_EXCEEDED` en `/api/agent/chat` | Más de 60 req/min desde la misma IP | Esperar 60s o ajustar `_RATE_LIMIT_PER_MIN` en `agent-chat/main.py` |
