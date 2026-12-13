from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ayudas import Ctx
from asistente import acerca, cancion, comprobar, idiomas, servidor, sonda
from asistente.analisis import Evento, texto_evento
from asistente.copia import FalloCopia, copiar_verificado
from asistente.importar import _importar
from asistente.pasos import beats
from asistente.trabajos import ErrorParaUsuario, GestorTrabajos
from test_trabajos import esperar


@pytest.fixture(autouse=True)
def ingles():
    idiomas.cambiar_idioma("en")


def test_analisis():
    assert texto_evento(Evento("saturado", 3.0, 5.0)) == "Clipped audio from 0:03 to 0:05"


def test_copia(tmp_path):
    with pytest.raises(FalloCopia, match="Cannot find the original"):
        copiar_verificado(tmp_path / "missing", [tmp_path / "copy"], lambda _: None, lambda: False)


def test_importacion(tmp_path):
    con = SimpleNamespace(execute=lambda *_: SimpleNamespace(fetchone=lambda: None))
    with pytest.raises(ErrorParaUsuario, match="Cannot find that import in the project"):
        _importar(Ctx(), con, tmp_path, 42, False)


def test_paso_sin_cancion(tmp_path):
    entorno = SimpleNamespace(con=None, proyecto=tmp_path, cancion=None)
    assert beats.ejecutar(Ctx(), entorno, {}).datos["aviso"].startswith("There is no song")


def test_trabajo_terminado():
    gestor = GestorTrabajos()
    assert esperar(gestor, gestor.lanzar("prueba", lambda ctx: None))["texto"] == "Finished."


def test_servidor_en_ingles(tmp_path):
    app = servidor.crear_app("clave", GestorTrabajos())
    with TestClient(app, base_url="http://127.0.0.1", headers={"X-Clave": "clave"}) as cliente:
        assert cliente.post("/api/carpeta", json={"ruta": str(tmp_path / "missing")}).json()[
            "mensaje"].startswith("Cannot find that folder.")
        assert cliente.get("/api/proyectos/pasos").json()["mensaje"] == "Create or open a project first."


def test_comprobacion_de_arranque(tmp_path, monkeypatch):
    monkeypatch.setattr(acerca, "version_herramienta", lambda n: f"{n} version 9.0")
    assert comprobar.comprobar(tmp_path / "check.json")


def test_plan_de_sonido(tmp_path, monkeypatch):
    monkeypatch.setattr(cancion, "elegida", lambda *_: None)
    assert cancion.resumen(None, tmp_path, [], {}, "evento")["plan"].startswith("There is nothing to sync")


def test_error_de_sonda(tmp_path):
    with pytest.raises(sonda.SondaFallida, match="Could not run ffprobe"):
        sonda.sondear(tmp_path / "clip", tmp_path / "no-existe.exe")
