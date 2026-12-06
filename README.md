# Khronos Chatbot - Tazas Personalizadas

Este proyecto es una solución integral de atención al cliente y ventas por WhatsApp para la tienda online de tazas personalizadas **Khronos**. El sistema utiliza un agente de Inteligencia Artificial (IA) para conversar naturalmente con los clientes, consultar inventario, responder preguntas frecuentes y gestionar la transición a un asesor humano cuando la venta se concreta.

## Problema que busca solucionar

La atención al cliente vía WhatsApp para tiendas online suele requerir la gestión manual de tareas repetitivas como responder dudas sobre envíos, pagos, precios y mostrar opciones de catálogo. Esto consume tiempo valioso, no es escalable y puede derivar en pérdida de ventas si el cliente no recibe una respuesta rápida y amigable.

## Propósito del sistema

Automatizar el primer contacto y la interacción principal con el cliente. El agente virtual asume el rol de un vendedor empático y dinámico, enfocado a un público joven. Su objetivo es:

- Resolver dudas frecuentes de forma instantánea.
- Guiar al usuario a través del catálogo de tazas recomendando opciones.
- Preparar la venta proporcionando datos de pago (Yape/Plin/Transferencia).
- Transmitir la conversación a un asesor humano únicamente para la validación del voucher de pago y la recolección de datos de envío.

## Funciones y Servicios Principales

- **Arquitectura Agéntica ReAct (Reasoning and Acting):** El sistema va más allá de un chatbot tradicional. Utiliza LangGraph para modelar un agente autónomo capaz de razonar sobre la intención del usuario, decidir qué herramientas ejecutar (como consultar stock o leer políticas) y evaluar si ya cuenta con información suficiente para emitir una respuesta final. Esta autonomía permite manejar flujos de conversación no lineales.
- **Consultas de Inventario Dinámicas:** Utiliza herramientas integradas (Tool Calling) para consultar el stock de tazas sin abrumar al cliente, mostrando sugerencias personalizadas de 2 a 3 opciones a la vez.
- **Base de Conocimientos y Preparación RAG:** Actualmente, dado que el volumen de información (FAQs, envíos, políticas) no es tan extenso, no se ha implementado un motor complejo de Retrieval-Augmented Generation (RAG) con bases vectoriales. Sin embargo, la arquitectura del agente y los servicios están totalmente **preparados y abiertos para una futura implementación de RAG** que permita manejar un conocimiento a gran escala.
- **Integración WhatsApp Cloud API:** Recibe mensajes y envía respuestas a través de un webhook conectado a Meta.
- **Dashboard de Administración (Live Chat):** Una interfaz web que permite a los asesores humanos monitorear las conversaciones en tiempo real y tomar el control del chat (human handoff) cuando el cliente está listo para pagar.
- **Seguridad (Guardrails):** Implementa barreras de entrada y salida para evitar Inyecciones de Prompts (Prompt Leakage) y garantizar que el bot no se desvíe de sus instrucciones de sistema.

## Arquitectura

El sistema opera bajo un modelo **Cliente-Servidor** y está construido en una arquitectura basada en **Microservicios** orquestados mediante contenedores Docker. A nivel interno, los microservicios backend implementan **Arquitectura Hexagonal (Puertos y Adaptadores)**, garantizando una clara separación entre la lógica de dominio (orquestador del chatbot) y las dependencias externas (bases de datos, API de WhatsApp, etc.). La comunicación integral del sistema combina consumo de **APIs REST** tradicionales con patrones de **Programación Reactiva y WebSockets** para gestionar la asincronía y garantizar actualizaciones bidireccionales en tiempo real (Real-Time).

- **Agent-Chat (Bot):** Servicio central de IA que procesa la lógica conversacional mediante agentes, se comunica con la API de WhatsApp, usa LLMs para la generación de texto y persiste el historial en DynamoDB.
- **Inventory-API:** Microservicio dedicado exclusivamente a la gestión de productos, sirviendo como una capa de abstracción hacia la base de datos de inventario.
- **Admin Dashboard:** Frontend para los operadores humanos. Está construido bajo una **arquitectura basada en componentes** y sigue fuertemente los principios de **Diseño Atómico (Atomic Design)** para garantizar la reusabilidad y escalabilidad de la UI. Se comunica vía WebSockets para obtener actualizaciones en tiempo real.
- **Infraestructura de Datos & IA:** Se apoya en DynamoDB (Local) para almacenamiento NoSQL y Ollama para la ejecución de Modelos de Lenguaje en local.

## Componentes y Stack Tecnológico

**Backend & Orquestación AI:**

- Python 3.11+
- FastAPI (APIs REST)
- LangChain & LangGraph (Orquestación del Agente ReAct)
- WebSockets (Comunicación en tiempo real)
- Boto3 (Cliente AWS para DynamoDB)

**Frontend (Admin Dashboard):**

- Angular 22 (con integración intensiva de Programación Reactiva vía RxJS)
- TypeScript

**Base de Datos & Servicios:**

- Amazon DynamoDB Local (Almacenamiento de Productos, FAQs y Memoria de sesión)
- Ollama (LLM Local - `qwen3-vl:8b`)
- Docker & Docker Compose (Contenerización y despliegue)
- Ngrok (Exposición segura de webhooks locales)

---

## Tutorial: Cómo ejecutar en local

