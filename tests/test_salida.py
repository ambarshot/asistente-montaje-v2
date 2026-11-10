import os

import pytest

from asistente import salida


def test_xml_en_el_proyecto(tmp_path):
    proyecto = tmp_path / "Boda Ana y Luis"
    proyecto.mkdir()
    assert salida.carpeta_xml(proyecto) == proyecto / "XML"
    assert (proyecto / "XML").is_dir()


def test_sin_proyecto_va_a_documentos(tmp_path, monkeypatch):
    monkeypatch.setenv("ASISTENTE_SALIDA", str(tmp_path / "Documentos"))
    assert salida.carpeta_xml() == tmp_path / "Documentos" / "Asistente de montaje" / "XML"
    assert salida.carpeta_xml().is_dir()


def test_documentos_reales_de_windows(monkeypatch):
    monkeypatch.delenv("ASISTENTE_SALIDA", raising=False)
    documentos = salida.carpeta_documentos()
    assert documentos.is_absolute() and documentos.exists()


def test_destino_dentro_del_origen(tmp_path):
    origen = tmp_path / "Tarjeta A"
    (origen / "DCIM").mkdir(parents=True)
    assert salida.dentro_de(origen / "DCIM" / "XML", origen)
    assert salida.dentro_de(origen, origen)
    assert salida.dentro_de(tmp_path / "TARJETA a" / "xml", origen)  # Windows no distingue mayúsculas
    assert not salida.dentro_de(tmp_path / "Tarjeta A2", origen)
    assert not salida.dentro_de(tmp_path, origen)


def test_no_sobrescribe(tmp_path):
    (tmp_path / "Boda — Premiere y DaVinci.xml").write_bytes(b"viejo")
    (tmp_path / "Boda — Premiere y DaVinci (2).xml").write_bytes(b"viejo")
    ruta = salida.ruta_libre(tmp_path, "Boda — Premiere y DaVinci.xml")
    assert ruta.name == "Boda — Premiere y DaVinci (3).xml"
    salida.guardar_seguro(ruta, b"nuevo")
    assert ruta.read_bytes() == b"nuevo"
    assert (tmp_path / "Boda — Premiere y DaVinci.xml").read_bytes() == b"viejo"


def test_sin_restos_parte_si_falla(tmp_path, monkeypatch):
    def falla(*args):
        raise OSError("disco lleno")

    monkeypatch.setattr(os, "replace", falla)
    with pytest.raises(OSError):
        salida.guardar_seguro(tmp_path / "a.xml", b"x")
    assert list(tmp_path.iterdir()) == []
