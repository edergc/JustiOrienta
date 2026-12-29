"""La ruta /salud la usa el monitoreo del servidor: debe responder 503 si la base no contesta."""
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.main import app

client = TestClient(app)


def test_salud_operativo():
    r = client.get("/api/v1/salud")
    assert r.status_code == 200
    assert r.json()["estado"] == "operativo"


def test_salud_sin_base_responde_503():
    with patch.object(Session, "execute", side_effect=Exception("sin conexión")):
        r = client.get("/api/v1/salud")
    assert r.status_code == 503
    assert r.json()["base_de_datos"] == "sin conexión"
