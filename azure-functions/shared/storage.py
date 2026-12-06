"""Repositorio persistente sobre Azure Table Storage con fallback en memoria para pruebas."""
from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

SEED_PRODUCTS: List[Dict[str, Any]] = [
    {
        "id": "PROD-001",
        "name": "TAZA DE 15 OZ 3A SELLO NEGRO",
        "price": 11.00,
        "capacity_oz": 15,
        "stock": 25,
        "colors": ["Blanco"],
        "description": "Taza clásica de 15 onzas, sello negro.",
        "image_url": "https://ai-bots-images.s3.us-east-1.amazonaws.com/tazas/PROD-001.jpg",
    },
    {
        "id": "PROD-002",
        "name": "TAZA MAGICA DE 15 oz BRILLANTE",
        "price": 17.00,
        "capacity_oz": 15,
        "stock": 25,
        "colors": ["Negro"],
        "description": "Taza mágica que revela el diseño con líquidos calientes.",
        "image_url": "https://ai-bots-images.s3.us-east-1.amazonaws.com/tazas/PROD-002.jpg",
    },
    {
        "id": "PROD-003",
        "name": "TAZA MAGICA DE 11 oz ASA CORAZON BRILLANTE",
        "price": 14.50,
        "capacity_oz": 11,
        "stock": 25,
        "colors": ["Negro", "Rojo"],
        "description": "Taza mágica con asa en forma de corazón.",
        "image_url": "https://ai-bots-images.s3.us-east-1.amazonaws.com/tazas/PROD-003.jpg",
    },
    {
        "id": "PROD-004",
        "name": "TAZA 3D MAGICA BRILLANTE DE 11 OZ",
        "price": 18.50,
        "capacity_oz": 11,
        "stock": 25,
        "colors": ["Negro"],
        "description": "Taza mágica con efecto 3D.",
        "image_url": "https://ai-bots-images.s3.us-east-1.amazonaws.com/tazas/PROD-004.jpg",
    },
    {
        "id": "PROD-005",
        "name": "TAZA ASA CUCHARA 12 OZ",
        "price": 15.00,
        "capacity_oz": 12,
        "stock": 25,
        "colors": ["Rojo", "Rosa"],
        "description": "Taza que incluye una cuchara en el asa.",
        "image_url": "https://ai-bots-images.s3.us-east-1.amazonaws.com/tazas/PROD-005.jpg",
    },
    {
        "id": "PROD-006",
        "name": "TAZA BLANCA ASA Y FONDO DE COLOR 11 OZ",
        "price": 12.00,
        "capacity_oz": 11,
        "stock": 25,
        "colors": ["Rojo", "Rosa", "Verde", "Azul", "Celeste", "Negro"],
        "description": "Taza blanca con el asa y el interior de color.",
        "image_url": "https://ai-bots-images.s3.us-east-1.amazonaws.com/tazas/PROD-006.jpg",
    },
    {
        "id": "PROD-007",
        "name": "TAZA BLANCA ASA CORAZON ASA Y FONDO DE COLOR",
        "price": 14.00,
        "capacity_oz": 11,
        "stock": 25,
        "colors": ["Rojo", "Rosa"],
        "description": "Taza blanca con asa de corazón y fondo de color.",
        "image_url": "https://ai-bots-images.s3.us-east-1.amazonaws.com/tazas/PROD-007.jpg",
    },
    {
        "id": "PROD-008",
        "name": "TUMBLERS DE 20 OZ",
        "price": 30.00,
        "capacity_oz": 20,
        "stock": 25,
        "colors": ["Blanco", "Plata"],
        "description": "Tumbler térmico para bebidas frías o calientes.",
        "image_url": "https://ai-bots-images.s3.us-east-1.amazonaws.com/tazas/PROD-008.jpg",
    },
    {
        "id": "PROD-009",
        "name": "MUG DE ACERO COLOR BLANCO",
        "price": 28.00,
        "capacity_oz": 12,
        "stock": 25,
        "colors": ["Blanco"],
        "description": "Mug resistente de acero en color blanco.",
        "image_url": "https://ai-bots-images.s3.us-east-1.amazonaws.com/tazas/PROD-009.jpg",
    },
]

