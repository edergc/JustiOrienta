# -*- coding: utf-8 -*-
"""Crea señas de DEMOSTRACIÓN (sin video) para todo el vocabulario que hoy
necesita el catálogo publicado, y así ver el intérprete virtual funcionando
de punta a punta antes de grabar nada.

Para qué sirve, además de la demo: deja armada en el panel (pestaña "Lengua
de señas") la lista exacta de señas que falta grabar. Grabar una seña es
abrir su fila, subir el video, desmarcar "demostración" y aprobarla.

Las señas de demostración nunca llegan al público salvo con
LSP_MODO_DEMO=true en el .env (ver app/config.py). En el sitio se muestran
como una tarjeta con el nombre de la seña y el aviso "demostración", nunca
como si fueran señas reales.

Uso:
    python -m app.cargar_lsp_demo            # crea las que falten (idempotente)
    python -m app.cargar_lsp_demo --borrar   # quita las de demostración que siguen sin video
"""
import sys

from app import crud, lsp, models
from app.database import SessionLocal

FUENTE_DEMO = "Demostración: sin intérprete real. Reemplazar por una grabación de LSP validada."

# Frases de varias palabras que en LSP suelen tener una sola seña: se crean
# antes que las palabras sueltas para que "mesa de partes" no termine como
# MESA + PARTES. Lista corta a propósito -- el intérprete puede unir o
# separar señas después, desde el panel.
FRASES_COMUNES = [
    "mesa de partes",
    "modulo de atencion al usuario",
    "recursos humanos",
    "corte superior",
    "juzgado de paz letrado",
    "centro de distribucion",
    "archivo central",
]

# Glosas que la plantilla usa siempre (ver app/lsp.py).
GLOSAS_PLANTILLA = {lsp.GLOSA_PISO: "piso", lsp.GLOSA_OTRA_SEDE: "otra sede"}


def _crear(db, glosa: str, significado: str, palabras: str) -> bool:
    if db.query(models.SenaLSP).filter(models.SenaLSP.glosa == glosa).first():
        return False
    db.add(models.SenaLSP(
        glosa=glosa,
        significado=significado,
        palabras_clave=palabras,
        es_demostracion=True,
        fuente=FUENTE_DEMO,
        estado="activo",
        validado_por="Demostración automática",
    ))
    return True


def cargar(db) -> int:
    creadas = 0
    for glosa, significado in GLOSAS_PLANTILLA.items():
        creadas += _crear(db, glosa, significado, significado)
    for frase in FRASES_COMUNES:
        creadas += _crear(db, "-".join(frase.upper().split()), frase, frase)
    db.commit()

    # Lo que todavía falte para el catálogo publicado, palabra por palabra.
    vocabulario = lsp.Vocabulario(lsp.senas_utilizables(db, incluir_demo=True))
    faltantes = []
    for dep in db.query(models.Dependencia).filter(models.Dependencia.estado == "activo").all():
        faltantes += lsp.interpretar_ubicacion(dep, vocabulario).faltantes
    for palabra in dict.fromkeys(faltantes):
        creadas += _crear(db, palabra.upper(), palabra, palabra)
    db.commit()
    if creadas:
        crud.auditoria.registrar(
            db, "sistema", "sena_lsp", None, "CREATE", f"Cargó {creadas} señas de demostración (cargar_lsp_demo)"
        )
    return creadas


def borrar(db) -> int:
    q = db.query(models.SenaLSP).filter(
        models.SenaLSP.es_demostracion.is_(True), models.SenaLSP.video_tamano.is_(None)
    )
    n = q.count()
    q.delete(synchronize_session=False)
    db.commit()
    if n:
        crud.auditoria.registrar(
            db, "sistema", "sena_lsp", None, "DELETE", f"Borró {n} señas de demostración sin video (cargar_lsp_demo)"
        )
    return n


if __name__ == "__main__":
    sesion = SessionLocal()
    try:
        if "--borrar" in sys.argv:
            print(f"Señas de demostración borradas: {borrar(sesion)}")
        else:
            print(f"Señas de demostración creadas: {cargar(sesion)}")
            print("Para verlas en el sitio público: LSP_MODO_DEMO=true en el .env y reiniciar el servidor.")
    finally:
        sesion.close()
