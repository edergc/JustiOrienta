"""Gestión del vocabulario de señas (LSP) desde el panel. Solo admin: el
vocabulario es transversal a todas las áreas (una misma seña "JUZGADO" sirve
a cientos de dependencias), así que no encaja en el permiso por área de
gestor/validador."""
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session, undefer

from app import crud, lsp, models, schemas, security
from app.database import get_db
from app.routers.lsp_video import respuesta_video

router = APIRouter()

TIPOS_VIDEO = {"video/mp4", "video/webm"}
# Una seña dura 1 a 3 segundos: 5 MB alcanza de sobra incluso grabada con
# celular, y evita que un archivo equivocado (una grabación entera) infle
# la base de datos.
TAMANO_MAXIMO = 5 * 1024 * 1024


def _obtener(db: Session, sena_id: int) -> models.SenaLSP:
    sena = db.query(models.SenaLSP).filter(models.SenaLSP.id == sena_id).first()
    if not sena:
        raise HTTPException(404, "Seña no encontrada")
    return sena


def _glosa_libre(db: Session, glosa: str, excepto_id: Optional[int] = None) -> None:
    q = db.query(models.SenaLSP).filter(models.SenaLSP.glosa == glosa)
    if excepto_id:
        q = q.filter(models.SenaLSP.id != excepto_id)
    if q.first():
        raise HTTPException(409, f"Ya existe una seña con la glosa {glosa}")


@router.get("/senas", response_model=list[schemas.SenaLSPOut])
def listar_senas(db: Session = Depends(get_db), usuario=Depends(security.requiere_admin)):
    return db.query(models.SenaLSP).order_by(models.SenaLSP.glosa).all()


@router.post("/senas", response_model=schemas.SenaLSPOut)
def crear_sena(
    payload: schemas.SenaLSPCreate,
    request: Request,
    db: Session = Depends(get_db),
    usuario=Depends(security.requiere_admin),
):
    _glosa_libre(db, payload.glosa)
    sena = models.SenaLSP(**payload.model_dump(), estado="revision")
    db.add(sena)
    db.commit()
    db.refresh(sena)
    crud.auditoria.registrar(
        db, usuario.dni, "sena_lsp", sena.id, "CREATE", f"Creó la seña {sena.glosa}", ip_origen=_ip(request)
    )
    return sena


@router.put("/senas/{sena_id}", response_model=schemas.SenaLSPOut)
def actualizar_sena(
    sena_id: int,
    payload: schemas.SenaLSPUpdate,
    request: Request,
    db: Session = Depends(get_db),
    usuario=Depends(security.requiere_admin),
):
    sena = _obtener(db, sena_id)
    _glosa_libre(db, payload.glosa, excepto_id=sena.id)
    for campo, valor in payload.model_dump().items():
        setattr(sena, campo, valor)
    db.commit()
    db.refresh(sena)
    crud.auditoria.registrar(
        db, usuario.dni, "sena_lsp", sena.id, "UPDATE", f"Actualizó la seña {sena.glosa}", ip_origen=_ip(request)
    )
    return sena


@router.put("/senas/{sena_id}/video", response_model=schemas.SenaLSPOut)
async def subir_video(
    sena_id: int,
    request: Request,
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario=Depends(security.requiere_admin),
):
    """Sube o reemplaza el clip. Un video nuevo siempre vuelve la seña a
    "revision": nadie publica un clip que no se vio antes de aprobar."""
    sena = _obtener(db, sena_id)
    tipo = (archivo.content_type or "").split(";")[0].strip().lower()
    if tipo not in TIPOS_VIDEO:
        raise HTTPException(415, "El video debe ser MP4 o WebM")
    datos = await archivo.read(TAMANO_MAXIMO + 1)
    if len(datos) > TAMANO_MAXIMO:
        raise HTTPException(413, "El video supera los 5 MB. Una seña dura pocos segundos: recórtalo o bájale la calidad.")
    if not datos:
        raise HTTPException(422, "El archivo está vacío")
    sena.video = datos
    sena.video_tipo = tipo
    sena.video_tamano = len(datos)
    sena.estado = "revision"
    sena.validado_por = None
    db.commit()
    db.refresh(sena)
    crud.auditoria.registrar(
        db, usuario.dni, "sena_lsp", sena.id, "UPDATE",
        f"Subió video para la seña {sena.glosa} ({len(datos) // 1024} KB)", ip_origen=_ip(request),
    )
    return sena


@router.get("/senas/{sena_id}/video", include_in_schema=False)
def ver_video(
    sena_id: int,
    request: Request,
    db: Session = Depends(get_db),
    usuario=Depends(security.requiere_admin),
):
    """Vista previa en el panel, en cualquier estado (para poder revisar un
    clip antes de aprobarlo)."""
    sena = (
        db.query(models.SenaLSP)
        .options(undefer(models.SenaLSP.video))
        .filter(models.SenaLSP.id == sena_id)
        .first()
    )
    if not sena or not sena.video:
        raise HTTPException(404, "Esta seña todavía no tiene video")
    return respuesta_video(sena.video, sena.video_tipo or "video/mp4", request, "no-store")


@router.post("/senas/{sena_id}/aprobar", response_model=schemas.SenaLSPOut)
def aprobar_sena(
    sena_id: int,
    request: Request,
    db: Session = Depends(get_db),
    usuario=Depends(security.requiere_admin),
):
    sena = _obtener(db, sena_id)
    if not sena.tiene_video and not sena.es_demostracion:
        raise HTTPException(422, "No se puede aprobar una seña sin video")
    sena.estado = "activo"
    sena.validado_por = usuario.nombre
    db.commit()
    db.refresh(sena)
    crud.auditoria.registrar(
        db, usuario.dni, "sena_lsp", sena.id, "APROBAR", f"Aprobó la seña {sena.glosa}", ip_origen=_ip(request)
    )
    return sena


@router.post("/senas/{sena_id}/desactivar", response_model=schemas.SenaLSPOut)
def desactivar_sena(
    sena_id: int,
    request: Request,
    db: Session = Depends(get_db),
    usuario=Depends(security.requiere_admin),
):
    sena = _obtener(db, sena_id)
    sena.estado = "inactivo"
    db.commit()
    db.refresh(sena)
    crud.auditoria.registrar(
        db, usuario.dni, "sena_lsp", sena.id, "DELETE", f"Desactivó la seña {sena.glosa}", ip_origen=_ip(request)
    )
    return sena


@router.get("/cobertura", response_model=schemas.CoberturaLSPOut)
def cobertura(db: Session = Depends(get_db), usuario=Depends(security.requiere_admin)):
    """Cuántas dependencias publicadas ya se pueden responder en señas (solo
    con señas reales) y qué palabras faltan más -- la lista de qué grabar."""
    return lsp.cobertura(db)


def _ip(request: Request) -> Optional[str]:
    return request.client.host if request.client else None
