"""Intérprete virtual de Lengua de Señas Peruana (LSP).

Cómo funciona: Justicia Orienta no redacta respuestas libres -- cada
respuesta tiene siempre la misma forma (qué dependencia, en qué piso, en qué
sede). Por eso no hace falta "traducir cualquier texto a señas" (algo que hoy
no existe de forma confiable para la LSP): basta con un vocabulario cerrado
de señas grabadas por una persona que sabe LSP (ver app/models/sena_lsp.py)
y una plantilla que las encadena en orden.

Regla central, la misma de app/nlp.py: nunca inventar. Si a una respuesta le
falta aunque sea una seña, el intérprete NO se muestra incompleto ni rellena
el hueco con otra cosa: devuelve disponible=False, el ciudadano ve el texto y
la opción de pedir un intérprete humano, y la palabra faltante queda contada
en la cobertura del panel (para saber qué conviene grabar primero).

IMPORTANTE -- validación lingüística: la LSP tiene su propio orden de
palabras, distinto al del castellano. PLANTILLA_UBICACION y el orden en que
se recorren los nombres de dependencia son un punto de partida razonable,
pero deben revisarse con un(a) intérprete certificado(a) y personas sordas
usuarias antes de publicar. Cambiar el orden se hace aquí, en un solo lugar.
"""
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

from sqlalchemy.orm import Session

from app import models
from app.config import settings
from app.models.base import normalizar

# Palabras de unión del castellano que no se señan por separado dentro de un
# nombre ("Juzgado DE Familia", "Sala DEL Trabajo"). "n"/"nro" vienen de
# "N°"/"Nro." una vez normalizados.
PALABRAS_VACIAS = {"de", "del", "la", "el", "los", "las", "y", "e", "en", "a", "al", "n", "nro"}

# "1er", "2do", "3ro", "11vo"... -> "1", "2", "3", "11": la seña del número
# es la misma; el orden ordinal lo da el contexto.
_ORDINAL = re.compile(r"^(\d+)(er|ra|ro|do|da|to|ta|vo|va|no|na|mo|ma)$")

# Glosas fijas que usa la plantilla (deben existir como señas aprobadas).
GLOSA_PISO = "PISO"
GLOSA_OTRA_SEDE = "OTRA-SEDE"

# Orden de la respuesta "¿dónde está?": {dependencia} y {piso} se expanden;
# lo demás son glosas literales. Ver la advertencia de validación arriba.
PLANTILLA_UBICACION = ["{dependencia}", GLOSA_PISO, "{piso}"]


@dataclass
class Interpretacion:
    disponible: bool
    texto: str
    senas: list = field(default_factory=list)  # list[models.SenaLSP], en orden
    faltantes: list = field(default_factory=list)  # palabras sin seña, sin repetir

    @property
    def demostracion(self) -> bool:
        return any(s.es_demostracion for s in self.senas)


def _tokens(texto: str) -> list[str]:
    salida = []
    for tok in normalizar(texto).split():
        m = _ORDINAL.match(tok)
        salida.append(m.group(1) if m else tok)
    return salida


def frases_de(sena: models.SenaLSP) -> list[tuple[str, ...]]:
    """La glosa misma ("MESA-DE-PARTES" -> "mesa de partes") más cada frase
    de palabras_clave, ya normalizadas como tuplas de tokens."""
    candidatas = [sena.glosa.replace("-", " ")]
    candidatas += [p for p in (sena.palabras_clave or "").split(",")]
    frases = []
    for c in candidatas:
        toks = tuple(_tokens(c))
        if toks and toks not in frases:
            frases.append(toks)
    return frases


class Vocabulario:
    """Índice frase -> seña, construido una vez por petición."""

    def __init__(self, senas: list[models.SenaLSP]):
        self.por_glosa: dict[str, models.SenaLSP] = {}
        self.por_frase: dict[tuple[str, ...], models.SenaLSP] = {}
        # Las señas reales se registran después de las de demostración, así
        # que ante la misma frase gana siempre la grabada de verdad.
        for s in sorted(senas, key=lambda s: not s.es_demostracion):
            self.por_glosa[s.glosa] = s
            for frase in frases_de(s):
                self.por_frase[frase] = s
        self.largo_maximo = max((len(f) for f in self.por_frase), default=1)

    def traducir(self, texto: str) -> tuple[list[models.SenaLSP], list[str]]:
        """Recorre el texto de izquierda a derecha tomando siempre la frase
        más larga que tenga seña ("mesa de partes" antes que "mesa"). Lo que
        no calza con ninguna seña (y no es palabra vacía) vuelve en faltantes."""
        toks = _tokens(texto)
        senas, faltantes = [], []
        i = 0
        while i < len(toks):
            for largo in range(min(self.largo_maximo, len(toks) - i), 0, -1):
                sena = self.por_frase.get(tuple(toks[i:i + largo]))
                if sena:
                    senas.append(sena)
                    i += largo
                    break
            else:
                if toks[i] not in PALABRAS_VACIAS:
                    faltantes.append(toks[i])
                i += 1
        return senas, faltantes


