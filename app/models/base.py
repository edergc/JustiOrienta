import re
import unicodedata
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import Column, DateTime

from app.database import Base

__all__ = ["Base", "normalizar", "TimestampMixin", "ahora_utc", "ahora_lima", "a_hora_lima", "dia_lima_a_utc", "ZONA_LIMA"]


def ahora_utc() -> datetime:
    """UTC "naive" (sin tzinfo) -- coherente con cómo SQLite/las columnas
    DateTime ya almacenan todo en este proyecto. Reemplaza datetime.utcnow(),
    obsoleto desde Python 3.12."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# La base guarda UTC (ahora_utc) y el navegador lo pasa a la hora local; lo
# que el servidor muestra por su cuenta (Excel, PDF, nombres de archivo, el
# año del código de solicitud, los filtros "desde/hasta" por día) tiene que
# hablar en hora de Lima. Perú no tiene horario de verano desde 1994, así
# que basta un desfase fijo y no hace falta el paquete tzdata en Windows.
ZONA_LIMA = timezone(timedelta(hours=-5), "America/Lima")


def ahora_lima() -> datetime:
    """Hora de Lima "naive", para mostrar -- nunca para guardar en la base."""
    return datetime.now(ZONA_LIMA).replace(tzinfo=None)


def a_hora_lima(valor_utc: "datetime | None") -> "datetime | None":
    """Convierte un datetime UTC naive (como sale de la base) a hora de Lima."""
    if valor_utc is None:
        return None
    return valor_utc.replace(tzinfo=timezone.utc).astimezone(ZONA_LIMA).replace(tzinfo=None)


def dia_lima_a_utc(dia: date, fin: bool = False) -> datetime:
    """Inicio (o fin, inclusive) de un día calendario de Lima, en UTC naive,
    para comparar contra las columnas de la base."""
    hora = time.max if fin else time.min
    local = datetime.combine(dia, hora, tzinfo=ZONA_LIMA)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def normalizar(texto: str) -> str:
    """minúsculas, sin tildes, sin signos, espacios simples -- usado para búsqueda."""
    if not texto:
        return ""
    texto = texto.lower().strip()
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = re.sub(r"[^a-z0-9\s]", " ", texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    return texto


class TimestampMixin:
    creado_en = Column(DateTime, default=ahora_utc, nullable=False)
    actualizado_en = Column(DateTime, default=ahora_utc, onupdate=ahora_utc, nullable=False)
