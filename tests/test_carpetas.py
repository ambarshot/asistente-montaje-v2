import os

import pytest

from asistente.carpetas import CarpetaNoValida, validar_carpeta


def test_carpeta_valida(tmp_path):
    assert validar_carpeta(str(tmp_path)) == tmp_path


def test_quita_comillas_y_espacios(tmp_path):
    assert validar_carpeta(f'  "{tmp_path}"  ') == tmp_path


def test_tildes_y_espacios(tmp_path):
    carpeta = tmp_path / "Rodaje Año 2º" / "Tarjeta ñ"
    carpeta.mkdir(parents=True)
    assert validar_carpeta(str(carpeta)) == carpeta


@pytest.mark.parametrize("ruta", ["", "   ", '""'])
def test_vacia(ruta):
    with pytest.raises(CarpetaNoValida) as e:
        validar_carpeta(ruta)
    assert e.value.mensaje == "No has indicado ninguna carpeta."


def test_no_existe(tmp_path):
    with pytest.raises(CarpetaNoValida) as e:
        validar_carpeta(str(tmp_path / "no_existe"))
    assert e.value.mensaje.startswith("No encuentro esa carpeta.")
    assert "no_existe" in e.value.detalle


def test_es_un_archivo(tmp_path):
    archivo = tmp_path / "clip.mp4"
    archivo.write_bytes(b"x")
    with pytest.raises(CarpetaNoValida) as e:
        validar_carpeta(str(archivo))
    assert e.value.mensaje == "Eso es un archivo, no una carpeta. Arrastra la carpeta que lo contiene."


def test_sin_permiso(tmp_path, monkeypatch):
    def denegado(ruta):
        raise PermissionError(13, "Acceso denegado", str(ruta))

    monkeypatch.setattr(os, "scandir", denegado)
    with pytest.raises(CarpetaNoValida) as e:
        validar_carpeta(str(tmp_path))
    assert e.value.mensaje == "No tengo permiso para abrir esa carpeta."


@pytest.mark.parametrize("ruta", [".", "D:", "Rodaje\Tarjeta A"])
def test_ruta_relativa_se_rechaza(ruta):
    with pytest.raises(CarpetaNoValida) as error:
        validar_carpeta(ruta)
    assert error.value.mensaje.startswith("Escribe la ruta completa")
