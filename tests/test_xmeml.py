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
    assert len(items) == 9  # 3 vídeos + su audio estéreo en dos pistas, como lo exporta Premiere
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
    assert len(refs) == 3 and video.get("id") in refs  # vídeo + canal izquierdo + canal derecho
    audios = [next(c for c in raiz.iter("clipitem") if c.get("id") == ref) for ref in refs[1:]]
    assert [a.findtext("sourcetrack/trackindex") for a in audios] == ["1", "2"]
    assert all(a.get("premiereChannelType") == "stereo" for a in audios)
    for clipitem in [video, *audios]:
        assert [l.findtext("linkclipref") for l in clipitem.findall("link")] == refs


def test_marcadores_y_colores_reales_de_premiere():
    """Valores leídos de un XML exportado por Premiere 26.3: solo <pproColor>; el verde va sin color."""
    p = proyecto_base()
    clip = p.bins[0].hijos[0].hijos[0]
    clip.marcadores.append(Marcador("Rojo", "c", 10, -1, "rojo"))
    clip.marcadores.append(Marcador("Azul", "", 20, 30, "azul"))
    clip.marcadores.append(Marcador("Verde", "", 40, color="verde"))
    clip.marcadores.append(Marcador("Sin color", "", 50))
    p.secuencias[0].marcadores.append(Marcador("Secuencia", entrada=5))
    p.secuencias[0].items[0].marcadores.append(Marcador("En el clip", entrada=3))
    raiz = ET.fromstring(escribir_xmeml(p))
    maestro = next(c for c in raiz.iter("clip") if c.findtext("name") == clip.nombre)
    rojo, azul, verde, sin_color = maestro.findall("marker")
    assert (rojo.findtext("in"), rojo.findtext("out")) == ("10", "-1")
    assert rojo.findtext("pproColor") == "4281740498"
    assert azul.findtext("pproColor") == "4294741314"
    assert verde.find("pproColor") is None and sin_color.find("pproColor") is None
    assert [e.tag for e in rojo] == ["comment", "name", "in", "out", "pproColor"]
    assert list(raiz.iter("color")) == []  # Premiere nunca escribe <color> en un marcador
    assert raiz.find(".//sequence/marker/name").text == "Secuencia"
    assert raiz.find(".//sequence//clipitem/marker/name").text == "En el clip"


def test_secuencia_con_la_forma_que_exporta_premiere(raiz):
    seq = raiz.find(".//sequence")
    assert seq.get("explodedTracks") == "true"
    assert [e.tag for e in seq] == ["uuid", "duration", "rate", "name", "media", "timecode"]
    assert len(seq.findtext("uuid")) == 36
    for pista in seq.iter("track"):
        assert pista.findtext("enabled") == "TRUE" and pista.findtext("locked") == "FALSE"
        assert [e.tag for e in pista][-2:] in (["enabled", "locked"], ["locked", "outputchannelindex"])
    pistas_audio = seq.findall("media/audio/track")
    assert [p.findtext("outputchannelindex") for p in pistas_audio] == ["1", "2"]
    assert [p.get("premiereTrackType") for p in pistas_audio] == ["Stereo", "Stereo"]
    assert [p.get("currentExplodedTrackIndex") for p in pistas_audio] == ["0", "1"]
    assert [g.findtext("index") for g in seq.findall("media/audio/outputs/group")] == ["1", "2"]
    item = seq.find("media/video/track/clipitem")
    assert [e.tag for e in item][:11] == ["masterclipid", "name", "enabled", "duration", "rate", "start",
                                          "end", "in", "out", "pproTicksIn", "pproTicksOut"]
    assert item.findtext("pproTicksOut") == str(100 * 10160640000)  # 100 fotogramas a 25 fps


def test_uuid_estable_y_distinto_por_secuencia():
    a = ET.fromstring(escribir_xmeml(proyecto_base())).findtext(".//sequence/uuid")
    b = ET.fromstring(escribir_xmeml(proyecto_base())).findtext(".//sequence/uuid")
    assert a == b


def test_clip_mono_va_en_una_sola_pista():
    p = construir_proyecto([ficha("D:/a/mono.mp4", canales=1)], "x")
    raiz = ET.fromstring(escribir_xmeml(p))
    audio = raiz.findall(".//sequence/media/audio/track/clipitem")
    assert len(audio) == 1 and audio[0].get("premiereChannelType") == "mono"
    assert len(raiz.find(".//sequence/media/video/track/clipitem").findall("link")) == 2


def test_clip_maestro_con_la_forma_de_premiere(raiz):
    maestro = next(c for c in raiz.iter("clip"))
    assert [e.tag for e in maestro] == ["masterclipid", "ismasterclip", "duration", "rate", "in", "out",
                                        "name", "media"]
    assert len(maestro.findall("media/audio/track")) == 2
    interno = maestro.find("media/video/track/clipitem")
    assert interno.findtext("masterclipid") == maestro.get("id")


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


