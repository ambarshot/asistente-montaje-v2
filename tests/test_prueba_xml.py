import xml.etree.ElementTree as ET
from datetime import datetime
from fractions import Fraction
from pathlib import Path

from asistente.fichas import Ficha
from asistente.montaje import construir_proyecto
from asistente.prueba_xml import anadir_marcas_de_prueba
from asistente.xmeml import escribir_xmeml


def ficha(nombre, minuto):
    return Ficha(Path("D:/Prueba XML ñ á º") / nombre, "video", Fraction(25), 150, Fraction(6),
                 1920, 1080, 0, "10:00:00:00", 2, 48000,
                 datetime(2026, 11, 10, 10, minuto), "Sony ILME-FX3", False)


def test_marcas_de_prueba_en_xml():
    p = construir_proyecto([ficha("A001.mp4", 0), ficha("A002.mp4", 1)], "Prueba XML")
    anadir_marcas_de_prueba(p)
    raiz = ET.fromstring(escribir_xmeml(p))

    maestro = next(c for c in raiz.iter("clip") if c.findtext("name") == "A001.mp4")
    marcas = maestro.findall("marker")
    assert len(marcas) == 4
    assert marcas[0].find("color") is None and marcas[0].find("pproColor") is None
    assert marcas[1].find("color") is not None and marcas[1].find("pproColor") is None
    assert marcas[2].find("color") is None and marcas[2].find("pproColor") is not None
    assert marcas[3].find("color") is not None and marcas[3].find("pproColor") is not None

    sub = next(c for c in raiz.iter("clip") if c.findtext("ismasterclip") == "FALSE")
    assert (sub.findtext("in"), sub.findtext("out")) == ("50", "125")  # 3 s desde el segundo 2

    vertical = next(s for s in raiz.iter("sequence") if "vertical" in s.findtext("name"))
    sc = vertical.find("media/video/format/samplecharacteristics")
    assert (sc.findtext("width"), sc.findtext("height")) == ("2160", "3840")
    assert (vertical.findtext("rate/timebase"), vertical.findtext("rate/ntsc")) == ("30", "FALSE")
    assert len(vertical.findall("marker")) == 2
    assert vertical.find("media/video/track/clipitem/marker") is not None
    assert [s.findtext("name") for s in raiz.iter("sequence")][0] == "Todo el material"