### Pre-requisitos

1. Tener [Docker](https://docs.docker.com/get-docker/) instalado.
2. Ollama [Ollama](https://ollama.com/download) o usar [Docker](https://docs.docker.com/get-docker/) para ejecutar ollama.
3. Tener [Python 3.11+](https://www.python.org/downloads/) instalado.
4. Tener una cuenta en [Ngrok](https://ngrok.com/) y su CLI instalado (para exponer el webhook).
5. Cuenta de Meta Developer (WhatsApp Cloud API) para obtener los tokens de prueba.

### Paso 1: Configuración de Variables de Entorno

Clona el repositorio. En la carpeta `agent-chat`, copia el archivo de ejemplo para crear tu archivo `.env`:

```bash
cp agent-chat/.env.example agent-chat/.env
```

Edita el archivo `.env` e ingresa tus tokens de WhatsApp (Token, Phone Number ID y un Verify Token inventado por ti para el webhook), y las credenciales de AWS si planeas usar la nube en lugar de la base local.

### Paso 2: Levantar la Infraestructura Docker

En la raíz del proyecto, ejecuta Docker Compose para construir y levantar todos los servicios:

```bash
docker-compose up -d --build
```

> **Nota:** El contenedor `ollama-init` se encargará de descargar el modelo LLM automáticamente una vez que el servicio de Ollama esté listo.

### Paso 3: Inicializar la Base de Datos

Crea las tablas necesarias en tu DynamoDB local e inicializa la memoria de sesión ejecutando el script en la raíz:

```bash
# Opcional: crea un entorno virtual (venv) e instala boto3 si no lo tienes en el host
pip install boto3
python init_db.py
```

_(También puedes ejecutar scripts adicionales como `seed_dynamodb.py` para cargar productos de prueba al inventario si es necesario)._

### Paso 4: Exponer el Webhook

Para que WhatsApp pueda comunicarse con tu entorno local, utiliza ngrok para exponer el puerto donde corre `agent-chat` (8000):

```bash
ngrok http 8000
```

Copia la URL HTTPS generada por ngrok (ej: `https://abcd-123.ngrok.app`).

### Paso 5: Configurar WhatsApp Cloud API

1. Ve al panel de Meta for Developers.
2. Configura tu Webhook pegando la URL de ngrok seguida de `/whatsapp/webhook` (ej: `https://abcd-123.ngrok.app/whatsapp/webhook`).
3. Ingresa el `WHATSAPP_VERIFY_TOKEN` que definiste en tu `.env`.
4. Suscríbete a los eventos de `messages`.

### Paso 6: Probar el Sistema

- **Frontend:** Abre tu navegador y accede a `http://localhost:4200` para ver el Admin Dashboard en vivo.
- **Bot:** Envía un mensaje de WhatsApp al número de prueba de Meta. El bot debería responderte utilizando el contexto de la tienda "Khronos". Podrás ver el mensaje en tiempo real reflejado en tu dashboard de administrador.

---

## Arquitectura Serverless, Tools y Workflows (Proyecto 3)

El sistema evolucionó hacia una arquitectura agéntica de producción sobre **Azure Serverless**:

- **5 Tools Serverless (`azure-functions/`):** `check_inventory`, `get_faq_and_policies`, `calculate_shipping_quote`, `create_order` (idempotente) y `manage_order_fulfillment` sobre **Azure Functions v4 (Python 3.12)** y **Azure Table Storage**.
- **Orquestación Saga (`Azure Durable Functions`):** Validación, reserva de inventario idempotente, verificación de pago con reintentos exponenciales, notificación y compensación automática ante fallos.
- **Persistencia Hexagonal (Puertos y Adaptadores):** Memoria conversacional de LangGraph, contactos e inventario desacoplados detrás de puertos (`ContactsRepositoryPort`, `InventoryRepository`), con adaptadores intercambiables vía `PERSISTENCE_PROVIDER` entre **Azure Cosmos DB Serverless** (`cosmos-khronos-p3-5f98`), **Amazon DynamoDB** y memoria para pruebas.
- **FinOps, Seguridad y Observabilidad (`agent-chat/`):** Estrategia *Small-First*, caché TTL (`120s`), límite ReAct (`8` pasos), Dockerfiles multi-stage `non-root`, **Azure Key Vault** + **Managed Identity**, **Application Insights** (`/api/metrics`) y pipeline CI/CD con **Trivy** (`.github/workflows/ci-cd.yml`).

### Documentación del Proyecto 3
- [Documento Técnico Final (12 Pasos y Métricas Reales)](docs/PROYECTO3_DOCUMENTO_FINAL.md)
- [Presentación Ejecutiva (Solo Contenido + Marcadores de Diagramas)](docs/PRESENTACION_PROYECTO3.md)
- [Diagramas de Arquitectura (Mermaid listos para exportar)](docs/DIAGRAMAS_ARQUITECTURA.md)
- [Reporte de Pruebas E2E (Happy Path & Unhappy Path)](docs/REPORTE_PRUEBAS_E2E.md)
- [Guía de Usuario](docs/GUIA_USUARIO.md)
- [Guía de Administrador](docs/GUIA_ADMINISTRADOR.md)
- [Diagrama LangGraph Actualizado](agent-chat/DIAGRAMA_LANGGRAPH.md)
