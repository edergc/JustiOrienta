"""Búsquedas que se afinan (no se cuentan dos veces) y hora de Lima en lo que
el servidor muestra por su cuenta."""
from datetime import date, datetime, timedelta

from fastapi.testclient import TestClient

from app import crud, models
from app.main import app
from app.models.base import a_hora_lima, ahora_utc, dia_lima_a_utc

client = TestClient(app)


def _buscar(q, **extra):
    return client.get("/api/v1/buscar", params={"q": q, **extra}).json()


def _consultas(db):
    db.expire_all()
    return db.query(models.ConsultaLog).order_by(models.ConsultaLog.id).all()


def test_busqueda_que_se_sigue_escribiendo_cuenta_una_sola_vez(db, sede):
    primera = _buscar("mesa de partes")
    segunda = _buscar("mesa de partes basadre", afina=primera["consulta_id"])
    assert segunda["consulta_id"] == primera["consulta_id"]
    filas = _consultas(db)
    assert len(filas) == 1
    assert filas[0].query_text == "mesa de partes basadre"


def test_repetir_el_mismo_texto_con_afina_no_duplica(db, sede):
    primera = _buscar("prensa")
    _buscar("prensa", afina=primera["consulta_id"])
    assert len(_consultas(db)) == 1


def test_sin_afina_cada_busqueda_cuenta_aparte(db, sede):
    # Dos personas distintas buscando lo mismo, una tras otra.
    _buscar("prensa")
    _buscar("prensa")
    assert len(_consultas(db)) == 2


def test_un_tema_distinto_es_otra_consulta(db, sede):
    primera = _buscar("prensa")
    segunda = _buscar("logistica", afina=primera["consulta_id"])
    assert segunda["consulta_id"] != primera["consulta_id"]
    assert len(_consultas(db)) == 2


def test_despues_de_calificar_la_siguiente_es_otra_consulta(db, sede):
    primera = _buscar("prensa")
    client.post(f"/api/v1/satisfaccion/{primera['consulta_id']}", json={"valor": "si"})
    segunda = _buscar("prensa oficina", afina=primera["consulta_id"])
    assert segunda["consulta_id"] != primera["consulta_id"]


def test_afina_vencido_no_se_une(db, sede):
    primera = _buscar("prensa")
    fila = db.query(models.ConsultaLog).get(primera["consulta_id"])
    fila.fecha = ahora_utc() - timedelta(seconds=30)
    db.commit()
    segunda = _buscar("prensa oficina", afina=primera["consulta_id"])
    assert segunda["consulta_id"] != primera["consulta_id"]


def test_conversion_a_hora_de_lima():
    assert a_hora_lima(datetime(2026, 12, 31, 3, 30)) == datetime(2026, 12, 30, 22, 30)
    assert a_hora_lima(None) is None
    # El día 30/12 en Lima va de 05:00 UTC del 30 a 04:59:59 UTC del 31.
    assert dia_lima_a_utc(date(2026, 12, 30)) == datetime(2026, 12, 30, 5, 0)
    fin = dia_lima_a_utc(date(2026, 12, 30), fin=True)
    assert fin.date() == date(2026, 12, 31) and fin.hour == 4


def test_filtro_de_auditoria_por_dia_usa_el_dia_de_lima(db, admin_usuario):
    # 23:30 del 30/12 en Lima = 04:30 UTC del 31/12: pertenece al día 30.
    db.add(models.Auditoria(usuario_dni="10000001", entidad="sede", accion="editar",
                            fecha=datetime(2026, 12, 31, 4, 30)))
    db.commit()
    del_30 = crud.auditoria.listar(db, desde=date(2026, 12, 30), hasta=date(2026, 12, 30))
    del_31 = crud.auditoria.listar(db, desde=date(2026, 12, 31), hasta=date(2026, 12, 31))
    assert len(del_30) == 1
    assert len(del_31) == 0


def test_favicon():
    r = client.get("/favicon.ico")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/x-icon"
