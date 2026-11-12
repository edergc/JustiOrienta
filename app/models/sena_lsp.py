from sqlalchemy import Boolean, Column, Integer, LargeBinary, String, Text
from sqlalchemy.orm import deferred

from app.models.base import Base, TimestampMixin


class SenaLSP(Base, TimestampMixin):
    """Una seña de Lengua de Señas Peruana (LSP) grabada en video por una
    persona que sabe LSP -- la pieza básica del intérprete virtual (ver
    app/lsp.py, que encadena estas señas para armar cada respuesta).

    Por qué clips grabados y no una IA que genere las señas: un video o un
    avatar generado "parece" señar, pero los movimientos pueden no
    significar nada -- y la persona sorda no tiene forma de notarlo. El
    sistema solo encadena señas que una persona real grabó y que un(a)
    admin aprobó (mismo principio de "nunca inventar" de app/nlp.py).

    glosa: nombre convencional de la seña en mayúsculas (ej. "MESA-DE-PARTES",
      "PISO", "11"), como se anota en lingüística de lenguas de señas.
    palabras_clave: frases en castellano, separadas por coma, que esta seña
      representa dentro de un nombre de dependencia (ej. "mesa de partes,
      mesa de partes unica"). La glosa misma también cuenta como frase.
    video: el clip en sí, guardado en la base de datos (no en disco) a
      propósito -- así viaja en el mismo respaldo de backup_db.py que todo
      lo demás, y no se pierde en plataformas con disco efímero.
    es_demostracion: seña de prueba (sin intérprete real detrás) para ver el
      flujo completo antes de grabar. Nunca se muestra al público salvo con
      LSP_MODO_DEMO=true (ver app/config.py)."""

    __tablename__ = "senas_lsp"

    id = Column(Integer, primary_key=True, index=True)
    glosa = Column(String(80), unique=True, index=True, nullable=False)
    significado = Column(String(200), nullable=True)
    palabras_clave = Column(Text, nullable=True)

    # deferred: los listados (panel, motor de interpretación) nunca cargan
    # los bytes del video -- solo el endpoint que lo sirve.
    video = deferred(Column(LargeBinary, nullable=True))
    video_tipo = Column(String(50), nullable=True)
    video_tamano = Column(Integer, nullable=True)

    es_demostracion = Column(Boolean, default=False, nullable=False)
    fuente = Column(String(300), nullable=True)

    # revision -> activo | inactivo (mismo vocabulario que Dependencia)
    estado = Column(String(20), default="revision", index=True, nullable=False)
    validado_por = Column(String(200), nullable=True)

    @property
    def tiene_video(self) -> bool:
        return bool(self.video_tamano)

    def __repr__(self):
        return f"<SenaLSP {self.glosa} ({self.estado})>"
