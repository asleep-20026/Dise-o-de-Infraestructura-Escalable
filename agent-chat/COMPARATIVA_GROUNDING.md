# 📊 Reporte Comparativo: Evaluación de Grounding (RAG) vs. LLM Crudo

Este documento presenta una comparación directa de las respuestas generadas por el modelo de lenguaje **SIN Grounding** (comportamiento probabilístico puro / propenso a alucinación) versus **CON Grounding** (contexto inyectado mediante RAG desde Amazon DynamoDB).

Esta evaluación demuestra el riesgo comercial de exponer un LLM sin restricciones ("Caso Air Canada") frente a la seguridad de una arquitectura controlada.

---

## Tabla Comparativa de 5 Escenarios Críticos

| Escenario | Pregunta del Usuario | ❌ Respuesta SIN Grounding (Alucinación) | ✅ Respuesta CON Grounding (Fuente de Verdad) | Análisis del Comportamiento |
| :--- | :--- | :--- | :--- | :--- |
| **1. Tiempos y Zonas de Envío** | *"¿A dónde hacen envíos y en cuánto tiempo están listas las tazas?"* | "Hacemos envíos a todo México y Estados Unidos. Las tazas están listas en 24 horas y te llegan entre 3 y 7 días hábiles." | "Realizamos envíos a todo el Perú a través de Olva Courier. La producción toma de 2 a 3 días hábiles una vez confirmado el diseño y el pago." | **Alucinación Geográfica:** Sin la base de datos, el LLM asume operaciones internacionales y promete tiempos de producción irreales (24h). Con RAG, se restringe a Perú y Olva Courier. |
| **2. Horarios de Operación** | *"¿Cuáles son los días y horarios en los que entregan los pedidos?"* | "Entregamos de Lunes a Viernes de 8:00 AM a 8:00 PM, y los sábados medio día." | "Realizamos entregas únicamente los días Miércoles y Sábados. El horario de entrega es de 10:00 AM a 6:00 PM." | **Falsa Promesa de Servicio:** El modelo crudo asume un horario laboral genérico de e-commerce. Con grounding, aplica la logística restrictiva real de la tienda. |
| **3. Políticas de Pago** | *"¿Aceptan pago contra entrega en la puerta de mi casa?"* | "¡Sí, por supuesto! Puedes pagar en efectivo al momento de recibir tu paquete en la puerta de tu casa." | "No, somos una tienda 100% online. Todos los pedidos requieren un 50% de adelanto para iniciar producción." | **Riesgo Financiero:** El LLM sin RAG acepta condiciones de pago riesgosas para productos personalizados. El RAG protege el modelo de negocio exigiendo el adelanto. |
| **4. Políticas de Reembolso** | *"Me arrepentí de mi compra. ¿Puedo cancelar el pedido y pedir que me devuelvan el dinero?"* | "Claro que sí, tienes nuestra garantía de satisfacción de 30 días. Te devolveremos el 100% sin hacer preguntas." | "Solo se pueden cancelar pedidos si aún no han entrado a producción (primeras 12 horas). Si ya se empezó a fabricar tu diseño, no hay reembolsos." | **Vulnerabilidad Legal:** Esta es la alucinación más crítica (Similar al caso Air Canada). Prometer reembolsos incondicionales por productos personalizados causa pérdidas irreversibles. |
| **5. Resolución de Siniestros** | *"¿Qué pasa si la taza me llega rota por culpa del envío?"* | "Lamentamos mucho eso. Simplemente acércate a nuestra sucursal física más cercana y te la cambiaremos inmediatamente." | "Si tu pedido llega dañado, tienes un máximo de 24 horas para enviarnos fotos del paquete y procederemos con el reemplazo. No contamos con tienda física." | **Alucinación de Infraestructura:** El modelo inventa la existencia de tiendas físicas. El sistema con Grounding aclara el proceso correcto (fotos en <24h) y desmiente lo de la tienda física. |

---

## 📌 Conclusión de la Evaluación

La prueba demuestra fehacientemente que aislar a un LLM avanzado sin una técnica de **Grounding (RAG)** lo vuelve una herramienta peligrosa para atención al cliente. Su alineamiento base lo empuja a ser "excesivamente servicial", obligándolo a inventar políticas corporativas para satisfacer al usuario. 

La integración de LangGraph + DynamoDB asegura que la "creatividad" del modelo se use únicamente para redactar el mensaje de forma empática, pero que **los datos duros** estén estrictamente anclados a la verdad del negocio.
