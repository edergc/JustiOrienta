"""CRUD de dependencias + flujo de publicación (revisión -> aprobación) +
servicios anidados. Mount point: /api/v1/admin (ver app/main.py)."""
import io
import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font
from sqlalchemy.orm import Session

from app import correo, crud, schemas, security
from app.cargar_titulares import aplicar as aplicar_titulares
from app.cargar_titulares import extraer_organos
from app.database import get_db
from app.deteccion_duplicados import detectar_duplicados
from app.excel_utils import autoajustar_columnas, fila_segura
from app.models import Rol
from app.models.base import ahora_lima

router = APIRouter()
logger = logging.getLogger("justicia_orienta")


def _notificar_validadores_pendiente(db: Session, dep) -> None:
    """Avisa por correo a quien puede aprobar el área de esta dependencia que
    hay contenido esperando revisión (Fase 4 §3.2, paso 3 del flujo de
    validación: hoy el/la validador(a) solo se entera si entra al panel por
    su cuenta). Nunca bloquea el guardado -- un problema de SMTP no debería
    impedir que el/la gestor(a) guarde su cambio, así que cualquier falla
    solo queda registrada en el log."""
    if not dep.area:
        return
    for validador in crud.usuarios.listar_validadores_de_area(db, dep.area):
        if not validador.email:
            continue
        try:
            correo.enviar_correo_pendiente_aprobacion(validador.email, validador.nombre, dep.nombre, dep.area)
        except Exception:
            logger.warning(
                "No se pudo notificar a %s (%s) sobre '%s' pendiente de aprobar",
                validador.email, validador.dni, dep.nombre, exc_info=True,
            )


def _validar_referencias(db: Session, sede_id: int, edificio_id: Optional[int]) -> None:
    """SQLite no aplica las llaves foráneas de este proyecto (ver migraciones) --
    sin este chequeo, un sede_id/edificio_id inválido o de otra sede crea
    silenciosamente una dependencia huérfana que en el sitio público se ve
    como 'Sede no registrada', sin ningún error que apunte a la causa."""
    sede = crud.sedes.obtener(db, sede_id)
    if not sede:
        raise HTTPException(404, "La sede indicada no existe")
    if edificio_id is not None:
        edificio = crud.edificios.obtener(db, edificio_id)
        if not edificio:
            raise HTTPException(404, "El edificio indicado no existe")
        if edificio.sede_id != sede_id:
            raise HTTPException(400, "El edificio indicado no pertenece a la sede seleccionada")


# ── Dependencias ──────────────────────────────────────────────

@router.get("/dependencias", response_model=schemas.DependenciaListaOut)
def listar_dependencias(
    estado: Optional[str] = None,
    q: Optional[str] = None,
    skip: int = 0,
    limite: int = 20,
    db: Session = Depends(get_db),
    usuario=Depends(security.get_usuario_actual),
):
    if usuario.rol == Rol.consulta:
        # El rol "consulta" es de indicadores/reportes, no de gestión del
        # catálogo -- sin este chequeo, cualquiera con esa cuenta podía pedir
        # este endpoint directo y ver el catálogo completo de todas las áreas,
        # incluido contenido "en revisión" todavía no publicado, aunque la
        # pestaña correspondiente esté oculta en el panel.
        raise HTTPException(403, "El rol de consulta no tiene acceso a la gestión del catálogo")
    area = None if usuario.rol == Rol.admin else usuario.area
    limite = min(limite, 100)
    deps = crud.dependencias.listar(db, area=area, estado=estado, q_nombre=q, skip=skip, limite=limite)
    total = crud.dependencias.contar(db, area=area, estado=estado, q_nombre=q)
    return schemas.DependenciaListaOut(
        items=[schemas.DependenciaOut.model_validate(d) for d in deps],
        total=total, skip=skip, limite=limite,
    )


