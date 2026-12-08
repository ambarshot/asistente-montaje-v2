import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from urllib.parse import unquote

import pytest

from asistente.fcpxml import escribir_fcpxml
from asistente.montaje import Marcador
from test_xmeml import proyecto_base


def segundos(texto: str) -> Fraction:
    assert texto.endswith("s")
    return Fraction(texto[:-1])


@pytest.fixture
def raiz():
    return ET.fromstring(escribir_fcpxml(proyecto_base()))


def test_cabecera():
    datos = escribir_fcpxml(proyecto_base())
    assert datos.startswith(b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n<fcpxml version="1.10">')


def test_tiempos_en_borde_de_fotograma(raiz):
    seq = raiz.find(".//sequence")
    formato = next(f for f in raiz.iter("format") if f.get("id") == seq.get("format"))
    paso = segundos(formato.get("frameDuration"))
    assert paso == Fraction(1, 25)
    for clip in seq.find("spine"):
        for atributo in ("offset", "duration"):
            assert (segundos(clip.get(atributo)) / paso).denominator == 1


def test_offset_seguidos_desde_tcStart(raiz):
    seq = raiz.find(".//sequence")
    assert seq.get("tcStart") == "0s"
    fin = segundos(seq.get("tcStart"))
    for clip in seq.find("spine"):
        assert segundos(clip.get("offset")) == fin
        fin += segundos(clip.get("duration"))
    assert segundos(seq.get("duration")) == fin


def test_start_incluye_tc_origen(raiz):
    primero = raiz.find(".//sequence/spine/asset-clip")
    assert primero.get("start") == "36000s"  # TC 10:00:00:00
    asset = next(a for a in raiz.iter("asset") if a.get("id") == primero.get("ref"))
    assert asset.get("start") == "36000s"
    tercero = raiz.findall(".//sequence/spine/asset-clip")[2]
    assert tercero.get("tcFormat") == "DF"


def test_asset_una_vez(raiz):
    rutas = [a.find("media-rep").get("src") for a in raiz.iter("asset")]
    assert len(rutas) == len(set(rutas)) == 4
    ids = [e.get("id") for e in raiz.iter() if e.get("id")]
    assert len(ids) == len(set(ids))


def test_src_ida_y_vuelta(raiz):
    rutas = {Path(unquote(a.find("media-rep").get("src")[len("file:///"):])) for a in raiz.iter("asset")}
    assert Path("D:/Rodaje día 1/Año 2º ñ & cía/Toma «buena» & <2> 🎬.mov") in rutas
    src = next(a.find("media-rep").get("src") for a in raiz.iter("asset"))
    assert src.startswith("file:///D:/") and " " not in src


def test_audio_solo_en_su_evento(raiz):
    zoom = next(a for a in raiz.iter("asset") if a.get("name") == "ZOOM0001.WAV")
    assert zoom.get("hasVideo") == "0" and zoom.get("hasAudio") == "1"
    assert zoom.get("audioChannels") == "2"
    assert all(c.get("ref") != zoom.get("id") for c in raiz.findall(".//sequence/spine/asset-clip"))


def test_eventos_por_bin(raiz):
    eventos = [e.get("name") for e in raiz.iter("event")]
    assert eventos == ["Día 1 — 10 nov 2026 — Sony ILME-FX3", "Día 1 — 10 nov 2026 — ZOOM F3", "Secuencias"]
    sony = raiz.find("library/event")
    assert [c.get("name") for c in sony.findall("asset-clip")] == [
        "C0001.MP4", "C0001.MP4", "Toma «buena» & <2> 🎬.mov"]
    assert raiz.find("library/event[@name='Secuencias']/project").get("name") == "Todo el material"


def test_marcadores():
    p = proyecto_base()
    p.secuencias[0].items[1].marcadores.append(Marcador("En el clip", "nota", 5))
    p.secuencias[0].marcadores.append(Marcador("De la secuencia", entrada=110))
    raiz = ET.fromstring(escribir_fcpxml(p))
    segundo = raiz.findall(".//sequence/spine/asset-clip")[1]
    marcas = {m.get("value"): m for m in segundo.findall("marker")}
    assert set(marcas) == {"En el clip", "De la secuencia"}  # 110 cae en el segundo clip (100-200)
    assert marcas["En el clip"].get("start") == "1/5s" and marcas["En el clip"].get("note") == "nota"
    assert marcas["De la secuencia"].get("start") == "2/5s"
    assert marcas["De la secuencia"].get("duration") == "1/25s"


def test_fcpxml_varias_secuencias():
    from test_xmeml import proyecto_con_stringouts
    raiz = ET.fromstring(escribir_fcpxml(proyecto_con_stringouts()))
    evento = next(e for e in raiz.iter("event") if e.get("name") == "Secuencias")
    nombres = [p.get("name") for p in evento.findall("project")]
    assert nombres == ["Todo el material", "Día 1 — 10 nov 2026", "Día 2 — 11 nov 2026",
                       "Apple iPhone 16", "Sony ILME-FX3"]


# --- Varias pistas (Fase 5): las pistas extra van como clips conectados con «lane» ---

def _multipista():
    from asistente.montaje import Item, Pista
    from test_xmeml_multipista import clip, proyecto
    a, b = clip("A001.MP4"), clip("B001.MP4", pistas=(4,), camara="Cámara B")
    zoom = clip("ZOOM0001.WAV", tipo="audio", fotogramas=900, camara="ZOOM F3")
    p = proyecto(Pista("Cámara A", [Item(a, 0, 0, 250)]), Pista("Cámara B", [Item(b, 30, 10, 210)]),
                 Pista("Grabadora", [Item(zoom, 0, 0, 900)]))
    p.secuencias[0].marcadores.append(Marcador("Beat", entrada=500))
    return ET.fromstring(escribir_fcpxml(p))


def test_fcpxml_lanes():
    raiz = _multipista()
    spine = raiz.find(".//sequence/spine")
    assert [e.tag for e in spine] == ["gap"]
    hueco = spine[0]
    assert segundos(hueco.get("duration")) == 36 and hueco.get("offset") == "0s"
    clips = {c.get("name"): c for c in hueco.findall("asset-clip")}
    assert {n: c.get("lane") for n, c in clips.items()} == {"A001.MP4": "1", "B001.MP4": "2", "ZOOM0001.WAV": "-1"}
    de_b = clips["B001.MP4"]
    assert segundos(de_b.get("offset")) == Fraction(30, 25)
    assert segundos(de_b.get("start")) == Fraction(10, 25)
    assert segundos(de_b.get("duration")) == 8


def test_fcpxml_marcadores_de_secuencia_en_el_hueco():
    hueco = _multipista().find(".//sequence/spine/gap")
    marcas = hueco.findall("marker")
    assert [(m.get("value"), segundos(m.get("start"))) for m in marcas] == [("Beat", 20)]
    assert [e.tag for e in hueco][-1] == "marker"   # los marcadores, después de los clips


def test_fcpxml_asset_con_todos_sus_canales():
    raiz = _multipista()
    asset = next(a for a in raiz.iter("asset") if a.get("name") == "B001.MP4")
    assert asset.get("audioChannels") == "4"


def test_marcador_de_un_wav_al_ritmo_de_la_secuencia():
    """Igual que en el XML de Premiere: en un archivo de solo sonido, los fotogramas son los de la secuencia."""
    p = proyecto_base()
    p.secuencias[0].fps = Fraction(50)
    wav = next(c for b in p.bins for c in _todos(b) if c.ficha.tipo == "audio")
    wav.marcadores.append(Marcador("Saturado", entrada=100))
    raiz = ET.fromstring(escribir_fcpxml(p))
    clip = next(c for c in raiz.iter("asset-clip") if c.get("name") == "ZOOM0001.WAV")
    assert segundos(clip.find("marker").get("start")) - segundos(clip.get("start")) == 2


def _todos(carpeta):
    for h in carpeta.hijos:
        yield from (_todos(h) if hasattr(h, "hijos") else [h])