SEED_FAQS: List[Dict[str, str]] = [
    {"id": "FAQ-001", "pregunta": "¿Cuáles son los días de entrega?", "respuesta": "Realizamos entregas únicamente los días Miércoles y Sábados."},
    {"id": "FAQ-002", "pregunta": "¿En qué horario entregan los pedidos?", "respuesta": "El horario de entrega es de 10:00 AM a 6:00 PM."},
    {"id": "FAQ-003", "pregunta": "¿Aceptan pagos contra entrega?", "respuesta": "No, somos una tienda 100% online. Todos los pedidos requieren un 50% de adelanto para iniciar producción."},
    {"id": "FAQ-004", "pregunta": "¿Por qué medios puedo pagar?", "respuesta": "Aceptamos pagos por Yape, Plin y transferencia al BCP."},
    {"id": "FAQ-005", "pregunta": "¿Hacen envíos a provincia?", "respuesta": "Sí, realizamos envíos a todo el Perú a través de Olva Courier. El costo de envío se paga en destino."},
    {"id": "FAQ-006", "pregunta": "¿Cuánto tiempo tarda la producción de una taza personalizada?", "respuesta": "La producción toma de 2 a 3 días hábiles una vez confirmado el diseño y realizado el adelanto."},
    {"id": "FAQ-007", "pregunta": "¿Qué pasa si la taza llega rota?", "respuesta": "Si tu pedido llega dañado, tienes un máximo de 24 horas para enviarnos fotos del paquete y procederemos con el reemplazo sin costo adicional."},
    {"id": "FAQ-008", "pregunta": "¿Tienen tienda física?", "respuesta": "No contamos con tienda física. Toda nuestra operación es 100% virtual."},
    {"id": "FAQ-009", "pregunta": "¿Puedo cancelar mi pedido y pedir reembolso?", "respuesta": "Solo se pueden cancelar pedidos si aún no han entrado a producción (primeras 12 horas). Si ya se empezó a fabricar el diseño personalizado, no hay reembolsos."},
    {"id": "FAQ-010", "pregunta": "¿Qué características tiene la taza mágica?", "respuesta": "La taza mágica es de color oscuro cuando está fría. Al verter líquido caliente, revela gradualmente el diseño impreso."},
    {"id": "FAQ-011", "pregunta": "¿Los diseños pueden incluir fotos?", "respuesta": "Sí, podemos imprimir fotos, textos, logos o cualquier diseño sin costo adicional, siempre que nos envíes la imagen en buena calidad."},
]