@router.get("/dependencias/{dep_id}/historial", response_model=schemas.HistorialDependenciaOut)
def historial_dependencia(
    dep_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(security.requiere_lectura_auditoria),
):
    """Trazabilidad de la orientacion en una sola vista (Fase 4): ante
    cualquier auditoria, responde "por que el sistema mostro esto" -- quien
    publico el dato vigente y cuando (auditoria), y cuanto se uso como
    respuesta a un ciudadano (consultas) -- sin tener que cruzar dos tablas
    a mano."""
    dep = crud.dependencias.obtener(db, dep_id)
    if not dep:
        raise HTTPException(404, "Dependencia no encontrada")
    cambios = crud.auditoria.listar_por_entidad(db, "dependencia", dep_id)
    veces, ultima = crud.busqueda.uso_como_resultado(db, dep_id)
    return schemas.HistorialDependenciaOut(
        dependencia_id=dep.id,
        nombre=dep.nombre,
        estado=dep.estado,
        actualizado_en=dep.actualizado_en,
        cambios=[schemas.AuditoriaOut.model_validate(c) for c in cambios],
        veces_mostrada_como_respuesta=veces,
        ultima_vez_mostrada=ultima,
    )


@router.get("/dependencias/duplicados")
def duplicados_del_catalogo(
    db: Session = Depends(get_db),
    usuario=Depends(security.requiere_lectura_auditoria),
):
    """Posibles duplicados: mismo nombre (normalizado) repetido dentro de la
    misma sede, sin importar el área -- justo el patrón que ya se documentó
    y corrigió a mano una vez en 'De dónde salen los datos reales' del
    README. Es una herramienta de auditoría/supervisión de calidad de datos,
    no de gestión del catálogo: mismo alcance que /admin/auditoria
    (admin/auditor/consulta), no el de gestor/validador -- el objetivo es ver
    duplicados ENTRE áreas, algo que la vista por área nunca mostraría."""
    return detectar_duplicados(db)


_ENCABEZADOS_EXPORTACION = [
    "ID interno", "Tipo", "Categoría", "Nombre oficial", "Alias",
    "Sede", "Edificio", "Piso", "Oficina", "Horario",
    "Servicios", "Requisitos", "Teléfono", "Correo",
    "Rampa", "Ascensor", "Baño accesible", "Ruta accesible",
    "Estado", "Responsable de validar", "Titular / responsable a cargo",
    "Cómo llegar dentro del edificio", "Área",
]


def _si_no(v: Optional[bool]) -> str:
    # v puede ser None: el cargador del directorio oficial (cargar_directorio_pj.py)
    # deja la accesibilidad en blanco a propósito para más de 500 dependencias
    # ("no algo que un script deba adivinar" -- ver README). "No" ahí sería
    # afirmar que se confirmó la falta de accesibilidad, cuando en realidad
    # nadie la revisó todavía -- la misma distinción que ya hace el PDF
    # público (app/reportes_pdf.py) para el mismo dato.
    if v is None:
        return "Sin confirmar"
    return "Sí" if v else "No"


@router.get("/dependencias/exportar.xlsx")
def exportar_catalogo(
    request: Request,
    db: Session = Depends(get_db),
    usuario=Depends(security.get_usuario_actual),
):
    """Todo lo cargado (no solo lo publicado), para respaldo, edición offline,
    o portarlo a otra instalación -- el complemento natural de
    `python -m app.import_excel`, que ya sabe leer estas mismas 21 primeras
    columnas en este mismo orden posicional (las columnas de más, como "Área"
    e "Instrucciones internas", las ignora sin problema al reimportar).
    Mismo alcance por área que la gestión del catálogo: nadie exporta
    contenido de un área que no podría ver en /admin/dependencias."""
    if usuario.rol == Rol.consulta:
        raise HTTPException(403, "El rol de consulta no tiene acceso a la gestión del catálogo")
    area = None if usuario.rol == Rol.admin else usuario.area
    deps = crud.dependencias.listar(db, area=area, limite=1_000_000)

    wb = Workbook()
    ws = wb.active
    ws.title = "Catálogo"
    ws.append(_ENCABEZADOS_EXPORTACION)
    for celda in ws[1]:
        celda.font = Font(bold=True)
    for dep in deps:
        ws.append(fila_segura([
            dep.id, dep.tipo, dep.categoria or "", dep.nombre, ", ".join(a.alias for a in dep.alias),
            dep.sede.nombre if dep.sede else "", dep.edificio.nombre if dep.edificio else "",
            dep.piso or "", dep.oficina or "", dep.horario or "",
            dep.servicios or "", dep.requisitos or "", dep.telefono or "", dep.correo or "",
            _si_no(dep.rampa), _si_no(dep.ascensor), _si_no(dep.banio_accesible), _si_no(dep.ruta_accesible),
            dep.estado, dep.responsable_validar or "", dep.titular or "",
            dep.instrucciones_internas or "", dep.area or "",
        ]))
    autoajustar_columnas(ws)

    ip = request.client.host if request.client else "sin-ip"
    crud.auditoria.registrar(
        db, usuario.dni, "catalogo", None, "EXPORTAR",
        f"Exportó el catálogo completo a Excel ({len(deps)} dependencias, área={area or 'todas'})", ip,
    )

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    nombre_archivo = f"catalogo_justicia_orienta_{ahora_lima().strftime('%Y%m%d')}.xlsx"
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nombre_archivo}"'},
    )


