from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session, undefer

from app import crud, lsp, models, schemas
from app.config import settings
from app.database import get_db
from app.routers.lsp_video import respuesta_video

router = APIRouter()


def _sena_publica(sena: models.SenaLSP) -> schemas.SenaPublicaOut:
    return schemas.SenaPublicaOut(
        id=sena.id,
        glosa=sena.glosa,
        significado=sena.significado,
        es_demostracion=sena.es_demostracion,
        # ?v= cambia cada vez que se toca la seña: un video reemplazado nunca
        # se confunde con la copia vieja que el navegador tenga en caché.
        video_url=(
            f"/api/v1/lsp/senas/{sena.id}/video?v={int(sena.actualizado_en.timestamp()) if sena.actualizado_en else 0}"
            if sena.tiene_video
            else None
        ),
    )


@router.get("/dependencias/{dep_id}", response_model=schemas.InterpretacionLSPOut)
def interpretar_dependencia(
    dep_id: int,
    sede_contexto: Optional[int] = Query(None, description="Sede donde está el ciudadano (?sede= del QR)"),
    db: Session = Depends(get_db),
):
    """"¿Dónde está?" en lengua de señas, para un resultado de búsqueda. Si
    falta alguna seña, disponible=False y senas=[] -- nunca una respuesta a
    medias (ver app/lsp.py). El texto simple se devuelve siempre."""
    dep = crud.dependencias.obtener_activa(db, dep_id)
    if not dep:
        raise HTTPException(404, "Dependencia no encontrada o no publicada")
    vocabulario = lsp.Vocabulario(lsp.senas_utilizables(db))
    r = lsp.interpretar_ubicacion(dep, vocabulario, sede_contexto_id=sede_contexto)
    return schemas.InterpretacionLSPOut(
        disponible=r.disponible,
        demostracion=r.demostracion,
        texto=r.texto,
        senas=[_sena_publica(s) for s in r.senas],
    )


@router.get("/senas/{sena_id}/video", include_in_schema=False)
def video_publico(sena_id: int, request: Request, db: Session = Depends(get_db)):
    sena = (
        db.query(models.SenaLSP)
        .options(undefer(models.SenaLSP.video))
        .filter(models.SenaLSP.id == sena_id, models.SenaLSP.estado == "activo")
        .first()
    )
    if not sena or not sena.video or (sena.es_demostracion and not settings.lsp_modo_demo):
        raise HTTPException(404, "Seña no disponible")
    # La URL lleva ?v= (ver _sena_publica), así que el clip se puede cachear
    # un día sin riesgo de mostrar una versión reemplazada.
    return respuesta_video(sena.video, sena.video_tipo or "video/mp4", request, "public, max-age=86400")
