from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SenaLSPBase(BaseModel):
    glosa: str = Field(..., min_length=1, max_length=80)
    significado: Optional[str] = Field(None, max_length=200)
    palabras_clave: Optional[str] = None
    fuente: Optional[str] = Field(None, max_length=300)
    es_demostracion: bool = False

    @field_validator("glosa")
    @classmethod
    def _glosa_normalizada(cls, v: str) -> str:
        # Convención de glosas: mayúsculas, palabras unidas por guion
        # ("mesa de partes" -> "MESA-DE-PARTES").
        v = "-".join(v.strip().upper().replace("_", " ").replace("-", " ").split())
        if not v:
            raise ValueError("La glosa no puede quedar vacía")
        return v


class SenaLSPCreate(SenaLSPBase):
    pass


class SenaLSPUpdate(SenaLSPBase):
    pass


class SenaLSPOut(SenaLSPBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    estado: str
    tiene_video: bool
    video_tipo: Optional[str] = None
    video_tamano: Optional[int] = None
    validado_por: Optional[str] = None
    actualizado_en: Optional[datetime] = None


class SenaPublicaOut(BaseModel):
    """Lo mínimo que necesita el reproductor del sitio público."""

    id: int
    glosa: str
    significado: Optional[str] = None
    es_demostracion: bool
    video_url: Optional[str] = None


class InterpretacionLSPOut(BaseModel):
    disponible: bool
    demostracion: bool = False
    texto: str
    senas: list[SenaPublicaOut] = []


class FaltanteLSP(BaseModel):
    palabra: str
    dependencias: int


class CoberturaLSPOut(BaseModel):
    dependencias_activas: int
    con_interpretacion: int
    porcentaje: Optional[float] = None
    faltantes_top: list[FaltanteLSP] = []
