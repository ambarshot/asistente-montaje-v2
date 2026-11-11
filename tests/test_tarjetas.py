from datetime import datetime
from fractions import Fraction
from pathlib import Path

import pytest

from asistente.marcas import sony
from asistente.tarjetas import clasificar


class Ctx:
    def __init__(self):
        self.incidencias = []

    def progreso(self, *a):
        pass

    def comprobar_cancelado(self):
        pass

    def incidencia(self, texto):
        self.incidencias.append(texto)


@pytest.fixture(scope="module")
def clasificado(rodaje):
    ctx = Ctx()
    entradas = clasificar(ctx, rodaje)
    return {e.relativa.replace("\\", "/"): e for e in entradas}, ctx


def test_reconoce_sony_anidada(clasificado):
    entradas, _ = clasificado
    a = entradas["Tarjeta A/PRIVATE/M4ROOT/CLIP/C0001.MP4"]
    b = entradas["Copias/varias/Tarjeta B/PRIVATE/M4ROOT/CLIP/C0001.MP4"]
    assert (a.clase, a.marca, a.tarjeta) == ("video", "Sony", "Tarjeta A")
    assert (b.clase, b.marca, b.tarjeta) == ("video", "Sony", "Tarjeta B")
    assert a.tamano > 0 and a.mtime_ns > 0


def test_sistema_solo_bajo_tarjeta(clasificado):
    entradas, _ = clasificado
    for rel in ("Tarjeta A/PRIVATE/M4ROOT/MEDIAPRO.XML", "Tarjeta A/PRIVATE/M4ROOT/STATUS.BIN",
                "Tarjeta A/PRIVATE/M4ROOT/THMBNL/C0001T01.JPG"):
        assert entradas[rel].clase == "sistema", rel


def test_auxiliar_sigue_a_su_clip(clasificado, rodaje):
    entradas, _ = clasificado
    xml = entradas["Tarjeta A/PRIVATE/M4ROOT/CLIP/C0001M01.XML"]
    assert xml.clase == "auxiliar" and xml.principal == rodaje / "Tarjeta A/PRIVATE/M4ROOT/CLIP/C0001.MP4"
    aae = entradas["Móvil Ana/IMG_0001.AAE"]
    assert aae.clase == "auxiliar" and aae.principal.name == "IMG_0001.MOV"


def test_basura_no_se_devuelve_pero_se_cuenta(clasificado):
    entradas, ctx = clasificado
    assert "Thumbs.db" not in entradas and "Móvil Ana/._IMG_0001.MOV" not in entradas
    assert any("2 archivos del sistema" in i for i in ctx.incidencias), ctx.incidencias


def test_documento_y_revisar(clasificado):
    entradas, _ = clasificado
    assert entradas["parte de script.xlsx"].clase == "documento"
    assert entradas["notas"].clase == "revisar"
    assert entradas["roto.mp4"].clase == "video"  # el contenido se mira después con ffprobe


def test_tarjeta_de_carpeta_suelta(clasificado, rodaje):
    entradas, _ = clasificado
    assert entradas["Móvil Ana/IMG_0001.MOV"].tarjeta == "Móvil Ana"
    assert entradas["Móvil Ana/IMG_0001.MOV"].marca is None
    assert entradas["parte de script.xlsx"].tarjeta == rodaje.name


def test_gopro_lrf_es_auxiliar(tmp_path):
    d = tmp_path / "GOPRO" / "DCIM" / "100GOPRO"
    d.mkdir(parents=True)
    (d / "GX010001.MP4").write_bytes(b"1")
    (d / "GL010001.LRF").write_bytes(b"2")
    entradas = {e.ruta.name: e for e in clasificar(Ctx(), tmp_path)}
    assert entradas["GL010001.LRF"].clase == "auxiliar" and entradas["GL010001.LRF"].principal.name == "GX010001.MP4"
    assert entradas["GX010001.MP4"].marca == "GoPro"


def test_sony_xml_tc_bcd(rodaje):
    datos = sony.leer_xml(rodaje / "Tarjeta A/PRIVATE/M4ROOT/CLIP/C0001M01.XML")
    assert datos["modelo"] == "Sony ILME-FX3" and datos["serie"] == "1111111"
    assert datos["tc"] == "03:42:36:00" and datos["fps"] == Fraction(25)
    assert datos["fecha"] == datetime.fromisoformat("2026-11-10T11:00:00+01:00").astimezone().replace(tzinfo=None)


def test_sony_tc_drop_frame():
    assert sony.tc_desde_bcd("40000110", Fraction(30000, 1001)) == "10:01:00;00"


def test_sony_xml_roto(tmp_path):
    (tmp_path / "roto.xml").write_text("<NonRealTimeMeta><Device", encoding="utf-8")
    assert sony.leer_xml(tmp_path / "roto.xml") == {}
    assert sony.leer_xml(tmp_path / "no existe.xml") == {}


def test_desconocido_en_dcim_va_a_revisar(tmp_path):
    d = tmp_path / "Fuji" / "DCIM" / "100_FUJI"
    d.mkdir(parents=True)
    (d / "DSCF0001.RAF").write_bytes(b"1")
    (d / "DSCF0002.HIF").write_bytes(b"2")
    entradas = {e.ruta.name: e for e in clasificar(Ctx(), tmp_path)}
    assert entradas["DSCF0001.RAF"].clase == "foto"
    assert entradas["DSCF0002.HIF"].clase == "foto"


def test_desconocido_suelto_en_dcim_no_se_esconde(tmp_path):
    d = tmp_path / "Cam" / "DCIM" / "100MEDIA"
    d.mkdir(parents=True)
    (d / "RARO0001.XYZ").write_bytes(b"1")
    entradas = {e.ruta.name: e for e in clasificar(Ctx(), tmp_path)}
    assert entradas["RARO0001.XYZ"].clase == "revisar"