class KhronosTableRepository:
    """Abstracción unificada sobre Azure Table Storage y backend en memoria."""

    TABLES = (
        "KhronosProducts",
        "KhronosFAQ",
        "KhronosOrders",
        "KhronosIdempotency",
        "KhronosAuditLogs",
    )

    def __init__(self, in_memory: Optional[bool] = None, connection_string: Optional[str] = None):
        self._lock = threading.RLock()
        env_mem = os.getenv("USE_INMEMORY_STORAGE", "false").lower() == "true"
        conn = (
            connection_string
            or os.getenv("KHRONOS_STORAGE_CONNECTION_STRING")
            or os.getenv("AzureWebJobsStorage")
            or ""
        )
        if in_memory is True or env_mem or not conn or conn == "UseDevelopmentStorage=true":
            self.in_memory = True
            self._conn_str = ""
        else:
            self.in_memory = False
            self._conn_str = conn

        self._service_client = None
        self._tables_initialized = False
        self._mem: Dict[str, Dict[str, Dict[str, Any]]] = {t: {} for t in self.TABLES}
        if self.in_memory:
            self.seed_all(overwrite=False)

    def _get_service_client(self):
        if self._service_client is None:
            from azure.data.tables import TableServiceClient
            self._service_client = TableServiceClient.from_connection_string(self._conn_str)
        if not self._tables_initialized:
            for t in self.TABLES:
                try:
                    self._service_client.create_table_if_not_exists(t)
                except Exception:
                    pass
            self._tables_initialized = True
        return self._service_client

    def _table(self, name: str):
        return self._get_service_client().get_table_client(name)

    def ping(self) -> Dict[str, Any]:
        if self.in_memory:
            return {"backend": "in_memory", "status": "ok"}
        svc = self._get_service_client()
        list(svc.list_tables(results_per_page=1))
        return {"backend": "azure_table_storage", "status": "ok"}

    def seed_all(self, overwrite: bool = False) -> Dict[str, int]:
        products_seeded = 0
        faqs_seeded = 0
        with self._lock:
            existing_products = {p["id"]: p for p in self.list_products()}
            for p in SEED_PRODUCTS:
                if overwrite or p["id"] not in existing_products:
                    self._upsert_product(p)
                    products_seeded += 1
            existing_faqs = {f["id"]: f for f in self.list_faqs()}
            for f in SEED_FAQS:
                if overwrite or f["id"] not in existing_faqs:
                    self._upsert_faq(f)
                    faqs_seeded += 1
        return {"products_seeded": products_seeded, "faqs_seeded": faqs_seeded}

    @staticmethod
    def _serialize_product(p: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "PartitionKey": "PRODUCT",
            "RowKey": str(p["id"]),
            "name": str(p["name"]),
            "price": float(p["price"]),
            "capacity_oz": int(p.get("capacity_oz", 11)),
            "stock": int(p.get("stock", 25)),
            "colors_json": json.dumps(p.get("colors", [])),
            "description": str(p.get("description", "")),
            "image_url": str(p.get("image_url", "")),
        }

    @staticmethod
    def _deserialize_product(entity: Dict[str, Any]) -> Dict[str, Any]:
        colors = entity.get("colors")
        if colors is None:
            colors = json.loads(entity.get("colors_json", "[]"))
        return {
            "id": entity.get("RowKey") or entity.get("id"),
            "name": entity["name"],
            "price": float(entity["price"]),
            "capacity_oz": int(entity.get("capacity_oz", 11)),
            "stock": int(entity.get("stock", 0)),
            "colors": colors,
            "description": entity.get("description", ""),
            "image_url": entity.get("image_url", ""),
        }

    def _upsert_product(self, product: Dict[str, Any]) -> None:
        if self.in_memory:
            self._mem["KhronosProducts"][product["id"]] = dict(product)
            return
        self._table("KhronosProducts").upsert_entity(self._serialize_product(product))

    def _upsert_faq(self, faq: Dict[str, str]) -> None:
        if self.in_memory:
            self._mem["KhronosFAQ"][faq["id"]] = dict(faq)
            return
        entity = {
            "PartitionKey": "FAQ",
            "RowKey": faq["id"],
            "pregunta": faq["pregunta"],
            "respuesta": faq["respuesta"],
        }
        self._table("KhronosFAQ").upsert_entity(entity)

    def list_products(self) -> List[Dict[str, Any]]:
        if self.in_memory:
            items = [dict(v) for v in self._mem["KhronosProducts"].values()]
        else:
            entities = self._table("KhronosProducts").query_entities("PartitionKey eq 'PRODUCT'")
            items = [self._deserialize_product(dict(e)) for e in entities]
        items.sort(key=lambda x: x["id"])
        return items

    def get_product(self, product_id_or_name: str) -> Optional[Dict[str, Any]]:
        target = (product_id_or_name or "").strip().lower()
        for p in self.list_products():
            if p["id"].lower() == target or target in p["name"].lower():
                return p
        return None

    def adjust_stock(self, product_id: str, delta: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            product = self.get_product(product_id)
            if not product:
                return None
            new_stock = int(product["stock"]) + int(delta)
            if new_stock < 0:
                return None
            product["stock"] = new_stock
            self._upsert_product(product)
            return product

    def list_faqs(self) -> List[Dict[str, str]]:
        if self.in_memory:
            items = [dict(v) for v in self._mem["KhronosFAQ"].values()]
        else:
            entities = self._table("KhronosFAQ").query_entities("PartitionKey eq 'FAQ'")
            items = [
                {"id": e["RowKey"], "pregunta": e["pregunta"], "respuesta": e["respuesta"]}
                for e in entities
            ]
        items.sort(key=lambda x: x["id"])
        return items

    def get_idempotency(self, key: str) -> Optional[Dict[str, Any]]:
        if self.in_memory:
            return self._mem["KhronosIdempotency"].get(key)
        try:
            entity = self._table("KhronosIdempotency").get_entity("IDEM", key)
            return {
                "status_code": int(entity["status_code"]),
                "body": json.loads(entity["body_json"]),
            }
        except Exception:
            return None

    def save_idempotency(self, key: str, status_code: int, body: Dict[str, Any]) -> None:
        if self.in_memory:
            self._mem["KhronosIdempotency"][key] = {"status_code": status_code, "body": body}
            return
        entity = {
            "PartitionKey": "IDEM",
            "RowKey": key,
            "status_code": int(status_code),
            "body_json": json.dumps(body, ensure_ascii=False),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self._table("KhronosIdempotency").upsert_entity(entity)

    def upsert_order(self, order: Dict[str, Any]) -> Dict[str, Any]:
        order["updated_at"] = datetime.now(timezone.utc).isoformat()
        if self.in_memory:
            self._mem["KhronosOrders"][order["order_id"]] = dict(order)
            return dict(order)
        entity = {
            "PartitionKey": "ORDER",
            "RowKey": order["order_id"],
            "status": str(order.get("status", "")),
            "customer_phone": str(order.get("customer_phone", "")),
            "payload_json": json.dumps(order, ensure_ascii=False),
            "updated_at": order["updated_at"],
        }
        self._table("KhronosOrders").upsert_entity(entity)
        return order

    def get_order(self, order_id: str) -> Optional[Dict[str, Any]]:
        if self.in_memory:
            o = self._mem["KhronosOrders"].get(order_id)
            return dict(o) if o else None
        try:
            entity = self._table("KhronosOrders").get_entity("ORDER", order_id)
            return json.loads(entity["payload_json"])
        except Exception:
            return None

    def append_audit(self, event: Dict[str, Any]) -> None:
        ts = datetime.now(timezone.utc).isoformat()
        record = {"timestamp": ts, **event}
        if self.in_memory:
            key = f"{ts}-{uuid.uuid4().hex[:8]}"
            self._mem["KhronosAuditLogs"][key] = record
            return
        try:
            entity = {
                "PartitionKey": ts[:10],
                "RowKey": f"{int(datetime.now(timezone.utc).timestamp() * 1000)}-{uuid.uuid4().hex[:6]}",
                "event_type": str(record.get("event_type", "UNKNOWN")),
                "trace_id": str(record.get("trace_id", "")),
                "payload_json": json.dumps(record, ensure_ascii=False),
            }
            self._table("KhronosAuditLogs").upsert_entity(entity)
        except Exception:
            pass
