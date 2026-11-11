from pathlib import Path

import pytest

from asistente.nombres import mismo_disco_fisico, nombre_seguro, validar_destinos
from asistente.trabajos import ErrorParaUsuario


@pytest.mark.parametrize("texto, esperado", [
    ("Sony: A/B?", "Sony A B"),
    ("CON", "CON_"),
    ("com1", "com1_"),
    ("Año 2º.", "Año 2º"),
    ("  Móvil   Ana  ", "Móvil Ana"),
    ('a<b>c"d|e*f\\g', "a b c d e f g"),
    ("tab\taquí\x01", "tab aquí"),
    ("...", "Sin nombre"),
    ("", "Sin nombre"),
    ("Zoom F6 ñ", "Zoom F6 ñ"),
])
def test_nombre_seguro_tabla(texto, esperado):
    assert nombre_seguro(texto) == esperado


def test_nombre_seguro_largo():
    resultado = nombre_seguro("x" * 199 + " y")
    assert len(resultado) == 80
    assert nombre_seguro("a" * 79 + " b") == "a" * 79  # sin espacio al final tras cortar


def test_proyecto_dentro_del_origen(tmp_path):
    origen = tmp_path / "Rodaje"
    origen.mkdir()
    with pytest.raises(ErrorParaUsuario, match="dentro de la carpeta del material"):
        validar_destinos([origen], origen / "Proyecto", None)


def test_origen_dentro_del_proyecto(tmp_path):
    proyecto = tmp_path / "Proyecto"
    (proyecto / "Tarjeta").mkdir(parents=True)
    with pytest.raises(ErrorParaUsuario, match="ya está dentro del proyecto"):
        validar_destinos([proyecto / "Tarjeta"], proyecto, None)


def test_copia_dentro_del_proyecto(tmp_path):
    origen, proyecto = tmp_path / "Rodaje", tmp_path / "Proyecto"
    origen.mkdir()
    with pytest.raises(ErrorParaUsuario, match="copia de seguridad"):
        validar_destinos([origen], proyecto, proyecto / "Copia")
    with pytest.raises(ErrorParaUsuario, match="copia de seguridad"):
        validar_destinos([origen], proyecto, tmp_path)  # proyecto dentro de la copia
    with pytest.raises(ErrorParaUsuario, match="copia de seguridad"):
        validar_destinos([origen], proyecto, origen / "Copia")


def test_mayusculas_distintas_misma_ruta(tmp_path):
    origen = tmp_path / "Rodaje"
    origen.mkdir()
    with pytest.raises(ErrorParaUsuario):
        validar_destinos([origen], Path(str(origen).upper()) / "Proyecto", None)


def test_destinos_correctos_no_lanzan(tmp_path):
    origen = tmp_path / "Rodaje"
    origen.mkdir()
    validar_destinos([origen], tmp_path / "Proyecto", tmp_path / "Copia")


def test_misma_letra_es_mismo_disco(tmp_path):
    assert mismo_disco_fisico(tmp_path / "a", tmp_path / "b") is True
