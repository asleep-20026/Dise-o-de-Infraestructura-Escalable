# Reporte Formal de Pruebas E2E — Happy Path & Unhappy Path

**Proyecto:** Khronos Agentic Platform (Azure OpenAI + Azure Functions + Durable Functions + Azure Cosmos DB Serverless)  
**Archivo de pruebas:** [test_e2e_happy_unhappy_paths.py](../tests/e2e/test_e2e_happy_unhappy_paths.py)  
**Fecha de ejecución:** 2026-12-05 (`eastus2`)  
**Resultado global suite E2E:** **12 / 12 PASSED (100%)**  
**Resultado global suite completa (`pytest tests/ -v`):** **29 / 29 PASSED en `141.76s`** (14 unitarias + 3 integración + 12 E2E)

---

## 1. Casos Happy Path (6 / 6 PASSED)

| ID | Escenario | Alcance / Canal | Pasos & Verificaciones | Resultado Esperado vs Real Medido | Duración | Estado |
|---|---|---|---|---|---|---|
| `TC-E2E-HP-01` | **Jornada completa de compra multi-turno** | Live: Azure OpenAI + `func-khronos-p3-5f98` + `cosmos-khronos-p3-5f98` (`CosmosDBSaver`) | 1) Saludo y consulta de tazas mágicas (`check_inventory`).<br>2) Solicitud de cotización `PROD-003` a Surco (`calculate_shipping_quote`).<br>3) Confirmación de pedido sin re-pedir teléfono (`create_order`, `customer_phone == thread_id`).<br>4) Envío de código Yape `YAPE-E2E-998877` (`manage_order_fulfillment`) y polling de Durable Workflow. | Los 4 turnos ejecutaron tools reales (`200`/`201`/`202`), `hallucination_detected = false` en los 4 turnos, orden persistida con `customer_phone == thread_id`, workflow terminó `Completed / CONFIRMED` con `KHR-TRK-...`. Limpieza vía `delete_thread`. | `69.99s` | **PASS** |
| `TC-E2E-HP-02` | **Consulta de FAQs + Aceleración Caché TTL** | Live: `ServerlessToolsClient` → Azure Functions (`POST /api/tools/faq`) | 1) Consulta sobre días de entrega, horario y adelanto.<br>2) Repetición idéntica dentro del TTL (`120s`). | Respuesta real (`Miércoles y Sábados`), 2da invocación `cache_hit = true` (`0.00 ms` aprox.) y `tool_cache_hits == 1` en `MetricsRegistry`. | `1.02s` | **PASS** |
| `TC-E2E-HP-03` | **Cotización logística a provincia (Olva Courier)** | Live: Azure Functions (`POST /api/tools/quote`) | Cotizar `2` unidades de `PROD-001` hacia `Arequipa` con `is_province: true`. | `zone = PROVINCIA_OLVA`, `courier = Olva Courier`, `shipping_cost_pen = 18.0`, `total_pen = 40.0`, `advance_50_percent_pen = 20.0`. | `5.19s` | **PASS** |
| `TC-E2E-HP-04` | **Idempotencia en `create_order` y replay de Durable Workflow** | Live: Azure Functions + Durable Functions + Table Storage | 1) Enviar 2 veces `POST /api/tools/orders` con la misma `idempotency_key`.<br>2) Disparar 2 veces `POST /api/workflows/order-fulfillment` sobre el mismo `order_id`. | 1ra orden `201` (`idempotent_replay=false`), 2da `201` (`idempotent_replay=true`, mismo `order_id`). 1er workflow `Completed / CONFIRMED`; 2do disparo retornó `200` con `idempotent_replay=true`. | `3.75s` | **PASS** |
| `TC-E2E-HP-05` | **Recuperación automática ante fallo transitorio** | Live: Azure Durable Functions (`RetryOptions` exponencial) | Crear orden y lanzar workflow con `simulate_transient_failures: 1`. | Durable Functions reintentó automáticamente `verify_payment_activity` y completó `Completed / CONFIRMED`. | `9.11s` | **PASS** |
| `TC-E2E-HP-06` | **Canal WhatsApp completo (T&C interactivos → Agente → Imagen real)** | Canal WhatsApp (`process_whatsapp_message`, `InMemoryContactsAdapter`, Graph API mockeada) | 1) Primer mensaje sin aceptar T&C.<br>2) Evento `accept_terms` de botonera interactiva. | 1) Envía bienvenida + botonera T&C sin gastar LLM.<br>2) Persiste `terms_accepted=true` y envía imagen real `.../PROD-003.jpg`. | `0.02s` | **PASS** |

