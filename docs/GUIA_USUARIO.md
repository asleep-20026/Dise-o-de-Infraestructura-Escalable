# Guía de Usuario — Khronos Agentic Assistant (Proyecto 3)

**Versión:** 2.0 (Agente ReAct + Tools Serverless + Durable Functions)  
**Tienda:** Khronos — Tazas Personalizadas (Operación 100% Online, Perú)

---

## 1. ¿Qué puedes hacer con el asistente KhronosGen?

KhronosGen es un agente inteligente conversacional diseñado para ayudarte de principio a fin en tu compra de tazas personalizadas:

1. **Explorar el catálogo en tiempo real**: Consultar modelos disponibles, precios en soles (`S/.`), capacidades (11 oz, 12 oz, 15 oz, 20 oz), colores, stock actualizado y ver fotografías reales de cada taza.
2. **Resolver dudas y políticas**: Consultar horarios de entrega, días de despacho (miércoles y sábados), envíos a provincia vía Olva Courier, tiempos de producción (2 a 3 días hábiles), personalización con fotos/logos y política de garantía/reemplazos.
3. **Cotizar exactamente tu pedido y envío**: Obtener el cálculo oficial del producto + tarifa de envío según tu distrito en Lima o ciudad en provincia, el monto total y el adelanto del **50%** requerido para iniciar producción.
4. **Registrar tu pedido sin duplicados**: Generar un código oficial de orden (`ORD-YYYYMMDD-XXXXXX`) junto con las cuentas oficiales de pago (Yape/Plin y BCP).
5. **Confirmar tu pago y seguir el estado de tu pedido**: Activar automáticamente la reserva de stock y verificación de pago mediante un flujo serverless durable, y consultar tu código de seguimiento (`KHR-TRK-...`) en cualquier momento.
6. **Hablar con un asesor humano**: Si deseas atención personalizada, validar un diseño complejo o solicitar ayuda humana explícitamente, el agente transfiere tu conversación en vivo al dashboard de asesores.

---

## 2. Canales de Acceso Disponibles

### Canal A: WhatsApp (Canal Principal de Clientes)
1. Escribe un saludo al número de WhatsApp oficial de **Khronos**.
2. En tu primera interacción recibirás una **botonera interactiva de Términos y Condiciones**:
   - Pulsa **Aceptar** para habilitar al asistente inteligente.
   - Si pulsas **Rechazar**, el sistema te derivará automáticamente con un asesor humano.
3. Conversa en lenguaje natural (sin menús numéricos).

### Canal B: API REST (`/api/agent/chat`) — Integración Web / Swagger UI
Puedes probar o integrar el agente directamente desde la interfaz interactiva Swagger en `/docs` o mediante una petición HTTP `POST`:

```bash
curl -X POST "https://ca-khronos-agent-p3-5f98.happyrock-123809cc.eastus2.azurecontainerapps.io/api/agent/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "thread_id": "51999111222",
    "message": "Hola, busco una taza mágica con asa de corazón y envío a Surco, Av. Benavides 1230 frente al parque."
  }'
```
*(En desarrollo local usa `http://localhost:8000/api/agent/chat`.)*

**Respuesta esperada (JSON):**
```json
{
  "trace_id": "7f3b...",
  "thread_id": "51999111222",
  "response": "La Taza Mágica 11 oz Asa Corazón cuesta S/. 14.50...",
  "request_handoff": false,
  "rejected": false,
  "steps": 3,
  "tool_calls": 2,
  "tool_errors": 0,
  "hallucination_detected": false,
  "latency_ms": 1420.5
}
```

### Canal C: Panel de Asesores Humanos (Admin Dashboard)
Disponible en `https://ca-khronos-admin-p3-5f98.happyrock-123809cc.eastus2.azurecontainerapps.io` (o `http://localhost:4200` en local) para que el equipo de atención visualice conversaciones en tiempo real vía WebSockets y tome el control cuando el cliente concreta el pago o solicita un humano.

---

## 3. Flujo Recomendado de Compra Paso a Paso

| Paso | Qué escribe el cliente | Qué hace el agente internamente |
|---|---|---|
| **1. Exploración** | *"¿Qué tazas mágicas tienen disponibles?"* | Invoca `check_inventory` y muestra 2–3 opciones con nombre comercial, precio e imagen (sin exponer IDs internos). |
| **2. Dudas** | *"¿Qué días entregan y cuánto demora?"* | Invoca `get_faq_and_policies` y responde con fechas/horarios oficiales (Miércoles y Sábados, 10 AM – 6 PM). |
| **3. Datos de envío** | *"Quiero la taza mágica asa corazón para Surco, Av. Benavides 1500, frente al parque"* | Verifica distrito/dirección/referencia e invoca `calculate_shipping_quote` para obtener tarifa de Zona 1 (`S/. 10.00`), total (`S/. 24.50`) y adelanto (`S/. 12.25`). |
| **4. Confirmación** | *"Sí, confírmame el pedido"* | Invoca `create_order` con clave de idempotencia y entrega el `order_id` + cuentas Yape/Plin/BCP. |
| **5. Pago y derivación** | *"Ya pagué por Yape, código YAPE-998877"* *(o foto de voucher)* | Invoca `manage_order_fulfillment(action='start')` -> ejecuta el Durable Workflow en segundo plano y **pausa automáticamente el bot (`human_handoff`)** pasando el chat al asesor/diseñador humano para confirmar pago y coordinar el diseño. |
| **6. Consulta de estado** | *"¿Cómo va mi pedido ORD-..."* | Invoca `manage_order_fulfillment(action='status')` y muestra estado en tiempo real. |

---

## 4. Reglas y Límites Importantes del Sistema

- **Sin tienda física:** Todas las entregas se realizan por delivery en Lima Metropolitana/Callao o vía Olva Courier a provincias.
- **Adelanto obligatorio del 50%:** No trabajamos contra entrega; toda producción inicia tras confirmar el 50% de adelanto.
- **Personalización posterior al pago:** Para agilizar tu compra, el asesor de diseño coordinará tus fotos, frases o logos inmediatamente después de validar el adelanto.
- **Seguridad y respeto:** Si el sistema detecta lenguaje ofensivo, repeticiones sin sentido o intentos de manipular las instrucciones internas del bot, bloqueará la consulta y podrá derivar la conversación a un asesor humano.
- **Transparencia:** Si preguntas por un producto o política inexistente, el asistente indicará que no dispone de ese dato en lugar de inventarlo.
