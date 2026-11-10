import xml.etree.ElementTree as ET
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from urllib.parse import unquote

import pytest

from asistente.fichas import Ficha
from asistente.montaje import Clip, Marcador, construir_proyecto
from asistente.xmeml import escribir_xmeml, pathurl, ruta_desde_pathurl

DATOS = Path(__file__).parent / "datos"
F2997 = Fraction(30000, 1001)


def ficha(ruta, fecha="2026-11-10 10:00", fps=Fraction(25), segundos=4, tc=None, canales=2,
          tipo="video", ancho=1920, alto=1080, camara="Sony ILME-FX3"):
    return Ficha(Path(ruta), tipo, fps if tipo == "video" else None,
                 int(segundos * fps) if tipo == "video" else 0, Fraction(segundos), ancho, alto, 0,
                 tc, canales, 48000, datetime.fromisoformat(fecha), camara, False)


def proyecto_base():
    fichas = [
        ficha("D:/Rodaje día 1/Tarjeta A/C0001.MP4", tc="10:00:00:00"),
        ficha("D:/Rodaje día 1/Tarjeta B/C0001.MP4", fecha="2026-11-10 10:01"),
        ficha("D:/Rodaje día 1/Año 2º ñ & cía/Toma «buena» & <2> 🎬.mov", fecha="2026-11-10 10:02",
              fps=F2997, segundos=Fraction(1001, 300), tc="00:59:59;00"),
        ficha("D:/Rodaje día 1/ZOOM/ZOOM0001.WAV", tipo="audio", camara="ZOOM F3"),
    ]
    return construir_proyecto(fichas, "Prueba & cía")


@pytest.fixture
def raiz():
    return ET.fromstring(escribir_xmeml(proyecto_base()))