def test_secuencias_dentro_del_bin_secuencias_al_final():
    from asistente.montaje import Bin
    p = construir_proyecto([ficha("D:/Rodaje/C0001.MP4")], "Corto",
                           carpetas={Path("D:/Rodaje/C0001.MP4"): ("01_BRUTOS",)},
                           bins_vacios=[("02_SONIDO", "MUSICA")])
    raiz = ET.fromstring(escribir_xmeml(p))
    hijos = raiz.find("project/children")
    assert hijos.find("sequence") is None
    nombres = [b.findtext("name") for b in hijos.findall("bin")]
    assert nombres == ["01_BRUTOS", "02_SONIDO", "Secuencias"]
    assert hijos.findall("bin")[-1].find("children/bin/children/sequence/name").text == "Todo el material"
    musica = hijos.findall("bin")[1].find("children/bin")
    assert musica.findtext("name") == "MUSICA"
    assert [s.findtext("name") for s in musica.find("children")] == ["(vacío) MUSICA, puedes borrarla"]
    assert Bin  # noqa


def test_bin_con_secuencia_vacia():
    from asistente.montaje import Bin, Secuencia
    p = construir_proyecto([ficha("D:/Rodaje/C0001.MP4")], "Corto")
    p.bins.append(Bin("Vacío B", [Secuencia("vacia-1", "(bin vacío)", Fraction(25), 1920, 1080)]))
    raiz = ET.fromstring(escribir_xmeml(p))
    vacio = [b for b in raiz.iter("bin") if b.findtext("name") == "Vacío B"][0]
    assert vacio.find("children/sequence/name").text == "(bin vacío)"


def test_secuencia_vacia_dura_un_fotograma_desde_cero():
    from asistente.montaje import Bin, Secuencia
    p = construir_proyecto([ficha("D:/Rodaje/C0001.MP4")], "Corto")
    p.bins.append(Bin("Vacío", [Secuencia("vacia-1", "(vacío, puedes borrarla)", Fraction(25), 1920, 1080)]))
    raiz = ET.fromstring(escribir_xmeml(p))
    vacia = [s for s in raiz.iter("sequence") if s.findtext("name") == "(vacío, puedes borrarla)"][0]
    assert vacia.findtext("duration") == "1"
    assert vacia.findtext("timecode/string") == "00:00:00:00" and vacia.findtext("timecode/frame") == "0"


def proyecto_con_stringouts():
    fichas = [
        ficha("D:/R/A/C0001.MP4", fecha="2026-11-10 10:00"),
        ficha("D:/R/I/IMG_1.MOV", fecha="2026-11-10 11:00", camara="Apple iPhone 16", ancho=1080, alto=1920),
        ficha("D:/R/A/C0002.MP4", fecha="2026-11-11 10:00"),
    ]
    return construir_proyecto(fichas, "Boda")


def _bin(padre, nombre):
    return next(b for b in padre.findall("children/bin") if b.findtext("name") == nombre)


def test_xmeml_stringouts_en_sub_bins():
    raiz = ET.fromstring(escribir_xmeml(proyecto_con_stringouts()))
    secuencias = _bin(_bin(raiz.find("project"), "Secuencias"), "00_Stringouts")
    assert [s.findtext("name") for s in secuencias.findall("children/sequence")] == ["Todo el material"]
    assert [b.findtext("name") for b in secuencias.findall("children/bin")] == ["Por día", "Por cámara"]
    dias = _bin(secuencias, "Por día").findall("children/sequence")
    assert [s.findtext("name") for s in dias] == ["Día 1 — 10 nov 2026", "Día 2 — 11 nov 2026"]
    camaras = _bin(secuencias, "Por cámara").findall("children/sequence")
    assert [s.findtext("name") for s in camaras] == ["Apple iPhone 16", "Sony ILME-FX3"]
    sony = camaras[1]
    assert [m.findtext("name") for m in sony.findall("marker")] == ["Día 1 — 10 nov 2026", "Día 2 — 11 nov 2026"]
    assert sony.find("media/audio/track/clipitem") is not None   # con el audio de la cámara


def test_xmeml_clip_definido_una_vez():
    raiz = ET.fromstring(escribir_xmeml(proyecto_con_stringouts()))
    completos = [f for f in raiz.iter("file") if f.find("pathurl") is not None]
    rutas = [f.findtext("pathurl") for f in completos]
    assert len(rutas) == len(set(rutas)) == 3


def test_uuid_de_secuencias_distintos():
    raiz = ET.fromstring(escribir_xmeml(proyecto_con_stringouts()))
    uuids = [s.findtext("uuid") for s in raiz.iter("sequence")]
    ids = [s.get("id") for s in raiz.iter("sequence")]
    assert len(uuids) == len(set(uuids)) == 5 and len(set(ids)) == 5


def test_marcador_de_un_trozo_va_en_tiempo_del_material():
    """En un <clipitem> los marcadores cuentan desde el principio del archivo, no desde el trozo usado."""
    p = proyecto_base()
    item = p.secuencias[0].items[0]
    item.entrada = 20
    item.marcadores.append(Marcador("Punto", entrada=3))
    item.marcadores.append(Marcador("Tramo", entrada=0, salida=10))
    raiz = ET.fromstring(escribir_xmeml(p))
    punto, tramo = raiz.find(".//sequence//clipitem").findall("marker")
    assert (punto.findtext("in"), punto.findtext("out")) == ("23", "-1")
    assert (tramo.findtext("in"), tramo.findtext("out")) == ("20", "30")
