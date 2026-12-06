# Guion de Presentación: Proyecto Final

## 🛑 PARTE 1: LA TEORÍA Y ARQUITECTURA (10 minutos)

### Diapositiva 0: Portada

- **Alumno:** Joseph Daniel Arotoma - AI Engineer
- **Curso:** Fundamentos de Arquitecturas LLM
- **Título:** Asistente de Soporte "Khronos" para ventas con Grounding y Control de Alucinación.
- **Opción Elegida:** "He elegido desarrollar la Opción 2: Asistente de Soporte con Grounding y Control de Alucinación."

### Diapositiva 1: Contexto

- **Objetivo del Proyecto:** Construir un chatbot transaccional para "Khronos" (Tienda de Tazas) que los clientes _resuelvan dudas_, basando sus respuestas en una fuente de verdad estricta.
- **Contexto del problema:** El asistente de ventas Khronos tiene la responsabilidad de proporcionar información precisa y actualizada sobre los productos y políticas de la empresa.

### Diapositiva 3: Arquitectura del sistema

- **Canal de Entrada:** Meta WhatsApp Cloud API se comunica con nuestro webhook.
- **backend** FastAPI recibe los mensajes y los delega asíncronamente como tareas en segundo plano.
- **Orquestador:** El agente de LangGraph toma el control de la conversación.
- **Base de Datos (DynamoDB):** Se usa como _Base de Conocimiento_ para inyectar contexto (RAG) y como _Checkpointer_ para recordar el historial de cada número de teléfono.
- **Capa de Inferencia:** Se usan LLM de terceros para inferencia, azure openAI gpt-5-2 para despliegue y qwen3-vl:8b local con Ollama para pruebas.
- **Nube**: Se usa render para un despliegue rapido mediante un archivo BluePrint.

### Diapositiva 4: Arquitectura del Agente

- **Input Guardrail:** Nodo de clasificación que filtra Prompt Injections y comportamientos evasivos.
- **Grounding / RAG:** Si la pregunta es válida, el LLM usa las "Herramientas" (Tools) para consultar las tablas de DynamoDB (`TazasFAQ` y `TazasProducts`).
- **Output Guardrail (La Heurística):** El nodo `output_guardrail_node` actúa como un **LLM-as-a-Judge**. y es un nodo de control de alucinaciones.

### Diapositiva 5: Límites del Sistema

1. **Latencia:** El Output Guardrail suma latencia al usuario porque hacemos dos llamadas secuenciales al LLM.
2. **Falsos Positivos:** El LLM-as-a-judge a veces puede ser demasiado estricto con deducciones naturales.
3. **Escalabilidad:** El RAG usado ahora mismo es tabular (búsqueda lineal/scan). A futuro debería migrar a una Base de Datos Vectorial para soportar millones de catálogos.

---

## 💻 PARTE 2: LA DEMOSTRACIÓN TÉCNICA

### Diapositiva 6: Escenarios de Evaluación

**Escenario 1: Forzando la Alucinación (Sin Grounding)**

- **Objetivo:** Mostrar cómo se comporta el modelo LLM crudo cuando se le corta el acceso a la base de conocimiento de DynamoDB.
- **Lo que demostraremos:** Al preguntarle por tiempos de envío, el modelo, intentando ser útil por su alineamiento básico, inventará políticas de entrega falsas asumiendo un rol genérico.

**Escenario 2: Recuperación Real (Con Grounding)**

- **Objetivo:** Activar el flujo RAG completo.
- **Lo que demostraremos:** El agente invocará la herramienta de consulta, irá a DynamoDB, recuperará los datos reales (entregas en 2-3 días hábiles vía Olva Courier) y los usará para generar una respuesta veraz y restringida a las reglas del negocio.
