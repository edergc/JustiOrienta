"""Intérprete virtual de lengua de señas (app/lsp.py, routers lsp_publico y
admin_lsp)."""
from fastapi.testclient import TestClient

from app import cargar_lsp_demo, lsp, models, security
from app.config import settings
from app.main import app

client = TestClient(app)
VIDEO = b"\x00\x00\x00\x18ftypmp42" + b"x" * 2000  # basta con bytes; no se decodifica


def _auth(usuario):
    return {"Authorization": f"Bearer {security.crear_token(usuario.dni)}"}


def _sena(db, glosa, palabras=None, video=True, estado="activo", demo=False):
    s = models.SenaLSP(
        glosa=glosa,
        significado=glosa.lower(),
        palabras_clave=palabras,
        video=VIDEO if video else None,
        video_tipo="video/mp4" if video else None,
        video_tamano=len(VIDEO) if video else None,
        estado=estado,
        es_demostracion=demo,
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


def _dep(db, sede, nombre, piso="1", estado="activo"):
    d = models.Dependencia(tipo="servicio", nombre=nombre, sede_id=sede.id, piso=piso, estado=estado)
    db.add(d)
    db.commit()
    db.refresh(d)
    return d


def _vocabulario_basico(db):
    _sena(db, "MESA-DE-PARTES")
    _sena(db, "PISO")
    _sena(db, "1", "primero, primer")


# ── Motor ──

def test_traduce_tomando_la_frase_mas_larga(db):
    _sena(db, "MESA")
    _sena(db, "MESA-DE-PARTES")
    vocab = lsp.Vocabulario(lsp.senas_utilizables(db))
    senas, faltantes = vocab.traducir("Mesa de Partes")
    assert [s.glosa for s in senas] == ["MESA-DE-PARTES"]
    assert faltantes == []


def test_palabras_vacias_y_ordinales_no_necesitan_sena(db):
    _sena(db, "JUZGADO")
    _sena(db, "CIVIL")
    _sena(db, "11")
    vocab = lsp.Vocabulario(lsp.senas_utilizables(db))
    senas, faltantes = vocab.traducir("11vo Juzgado de lo Civil")
    # "lo" no es palabra vacía: debe quedar como faltante, nunca saltarse en silencio
    assert [s.glosa for s in senas] == ["11", "JUZGADO", "CIVIL"]
    assert faltantes == ["lo"]


def test_respuesta_completa_en_orden_de_plantilla(db, sede):
    _vocabulario_basico(db)
    dep = _dep(db, sede, "Mesa de Partes", piso="Piso 1")
    r = lsp.interpretar_ubicacion(dep, lsp.Vocabulario(lsp.senas_utilizables(db)))
    assert r.disponible
    assert [s.glosa for s in r.senas] == ["MESA-DE-PARTES", "PISO", "1"]
    assert "Está en el piso 1." in r.texto


def test_si_falta_una_sena_no_hay_respuesta_a_medias(db, sede):
    _sena(db, "PISO")
    _sena(db, "1")
    dep = _dep(db, sede, "Mesa de Partes")
    r = lsp.interpretar_ubicacion(dep, lsp.Vocabulario(lsp.senas_utilizables(db)))
    assert not r.disponible
    assert r.senas == []
    assert r.faltantes == ["mesa", "partes"]
    assert r.texto.startswith("Mesa de Partes.")


def test_otra_sede_agrega_la_sena_y_el_aviso(db, sede):
    _vocabulario_basico(db)
    otra = models.Sede(nombre="Otra Sede", direccion="Av. Abancay 459")
    db.add(otra)
    db.commit()
    dep = _dep(db, sede, "Mesa de Partes")
    vocab = lsp.Vocabulario(lsp.senas_utilizables(db))
    r = lsp.interpretar_ubicacion(dep, vocab, sede_contexto_id=otra.id)
    assert not r.disponible and r.faltantes == ["otra-sede"]
    _sena(db, "OTRA-SEDE")
    r = lsp.interpretar_ubicacion(dep, lsp.Vocabulario(lsp.senas_utilizables(db)), sede_contexto_id=otra.id)
    assert r.disponible and r.senas[-1].glosa == "OTRA-SEDE"
    assert "otra sede" in r.texto.lower()


def test_no_usa_senas_sin_aprobar_sin_video_ni_de_demostracion(db, sede):
    _sena(db, "MESA-DE-PARTES", estado="revision")
    _sena(db, "PISO", video=False)
    _sena(db, "1", demo=True, video=False)
    assert lsp.senas_utilizables(db, incluir_demo=False) == []
    assert [s.glosa for s in lsp.senas_utilizables(db, incluir_demo=True)] == ["1"]


def test_la_sena_real_gana_a_la_de_demostracion(db):
    demo = _sena(db, "MESA-DEMO", "mesa de partes", video=False, demo=True)
    real = _sena(db, "MESA-DE-PARTES")
    vocab = lsp.Vocabulario(lsp.senas_utilizables(db, incluir_demo=True))
    senas, _ = vocab.traducir("mesa de partes")
    assert senas == [real] and demo not in senas


# ── API pública ──

def test_endpoint_publico_devuelve_senas_con_video(db, sede):
    _vocabulario_basico(db)
    dep = _dep(db, sede, "Mesa de Partes")
    r = client.get(f"/api/v1/lsp/dependencias/{dep.id}")
    assert r.status_code == 200
    data = r.json()
    assert data["disponible"] and not data["demostracion"]
    assert [s["glosa"] for s in data["senas"]] == ["MESA-DE-PARTES", "PISO", "1"]
    video = client.get(data["senas"][0]["video_url"])
    assert video.status_code == 200 and video.content == VIDEO


def test_endpoint_publico_no_expone_dependencias_sin_publicar(db, sede):
    dep = _dep(db, sede, "Mesa de Partes", estado="revision")
    assert client.get(f"/api/v1/lsp/dependencias/{dep.id}").status_code == 404


def test_video_soporta_rangos_para_safari(db):
    s = _sena(db, "PISO")
    r = client.get(f"/api/v1/lsp/senas/{s.id}/video", headers={"Range": "bytes=0-9"})
    assert r.status_code == 206
    assert r.content == VIDEO[:10]
    assert r.headers["content-range"] == f"bytes 0-9/{len(VIDEO)}"


def test_video_de_sena_no_aprobada_o_demo_no_se_sirve(db, monkeypatch):
    pendiente = _sena(db, "PISO", estado="revision")
    demo = _sena(db, "1", demo=True)
    monkeypatch.setattr(settings, "lsp_modo_demo", False)
    assert client.get(f"/api/v1/lsp/senas/{pendiente.id}/video").status_code == 404
    assert client.get(f"/api/v1/lsp/senas/{demo.id}/video").status_code == 404
    monkeypatch.setattr(settings, "lsp_modo_demo", True)
    assert client.get(f"/api/v1/lsp/senas/{demo.id}/video").status_code == 200


def test_modo_demo_apagado_no_muestra_demostraciones_al_publico(db, sede, monkeypatch):
    dep = _dep(db, sede, "Mesa de Partes")
    cargar_lsp_demo.cargar(db)
    monkeypatch.setattr(settings, "lsp_modo_demo", False)
    assert client.get(f"/api/v1/lsp/dependencias/{dep.id}").json()["disponible"] is False
    monkeypatch.setattr(settings, "lsp_modo_demo", True)
    data = client.get(f"/api/v1/lsp/dependencias/{dep.id}").json()
    assert data["disponible"] and data["demostracion"]
    assert all(s["video_url"] is None for s in data["senas"])


# ── Panel ──

def test_flujo_admin_crear_subir_video_y_aprobar(db, admin_usuario):
    h = _auth(admin_usuario)
    r = client.post("/api/v1/admin/lsp/senas", json={"glosa": "mesa de partes", "palabras_clave": "mesa de partes"}, headers=h)
    assert r.status_code == 200
    sena = r.json()
    assert sena["glosa"] == "MESA-DE-PARTES" and sena["estado"] == "revision" and not sena["tiene_video"]

    assert client.post(f"/api/v1/admin/lsp/senas/{sena['id']}/aprobar", headers=h).status_code == 422

    r = client.put(
        f"/api/v1/admin/lsp/senas/{sena['id']}/video",
        files={"archivo": ("mesa.mp4", VIDEO, "video/mp4")},
        headers=h,
    )
    assert r.status_code == 200 and r.json()["tiene_video"]

    r = client.post(f"/api/v1/admin/lsp/senas/{sena['id']}/aprobar", headers=h)
    assert r.status_code == 200 and r.json()["estado"] == "activo"
    assert r.json()["validado_por"] == admin_usuario.nombre

    # Reemplazar el video vuelve a revisión
    r = client.put(
        f"/api/v1/admin/lsp/senas/{sena['id']}/video",
        files={"archivo": ("mesa.webm", VIDEO, "video/webm")},
        headers=h,
    )
    assert r.json()["estado"] == "revision" and r.json()["validado_por"] is None

    acciones = [a.accion for a in db.query(models.Auditoria).filter(models.Auditoria.entidad == "sena_lsp")]
    assert acciones.count("UPDATE") == 2 and "APROBAR" in acciones and "CREATE" in acciones


def test_glosa_duplicada_y_video_invalido(db, admin_usuario):
    h = _auth(admin_usuario)
    _sena(db, "PISO")
    assert client.post("/api/v1/admin/lsp/senas", json={"glosa": "piso"}, headers=h).status_code == 409
    s = _sena(db, "1")
    r = client.put(f"/api/v1/admin/lsp/senas/{s.id}/video", files={"archivo": ("x.gif", b"GIF89a", "image/gif")}, headers=h)
    assert r.status_code == 415
    grande = b"x" * (5 * 1024 * 1024 + 1)
    r = client.put(f"/api/v1/admin/lsp/senas/{s.id}/video", files={"archivo": ("x.mp4", grande, "video/mp4")}, headers=h)
    assert r.status_code == 413


def test_solo_admin_gestiona_senas(db, validador_usuario, gestor_usuario):
    for u in (validador_usuario, gestor_usuario):
        assert client.get("/api/v1/admin/lsp/senas", headers=_auth(u)).status_code == 403
        assert client.post("/api/v1/admin/lsp/senas", json={"glosa": "X"}, headers=_auth(u)).status_code == 403


def test_cobertura_cuenta_solo_senas_reales_y_lista_faltantes(db, sede, admin_usuario):
    _vocabulario_basico(db)
    _dep(db, sede, "Mesa de Partes")
    _dep(db, sede, "Juzgado de Familia")
    _dep(db, sede, "Juzgado Civil")
    cargar_lsp_demo.cargar(db)  # las demo no deben contar como cobertura real
    data = client.get("/api/v1/admin/lsp/cobertura", headers=_auth(admin_usuario)).json()
    assert data["dependencias_activas"] == 3
    assert data["con_interpretacion"] == 1
    faltantes = {f["palabra"]: f["dependencias"] for f in data["faltantes_top"]}
    assert faltantes["juzgado"] == 2 and faltantes["familia"] == 1


def test_cargar_demo_es_idempotente_y_borrar_respeta_las_grabadas(db, sede):
    _dep(db, sede, "Mesa de Partes")
    primera = cargar_lsp_demo.cargar(db)
    assert primera > 0
    assert cargar_lsp_demo.cargar(db) == 0
    grabada = db.query(models.SenaLSP).filter(models.SenaLSP.glosa == "PISO").one()
    grabada.video, grabada.video_tamano, grabada.video_tipo = VIDEO, len(VIDEO), "video/mp4"
    db.commit()
    assert cargar_lsp_demo.borrar(db) == primera - 1
    assert db.query(models.SenaLSP).count() == 1