def senas_utilizables(db: Session, incluir_demo: Optional[bool] = None) -> list[models.SenaLSP]:
    """Señas que el intérprete puede usar: aprobadas (estado activo) y, para
    las reales, con video. Las de demostración solo si el modo demo está
    encendido (por defecto, lo que diga settings.lsp_modo_demo)."""
    if incluir_demo is None:
        incluir_demo = settings.lsp_modo_demo
    q = db.query(models.SenaLSP).filter(models.SenaLSP.estado == "activo")
    if not incluir_demo:
        q = q.filter(models.SenaLSP.es_demostracion.is_(False))
    return [s for s in q.all() if s.es_demostracion or s.tiene_video]


def texto_simple(dep: models.Dependencia, en_otra_sede: bool) -> str:
    """El mismo dato en castellano escrito simple, para mostrar debajo de las
    señas: frases cortas y en orden, sin abreviaturas -- para muchas personas
    sordas el castellano escrito es una segunda lengua."""
    partes = [f"{dep.nombre}."]
    lugar = []
    piso = re.sub(r"(?i)\bpiso\b", "", dep.piso or "").strip(" .:-")
    if piso:
        lugar.append(f"piso {piso}")
    if dep.oficina and dep.oficina != "—":
        lugar.append(f"oficina {dep.oficina}")
    if lugar:
        partes.append(f"Está en el {', '.join(lugar)}.")
    if dep.sede:
        partes.append(f"Sede: {dep.sede.nombre}.")
    if en_otra_sede:
        partes.append("Es otra sede, no la sede donde estás ahora.")
        if dep.sede and dep.sede.direccion:
            partes.append(f"Dirección: {dep.sede.direccion}.")
    if dep.horario:
        partes.append(f"Horario: {dep.horario}.")
    return " ".join(partes)


def interpretar_ubicacion(
    dep: models.Dependencia,
    vocabulario: Vocabulario,
    sede_contexto_id: Optional[int] = None,
) -> Interpretacion:
    en_otra_sede = bool(sede_contexto_id and dep.sede_id != sede_contexto_id)
    texto = texto_simple(dep, en_otra_sede)

    plantilla = list(PLANTILLA_UBICACION)
    if not dep.piso:
        plantilla = [p for p in plantilla if p not in (GLOSA_PISO, "{piso}")]
    if en_otra_sede:
        plantilla.append(GLOSA_OTRA_SEDE)

    senas, faltantes = [], []
    for paso in plantilla:
        if paso == "{dependencia}":
            s, f = vocabulario.traducir(dep.nombre)
        elif paso == "{piso}":
            # "Piso 5" / "5to piso" ya llevan la palabra: la seña PISO la pone
            # la plantilla, aquí solo va el número o nombre del piso.
            piso = " ".join(t for t in _tokens(dep.piso) if t != "piso")
            s, f = vocabulario.traducir(piso)
        else:
            sena = vocabulario.por_glosa.get(paso)
            s, f = ([sena], []) if sena else ([], [paso.lower()])
        senas += s
        faltantes += f

    # Sin repetir, en el orden en que aparecieron.
    faltantes = list(dict.fromkeys(faltantes))
    disponible = not faltantes and bool(senas)
    return Interpretacion(disponible=disponible, texto=texto, senas=senas if disponible else [], faltantes=faltantes)


def cobertura(db: Session, limite_faltantes: int = 30) -> dict:
    """Para el panel: cuántas dependencias publicadas ya tienen su respuesta
    completa en señas (solo con señas reales, nunca las de demostración) y
    qué palabras faltan más seguido -- es la lista de qué grabar primero."""
    vocabulario = Vocabulario(senas_utilizables(db, incluir_demo=False))
    deps = db.query(models.Dependencia).filter(models.Dependencia.estado == "activo").all()
    contador: Counter = Counter()
    completas = 0
    for dep in deps:
        r = interpretar_ubicacion(dep, vocabulario)
        if r.disponible:
            completas += 1
        contador.update(r.faltantes)
    total = len(deps)
    return {
        "dependencias_activas": total,
        "con_interpretacion": completas,
        "porcentaje": round(100 * completas / total, 1) if total else None,
        "faltantes_top": [{"palabra": p, "dependencias": n} for p, n in contador.most_common(limite_faltantes)],
    }