@router.post("/dependencias/importar-titulares")
async def importar_titulares(
    archivo: UploadFile = File(...),
    sede: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    usuario=Depends(security.requiere_admin),
):
    """Sube el reporte oficial de "Conformación" (jueces/vocales/jefaturas
    reales -- ver app/cargar_titulares.py) y llena Dependencia.titular para
    lo que ya existe en el catálogo. Nunca crea dependencias nuevas ni
    sobrescribe un titular ya cargado -- solo admin, porque toca registros
    de cualquier área, no solo la propia."""
    contenido = await archivo.read()
    try:
        organos = extraer_organos(io.BytesIO(contenido))
    except Exception:
        raise HTTPException(400, "No se pudo leer el archivo. ¿Es un Excel válido con el formato de Conformación?")

    resumen = aplicar_titulares(db, organos, sede or None)
    crud.auditoria.registrar(
        db, usuario.dni, "dependencia", None, "IMPORTAR_TITULARES",
        f"Subió {archivo.filename} desde el panel: {resumen['actualizadas']} actualizadas, "
        f"{resumen['ya_tenian']} ya tenían titular, {len(resumen['sin_emparejar'])} sin emparejar"
        + (f" (sede: {sede})" if sede else " (todas las sedes)") + ".",
    )
    return resumen


@router.post("/dependencias", response_model=schemas.DependenciaOut)
def crear_dependencia(
    payload: schemas.DependenciaCreate,
    db: Session = Depends(get_db),
    usuario=Depends(security.get_usuario_actual),
):
    if not security.puede_editar_area(usuario, payload.area):
        raise HTTPException(403, "Solo puedes crear dependencias dentro de tu propia área")
    _validar_referencias(db, payload.sede_id, payload.edificio_id)

    data = payload.model_dump(exclude={"alias"})
    if usuario.rol != Rol.admin:
        # Nadie que no sea admin publica directamente: toda creación entra a revisión.
        data["estado"] = "revision"

    dep = crud.dependencias.crear(db, data, payload.alias)
    crud.auditoria.registrar(db, usuario.dni, "dependencia", dep.id, "CREATE", f"Creó '{dep.nombre}'")
    if data.get("estado") == "revision":
        _notificar_validadores_pendiente(db, dep)
    return schemas.DependenciaOut.model_validate(dep)