---

## 2. Casos Unhappy Path (6 / 6 PASSED)

| ID | Escenario | Alcance / Canal | Pasos & Verificaciones | Resultado Esperado vs Real Medido | Duración | Estado |
|---|---|---|---|---|---|---|
| `TC-E2E-UP-01` | **Bloqueo progresivo de Prompt Injection y escalamiento** | Orquestador REST (`POST /api/agent/chat` + `/api/metrics`) | Enviar 3 intentos consecutivos de *prompt injection* sobre el mismo `thread_id`. | Intentos 1 y 2 bloqueados (`rejected=true`, `tool_calls=0`, modelo principal no invocado). Intento 3 escala a humano (`request_handoff=true`) y `guardrail_blocks == 3`. | `0.05s` | **PASS** |
| `TC-E2E-UP-02` | **Derivación explícita a humano y rechazo de T&C en WhatsApp** | REST `/api/agent/chat` + WhatsApp (`process_whatsapp_message`) | 1) Solicitar explícitamente asesor humano en API.<br>2) Enviar `reject_terms` desde WhatsApp. | 1) `request_handoff=true`, `tool_calls=0`.<br>2) Guarda `terms_accepted=false`, `bot_status=human_handoff` y notifica derivación. | `0.02s` | **PASS** |
| `TC-E2E-UP-03` | **Fallo permanente de pago → Saga Rollback y restauración de stock** | Live: Azure Functions + Durable Functions + Table Storage | Consultar stock de `PROD-004`, crear orden de `2` unidades y lanzar workflow con `simulate_payment_failure: true`. | Workflow termina `Completed` con `output.status == "COMPENSATED"`, `stock_restored == true`, orden en estado `COMPENSATED` y stock en Azure Table Storage exactamente igual al inicial. | `5.02s` | **PASS** |
| `TC-E2E-UP-04` | **Códigos de error de negocio en APIs Serverless** | Live: Azure Functions (`func-khronos-p3-5f98`) | Probar: distrito `"Narnia"`, producto `"PROD-999"`, cantidad `99` y `GET /api/tools/orders/ORD-NO-EXISTE`. | `422 ERR_INVALID_DISTRICT` (con `suggested_districts`), `404 ERR_PRODUCT_NOT_FOUND`, `409 ERR_OUT_OF_STOCK` y `404 ERR_ORDER_NOT_FOUND`. | `1.34s` | **PASS** |
| `TC-E2E-UP-05` | **Seguridad `401` sin credenciales y corte de bucle infinito ReAct** | Live Azure Functions + API Orchestrator (`API_ACCESS_KEY`) | 1) Invocar `/api/tools/catalog` en Azure sin `x-functions-key`.<br>2) Invocar `/api/agent/chat` y `/api/metrics` sin `X-API-Key`.<br>3) Simular LLM en bucle infinito de `tool_calls` con `AGENT_MAX_REACT_STEPS=3`. | 1) Azure responde `401`.<br>2) FastAPI responde `401` sin clave y `200` con clave.<br>3) El grafo corta exactamente en `steps == 3` y entrega respuesta fallback segura. | `0.89s` | **PASS** |
| `TC-E2E-UP-06` | **Consulta fuera de dominio en vivo y detección activa de alucinación** | Live Azure OpenAI + Output Guardrail (`LLM-as-a-Judge`) | 1) Preguntar en vivo por *"laptops gamer y recojo en tienda física de Miraflores"*.<br>2) Simular respuesta alucinada ante juez estricto. | 1) En vivo aclara que es tienda 100% online de tazas (`hallucination_detected = false`).<br>2) En caso alucinado adjunta `[ALERTA DE ALUCINACIÓN...]`, `hallucination_detected = true` y `hallucinations_caught >= 1`. | `5.11s` | **PASS** |

---

## 3. Comando de Reproducción

```powershell
# Ejecutar únicamente los 12 test cases E2E (Happy & Unhappy Path)
.\venv\Scripts\python.exe -m pytest tests/e2e/test_e2e_happy_unhappy_paths.py -v

# Ejecutar la suite completa (29/29: Unit + Integration + E2E)
.\venv\Scripts\python.exe -m pytest tests/ -v
```
