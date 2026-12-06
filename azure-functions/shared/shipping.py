"""Reglas deterministas de tarifas de envío y calendario de entregas de Khronos."""
from __future__ import annotations

import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple


ZONE_1_DISTRICTS = {
    "miraflores", "san isidro", "surco", "santiago de surco", "san borja",
    "barranco", "jesus maria", "lince", "magdalena", "magdalena del mar",
    "pueblo libre", "san miguel",
}

ZONE_2_DISTRICTS = {
    "la molina", "chorrillos", "surquillo", "brena", "cercado de lima", "lima",
    "rimac", "los olivos", "independencia", "san martin de porres", "ate",
    "santa anita", "san juan de lurigancho", "san juan de miraflores",
    "villa maria del triunfo", "villa el salvador", "comas", "el agustino",
    "san luis", "la victoria",
}

ZONE_3_DISTRICTS = {
    "callao", "bellavista", "la perla", "la punta", "carmen de la legua",
    "ventanilla", "puente piedra", "carabayllo", "lurin", "pachacamac",
    "chaclacayo", "chosica", "lurigancho",
}

PROVINCE_CITIES = {
    "arequipa", "cusco", "trujillo", "chiclayo", "piura", "huancayo", "ica",
    "tacna", "iquitos", "cajamarca", "puno", "ayacucho", "chimbote", "pucallpa",
    "huanuco", "tarapoto", "tumbes", "juliaca", "huaraz", "moquegua",
}


def normalize_text(value: str) -> str:
    cleaned = unicodedata.normalize("NFKD", value or "")
    ascii_text = "".join(ch for ch in cleaned if not unicodedata.combining(ch))
    return " ".join(ascii_text.lower().strip().split())


def calculate_shipping_rate(district: str, is_province: bool = False) -> Optional[Dict[str, object]]:
    """Retorna zona, tarifa y modalidad para un distrito de Lima o ciudad de provincia."""
    norm = normalize_text(district)
    if not norm:
        return None

    if norm in ZONE_1_DISTRICTS:
        return {
            "zone": "LIMA_ZONA_1",
            "courier": "Delivery Propio Khronos",
            "shipping_cost": 10.00,
            "payment_mode": "Pre-pago junto al pedido",
        }
    if norm in ZONE_2_DISTRICTS:
        return {
            "zone": "LIMA_ZONA_2",
            "courier": "Delivery Propio Khronos",
            "shipping_cost": 12.00,
            "payment_mode": "Pre-pago junto al pedido",
        }
    if norm in ZONE_3_DISTRICTS:
        return {
            "zone": "LIMA_ZONA_3",
            "courier": "Delivery Propio Khronos",
            "shipping_cost": 15.00,
            "payment_mode": "Pre-pago junto al pedido",
        }
    if is_province or norm in PROVINCE_CITIES:
        return {
            "zone": "PROVINCIA_OLVA",
            "courier": "Olva Courier",
            "shipping_cost": 18.00,
            "payment_mode": "Referencial (Olva Courier pago en destino o coordinado)",
        }
    return None


def next_delivery_window(reference_utc: Optional[datetime] = None) -> Dict[str, str]:
    """Calcula la próxima fecha estimada (Miércoles o Sábado, 10:00 AM - 6:00 PM) tras 3 días hábiles."""
    now = reference_utc or datetime.now(timezone.utc)
    # Lima UTC-5
    lima_now = now - timedelta(hours=5)
    ready_date = lima_now + timedelta(days=3)
    # weekday(): Monday=0, Wednesday=2, Saturday=5
    while ready_date.weekday() not in (2, 5):
        ready_date += timedelta(days=1)

    day_name = "Miércoles" if ready_date.weekday() == 2 else "Sábado"
    return {
        "production_days": "2 a 3 días hábiles",
        "delivery_days": "Miércoles y Sábados",
        "delivery_hours": "10:00 AM - 6:00 PM",
        "estimated_delivery_date": f"{day_name} {ready_date.strftime('%Y-%m-%d')}",
    }


def suggested_districts() -> List[str]:
    return sorted(
        ["Miraflores", "San Isidro", "Surco", "San Borja", "La Molina", "Los Olivos", "Callao", "Arequipa", "Cusco", "Trujillo"]
    )