@router.put("/dependencias/{dep_id}", response_model=schemas.DependenciaOut)
def actualizar_dependencia(
    dep_id: int,
    payload: schemas.DependenciaUpdate,
    db: Session = Depends(get_db),
    usuario=Depends(security.get_usuario_actual),
):
    dep = crud.dependencias.obtener(db, dep_id)
    if not dep:
        raise HTTPException(404, "Dependencia no encontrada")
    if not security.puede_editar_area(usuario, dep.area):
        raise HTTPException(403, "No tienes permiso para editar esta dependencia")
    if payload.area != dep.area and not security.puede_reasignar_area(usuario):
        # puede_editar_area() solo valida el área ACTUAL de la dependencia --
        # sin este chequeo, un(a) gestor(a) o validador(a) podía reescribir el
        # campo "area" del payload hacia un área ajena y así "transferir" una
        # dependencia fuera de su propia área sin autorización de nadie del
        # área destino, rompiendo "cada área es dueña de su información".
        # Reasignar de área es una decisión editorial que solo admin toma.
        raise HTTPException(403, "Solo un(a) administrador(a) puede cambiar el área de una dependencia")
    _validar_referencias(db, payload.sede_id, payload.edificio_id)

    data = payload.model_dump(exclude={"alias"})
    if data.get("estado") == "activo" and not security.puede_aprobar(usuario, dep.area):
        # No se rechaza el guardado por esto: un(a) gestor(a) corrigiendo un
        # dato de algo ya publicado no debería toparse con un 403 solo porque
        # el formulario reenvía el estado actual. En cambio, cualquier edición
        # de gestor(a) vuelve a pasar por revisión -- así ningún cambio de
        # contenido llega al público sin que alguien con permiso lo revise.
        data["estado"] = "revision"

    cambios = []
    for k, v in data.items():
        if getattr(dep, k) != v:
            cambios.append(f"{k}: '{getattr(dep, k)}' -> '{v}'")

    # Se guarda antes de que actualizar() sobrescriba dep.estado en memoria --
    # sin esto no habría forma de distinguir "recién entró a revisión" (avisar)
    # de "un(a) gestor(a) volvió a guardar algo que ya estaba en revisión"
    # (no reenviar el mismo correo en cada edición).
    estado_anterior = dep.estado

    dep = crud.dependencias.actualizar(db, dep, data, payload.alias)
    crud.auditoria.registrar(
        db, usuario.dni, "dependencia", dep.id, "UPDATE", "; ".join(cambios) or "Sin cambios detectados"
    )
    if data.get("estado") == "revision" and estado_anterior != "revision":
        _notificar_validadores_pendiente(db, dep)
    return schemas.DependenciaOut.model_validate(dep)


@router.post("/dependencias/{dep_id}/aprobar", response_model=schemas.DependenciaOut)
def aprobar_dependencia(
    dep_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(security.get_usuario_actual),
):
    dep = crud.dependencias.obtener(db, dep_id)
    if not dep:
        raise HTTPException(404, "Dependencia no encontrada")
    if not security.puede_aprobar(usuario, dep.area):
        raise HTTPException(403, "Solo un(a) validador(a) de esta área o un(a) administrador(a) puede aprobar")
    if dep.estado != "revision":
        raise HTTPException(400, f"Solo se puede aprobar contenido en revisión (estado actual: {dep.estado})")

    dep = crud.dependencias.aprobar(db, dep)
    crud.auditoria.registrar(db, usuario.dni, "dependencia", dep.id, "APROBAR", f"Publicó '{dep.nombre}'")
    return schemas.DependenciaOut.model_validate(dep)


@router.post("/dependencias/{dep_id}/rechazar", response_model=schemas.DependenciaOut)
def rechazar_dependencia(
    dep_id: int,
    comentario: str = "",
    db: Session = Depends(get_db),
    usuario=Depends(security.get_usuario_actual),
):
    dep = crud.dependencias.obtener(db, dep_id)
    if not dep:
        raise HTTPException(404, "Dependencia no encontrada")
    if not security.puede_aprobar(usuario, dep.area):
        raise HTTPException(403, "Solo un(a) validador(a) de esta área o un(a) administrador(a) puede rechazar")

    dep = crud.dependencias.enviar_a_revision(db, dep)
    detalle = f"Devolvió a revisión '{dep.nombre}'" + (f": {comentario}" if comentario else "")
    crud.auditoria.registrar(db, usuario.dni, "dependencia", dep.id, "RECHAZAR", detalle)
    return schemas.DependenciaOut.model_validate(dep)


@router.delete("/dependencias/{dep_id}")
def desactivar_dependencia(
    dep_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(security.get_usuario_actual),
):
    dep = crud.dependencias.obtener(db, dep_id)
    if not dep:
        raise HTTPException(404, "Dependencia no encontrada")
    if not security.puede_editar_area(usuario, dep.area):
        raise HTTPException(403, "No tienes permiso para modificar esta dependencia")

    crud.dependencias.desactivar(db, dep)
    crud.auditoria.registrar(db, usuario.dni, "dependencia", dep.id, "DELETE", f"Desactivó '{dep.nombre}'")
    return {"ok": True}


