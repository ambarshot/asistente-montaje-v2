import sys
from pathlib import Path

from asistente import rutas


def test_recurso_en_desarrollo():
    assert rutas.ruta_recurso("web", "index.html") == Path(rutas.__file__).parent / "web" / "index.html"


def test_recurso_congelado(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert rutas.ruta_recurso("asistente", "web") == tmp_path / "asistente" / "web"


def test_datos_usa_variable(datos_temporales):
    assert rutas.carpeta_datos() == datos_temporales


def test_datos_se_crea(datos_temporales):
    assert not datos_temporales.exists()
    rutas.carpeta_datos()
    assert datos_temporales.is_dir()


def test_datos_por_defecto_en_appdata(monkeypatch, tmp_path):
    monkeypatch.delenv("ASISTENTE_DATOS")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert rutas.carpeta_datos() == tmp_path / "AsistenteMontajeV2"  # nunca la de la v1


def test_raiz_app_congelada(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "AsistenteMontaje.exe"))
    assert rutas.raiz_app() == tmp_path


def test_herramienta_prefiere_tools(monkeypatch, tmp_path):
    (tmp_path / "tools").mkdir()
    falso = tmp_path / "tools" / "ffmpeg.exe"
    falso.write_bytes(b"")
    monkeypatch.setattr(rutas, "raiz_app", lambda: tmp_path)
    monkeypatch.setattr(rutas.shutil, "which", lambda n: "C:/otro/ffmpeg.exe")
    assert rutas.buscar_herramienta("ffmpeg") == falso


def test_herramienta_del_path_si_no_hay_tools(monkeypatch, tmp_path):
    monkeypatch.setattr(rutas, "raiz_app", lambda: tmp_path)
    monkeypatch.setattr(rutas.shutil, "which", lambda n: "C:/otro/ffmpeg.exe")
    assert rutas.buscar_herramienta("ffmpeg") == Path("C:/otro/ffmpeg.exe")


def test_herramienta_ausente_devuelve_none(monkeypatch, tmp_path):
    monkeypatch.setattr(rutas, "raiz_app", lambda: tmp_path)
    monkeypatch.setattr(rutas.shutil, "which", lambda n: None)
    assert rutas.buscar_herramienta("ffmpeg") is None