def test_doctype_y_utf8():
    datos = escribir_xmeml(proyecto_base())
    assert datos.startswith(b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4">')
    datos.decode("utf-8")


def test_rate_ntsc(raiz):
    seq = raiz.find(".//sequence")
    assert seq.findtext("rate/timebase") == "25" and seq.findtext("rate/ntsc") == "FALSE"
    archivo = next(f for f in raiz.iter("file") if f.findtext("name", "").startswith("Toma"))
    assert archivo.findtext("rate/timebase") == "30" and archivo.findtext("rate/ntsc") == "TRUE"


def test_end_menos_start_igual_out_menos_in(raiz):
    items = raiz.findall(".//sequence//clipitem")
    assert len(items) == 6  # 3 vídeos + su audio
    for item in items:
        valores = [int(item.findtext(k)) for k in ("start", "end", "in", "out")]
        assert all(v >= 0 for v in valores)
        assert valores[1] - valores[0] == valores[3] - valores[2] > 0


def test_file_definido_una_vez(raiz):
    definidos = [f.get("id") for f in raiz.iter("file") if f.find("pathurl") is not None]
    assert len(definidos) == len(set(definidos)) == 4
    citados = {f.get("id") for f in raiz.iter("file")}
    assert citados == set(definidos)


def test_dos_c0001_ids_distintos(raiz):
    rutas = {f.get("id"): ruta_desde_pathurl(f.findtext("pathurl"))
             for f in raiz.iter("file") if f.find("pathurl") is not None}
    c0001 = [i for i, r in rutas.items() if r.name == "C0001.MP4"]
    assert len(c0001) == 2
    ids = [e.get("id") for e in raiz.iter() if e.get("id") and e.tag != "file"]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("ruta", [
    "D:/Rodaje día 1/Año 2º ñ & cía/Toma «buena» & <2> 🎬.mov",
    "C:/Users/Ana María/Vídeos/clip #1 50%.mp4",
])
def test_pathurl_ida_y_vuelta(ruta):
    url = pathurl(Path(ruta))
    assert url.startswith("file://localhost/")
    assert " " not in url and "#" not in url[8:]
    assert ruta_desde_pathurl(url) == Path(ruta)


def test_pathurl_formato_v1():
    url = pathurl(Path("D:/Prueba XML ñ á/Plano.MOV"))
    assert url == "file://localhost/D%3A/Prueba%20XML%20%C3%B1%20%C3%A1/Plano.MOV"


def test_pathurl_red():
    assert pathurl(Path(r"\\servidor\material\a b.mov")) == "file://servidor/material/a%20b.mov"


def test_nombres_raros_escapados(raiz):
    nombres = [e.text for e in raiz.iter("name")]
    assert "Toma «buena» & <2> 🎬.mov" in nombres
    assert raiz.findtext("project/name") == "Prueba & cía"


def test_canales_audio(raiz):
    canales = {f.findtext("name"): f.findtext("media/audio/channelcount")
               for f in raiz.iter("file") if f.find("pathurl") is not None}
    assert canales["ZOOM0001.WAV"] == "2"
    assert all(c == "2" for c in canales.values())


def test_tc_df(raiz):
    archivo = next(f for f in raiz.iter("file") if f.findtext("name", "").startswith("Toma"))
    tc = archivo.find("timecode")
    assert tc.findtext("string") == "00:59:59;00"
    assert tc.findtext("displayformat") == "DF"
    assert tc.findtext("frame") == "107862"


def test_enlace_video_audio(raiz):
    video = raiz.find(".//sequence/media/video/track/clipitem")
    refs = [l.findtext("linkclipref") for l in video.findall("link")]
    assert len(refs) == 2 and video.get("id") in refs
    audio = next(c for c in raiz.iter("clipitem") if c.get("id") == refs[1])
    assert audio.findtext("sourcetrack/mediatype") == "audio"


def test_marcadores_y_colores():
    p = proyecto_base()
    clip = p.bins[0].hijos[0].hijos[0]
    clip.marcadores.append(Marcador("Rojo FCP", "c", 10, -1, "rojo", "fcp"))
    clip.marcadores.append(Marcador("Rojo PPro", "", 20, 30, "rojo", "ppro"))
    p.secuencias[0].marcadores.append(Marcador("Secuencia", entrada=5))
    p.secuencias[0].items[0].marcadores.append(Marcador("En el clip", entrada=3))
    raiz = ET.fromstring(escribir_xmeml(p))
    maestro = next(c for c in raiz.iter("clip") if c.findtext("name") == clip.nombre)
    m1, m2 = maestro.findall("marker")
    assert (m1.findtext("in"), m1.findtext("out")) == ("10", "-1")
    assert m1.find("color/red").text == "210" and m1.find("pproColor") is None
    assert m2.find("color") is None and m2.findtext("pproColor") == "4281740498"
    assert raiz.find(".//sequence/marker/name").text == "Secuencia"
    assert raiz.find(".//sequence//clipitem/marker/name").text == "En el clip"


def test_subclip():
    p = proyecto_base()
    bin_sony = p.bins[0].hijos[0]
    maestro = bin_sony.hijos[0]
    bin_sony.hijos.append(Clip("clip-sub", maestro.ficha, "C0001 (subclip)", subclip=(50, 75)))
    raiz = ET.fromstring(escribir_xmeml(p))
    sub = next(c for c in raiz.iter("clip") if c.findtext("name") == "C0001 (subclip)")
    principal = next(c for c in raiz.iter("clip") if c.findtext("ismasterclip") == "TRUE")
    assert sub.findtext("ismasterclip") == "FALSE"
    assert sub.findtext("masterclipid") == principal.findtext("masterclipid")
    assert (sub.findtext("in"), sub.findtext("out")) == ("50", "75")
    assert sub.findtext("subclipinfo/startoffset") == "50"
    assert sub.findtext("subclipinfo/endoffset") == "25"  # 100 fotogramas - 75


def test_snapshot():
    """Si cambia, revisar el diff a mano y, si es correcto, regenerar referencia.xml."""
    esperado = (DATOS / "referencia.xml").read_bytes().replace(b"\r\n", b"\n")  # git puede poner CRLF
    assert escribir_xmeml(proyecto_base()) == esperado