# ── Servicios anidados ────────────────────────────────────────

@router.get("/dependencias/{dep_id}/servicios", response_model=list[schemas.ServicioOut])
def listar_servicios(
    dep_id: int,
    incluir_inactivos: bool = False,
    db: Session = Depends(get_db),
    usuario=Depends(security.get_usuario_actual),
):
    dep = crud.dependencias.obtener(db, dep_id)
    if not dep:
        raise HTTPException(404, "Dependencia no encontrada")
    return crud.servicios.listar_por_dependencia(db, dep_id, incluir_inactivos=incluir_inactivos)


@router.post("/dependencias/{dep_id}/servicios", response_model=schemas.ServicioOut)
def crear_servicio(
    dep_id: int,
    payload: schemas.ServicioCreate,
    db: Session = Depends(get_db),
    usuario=Depends(security.get_usuario_actual),
):
    dep = crud.dependencias.obtener(db, dep_id)
    if not dep:
        raise HTTPException(404, "Dependencia no encontrada")
    if not security.puede_editar_area(usuario, dep.area):
        raise HTTPException(403, "No tienes permiso para editar los servicios de esta dependencia")

    servicio = crud.servicios.crear(db, dep_id, payload)
    crud.auditoria.registrar(db, usuario.dni, "servicio", servicio.id, "CREATE", f"Creó servicio '{servicio.nombre}' en '{dep.nombre}'")
    return servicio


@router.put("/servicios/{servicio_id}", response_model=schemas.ServicioOut)
def actualizar_servicio(
    servicio_id: int,
    payload: schemas.ServicioUpdate,
    db: Session = Depends(get_db),
    usuario=Depends(security.get_usuario_actual),
):
    servicio = crud.servicios.obtener(db, servicio_id)
    if not servicio:
        raise HTTPException(404, "Servicio no encontrado")
    dep = crud.dependencias.obtener(db, servicio.dependencia_id)
    if not security.puede_editar_area(usuario, dep.area):
        raise HTTPException(403, "No tienes permiso para editar este servicio")

    servicio = crud.servicios.actualizar(db, servicio, payload)
    crud.auditoria.registrar(db, usuario.dni, "servicio", servicio.id, "UPDATE", f"Actualizó servicio '{servicio.nombre}'")
    return servicio


@router.delete("/servicios/{servicio_id}")
def desactivar_servicio(
    servicio_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(security.get_usuario_actual),
):
    servicio = crud.servicios.obtener(db, servicio_id)
    if not servicio:
        raise HTTPException(404, "Servicio no encontrado")
    dep = crud.dependencias.obtener(db, servicio.dependencia_id)
    if not security.puede_editar_area(usuario, dep.area):
        raise HTTPException(403, "No tienes permiso para editar este servicio")

    crud.servicios.desactivar(db, servicio)
    crud.auditoria.registrar(db, usuario.dni, "servicio", servicio.id, "DELETE", f"Desactivó servicio '{servicio.nombre}'")
    return {"ok": True}


@router.post("/servicios/{servicio_id}/reactivar", response_model=schemas.ServicioOut)
def reactivar_servicio(
    servicio_id: int,
    db: Session = Depends(get_db),
    usuario=Depends(security.get_usuario_actual),
):
    servicio = crud.servicios.obtener(db, servicio_id)
    if not servicio:
        raise HTTPException(404, "Servicio no encontrado")
    dep = crud.dependencias.obtener(db, servicio.dependencia_id)
    if not security.puede_editar_area(usuario, dep.area):
        raise HTTPException(403, "No tienes permiso para editar este servicio")

    servicio = crud.servicios.reactivar(db, servicio)
    crud.auditoria.registrar(db, usuario.dni, "servicio", servicio.id, "REACTIVAR", f"Reactivó servicio '{servicio.nombre}'")
    return servicio
