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
    assert [m.findtext("pproColor") for m in marcas] == [None, "4281740498", "4294741314"]
    assert (marcas[2].findtext("in"), marcas[2].findtext("out")) == ("75", "100")

    sub = next(c for c in raiz.iter("clip") if c.findtext("ismasterclip") == "FALSE")
    assert (sub.findtext("in"), sub.findtext("out")) == ("50", "125")  # 3 s desde el segundo 2

    vertical = next(s for s in raiz.iter("sequence") if "vertical" in s.findtext("name"))
    sc = vertical.find("media/video/format/samplecharacteristics")
    assert (sc.findtext("width"), sc.findtext("height")) == ("2160", "3840")
    assert (vertical.findtext("rate/timebase"), vertical.findtext("rate/ntsc")) == ("30", "FALSE")
    assert len(vertical.findall("marker")) == 2
    assert vertical.find("media/video/track/clipitem/marker") is not None
    assert [s.findtext("name") for s in raiz.iter("sequence")][0] == "Todo el material"


def test_marcas_en_el_primer_clip_rodado_no_en_el_primero_por_orden_alfabetico():
    """El bin «Apple…» va antes que «Sony…», pero las marcas son para el primer clip de la
    secuencia (A001), que es el que se le pide mirar a quien hace la prueba."""
    from dataclasses import replace
    iphone = replace(ficha("IMG_0001.mov", 5), camara="Apple iPhone",
                     ruta=Path("D:/Prueba XML ñ á º/IMG_0001.mov"))
    p = construir_proyecto([iphone, ficha("A001.mp4", 0)], "Prueba XML", stringouts=())
    anadir_marcas_de_prueba(p)
    raiz = ET.fromstring(escribir_xmeml(p))
    por_nombre = {c.findtext("name"): c for c in raiz.iter("clip")}
    assert len(por_nombre["A001.mp4"].findall("marker")) == 3
    assert len(por_nombre["IMG_0001.mov"].findall("marker")) == 0
    subclips = [n for n in por_nombre if "subclip" in n]
    assert subclips == ["A001.mp4 (subclip: 3 s desde el segundo 2)"]
    sub = por_nombre[subclips[0]]
    assert sub.findtext("masterclipid") == por_nombre["A001.mp4"].get("id")
    for secuencia in raiz.iter("sequence"):
        assert secuencia.find("media/video/track/clipitem").findtext("name") == "A001.mp4"
