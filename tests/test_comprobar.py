import json
import logging

from asistente import __version__, acerca, comprobar, registro


def test_comprobar_escribe_json(tmp_path, monkeypatch):
    monkeypatch.setattr(acerca, "version_herramienta", lambda n: f"{n} version 9.0")
    destino = tmp_path / "comprobacion.json"
    assert comprobar.comprobar(destino) is True
    datos = json.loads(destino.read_text(encoding="utf-8"))
    assert datos == {
        "version": __version__,
        "ffmpeg": "ffmpeg version 9.0",
        "ffprobe": "ffprobe version 9.0",
        "servidor_ok": True,
        "interfaz_ok": True,
        "sonido_ok": True,
        "voz_ok": True,
        "ok": True,
    }


def test_comprobar_falla_sin_ffmpeg(tmp_path, monkeypatch):
    monkeypatch.setattr(acerca, "version_herramienta", lambda n: None)
    destino = tmp_path / "c.json"
    assert comprobar.comprobar(destino) is False
    assert json.loads(destino.read_text(encoding="utf-8"))["ok"] is False


def test_registro_escribe_en_datos(datos_temporales):
    ruta = registro.configurar_registro()
    logging.getLogger("asistente.prueba").warning("hola registro")
    for h in logging.getLogger().handlers:
        h.flush()
    assert ruta == datos_temporales / "registro.log"
    assert "hola registro" in ruta.read_text(encoding="utf-8")
    registro.quitar_registro()
