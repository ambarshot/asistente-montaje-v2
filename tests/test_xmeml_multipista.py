"""xmeml con varias pistas de vídeo y audio, clips de más de 2 canales y audio desactivado (Fase 5)."""

import xml.etree.ElementTree as ET
from datetime import datetime
from fractions import Fraction
from pathlib import Path

from asistente.fichas import Ficha
from asistente.montaje import Bin, Clip, Item, Pista, Proyecto, Secuencia
from asistente.xmeml import escribir_xmeml

FPS = Fraction(25)


def clip(nombre, pistas=(2,), tipo="video", fotogramas=250, camara="Cámara A"):
    f = Ficha(Path("D:/Rodaje") / camara / nombre, tipo, FPS if tipo == "video" else None,
              fotogramas if tipo == "video" else 0, Fraction(fotogramas, 25), 1920, 1080, 0, None,
              pistas[0] if pistas else 0, 48000 if pistas else 0, datetime(2026, 11, 10, 10, 0, 0), camara,
              False, tuple(pistas))
    return Clip(f"clip-{camara}-{nombre}", f, nombre)


def proyecto(*pistas, clips=None):
    clips = clips or [i.clip for p in pistas for i in p.items]
    unicos = list({id(c): c for c in clips}.values())
    s = Secuencia("secuencia-multi", "01_Multicámara", FPS, 1920, 1080, pistas=list(pistas))
    return Proyecto("Prueba", bins=[Bin("Material", unicos)], secuencias=[s])


def secuencia(p: Proyecto):
    return ET.fromstring(escribir_xmeml(p)).find(".//sequence")


def pistas_de(seq, tipo):
    return seq.findall(f"media/{tipo}/track")


def test_dos_pistas_de_video_y_sus_audios():
    a, b = clip("A001.MP4"), clip("B001.MP4", camara="Cámara B")
    seq = secuencia(proyecto(Pista("Cámara A", [Item(a, 0, 0, 250)]), Pista("Cámara B", [Item(b, 30, 0, 200)])))
    video = pistas_de(seq, "video")
    assert [[c.findtext("name") for c in t.findall("clipitem")] for t in video] == [["A001.MP4"], ["B001.MP4"]]
    assert video[1].find("clipitem").findtext("start") == "30"
    audio = pistas_de(seq, "audio")
    assert [[c.findtext("name") for c in t.findall("clipitem")] for t in audio] == \
        [["A001.MP4"], ["A001.MP4"], ["B001.MP4"], ["B001.MP4"]]
    assert [t.get("premiereTrackType") for t in audio] == ["Stereo"] * 4
    assert [t.findtext("outputchannelindex") for t in audio] == ["1", "2", "1", "2"]


def test_clip_de_4_canales_cuatro_pistas():
    sony = clip("C0001.MP4", pistas=(4,))
    raiz = ET.fromstring(escribir_xmeml(proyecto(Pista("Sony", [Item(sony, 0, 0, 250)]))))
    audio = pistas_de(raiz.find(".//sequence"), "audio")
    assert len(audio) == 4
    assert [t.get("premiereTrackType") for t in audio] == ["Mono"] * 4
    items = [t.find("clipitem") for t in audio]
    assert [i.findtext("sourcetrack/trackindex") for i in items] == ["1", "2", "3", "4"]
    assert {i.get("premiereChannelType") for i in items} == {"mono"}
    # El archivo declara sus 4 canales, uno por bloque <audio>, como los mono de Premiere.
    archivo = next(f for f in raiz.iter("file") if f.find("media") is not None)
    bloques = archivo.findall("media/audio")
    assert [b.findtext("channelcount") for b in bloques] == ["1"] * 4
    assert [b.findtext("audiochannel/sourcechannel") for b in bloques] == ["1", "2", "3", "4"]


def test_clip_maestro_de_4_canales_en_el_bin():
    sony = clip("C0001.MP4", pistas=(4,))
    raiz = ET.fromstring(escribir_xmeml(proyecto(Pista("Sony", [Item(sony, 0, 0, 250)]))))
    maestro = raiz.find(".//bin/children/clip")
    pistas = maestro.findall("media/audio/track")
    assert len(pistas) == 4
    assert [t.findtext("clipitem/sourcetrack/trackindex") for t in pistas] == ["1", "2", "3", "4"]


def test_cuatro_pistas_mono_del_archivo():
    mxf = clip("A001.MXF", pistas=(1, 1, 1, 1))
    audio = pistas_de(secuencia(proyecto(Pista("MXF", [Item(mxf, 0, 0, 250)]))), "audio")
    assert [t.findtext("clipitem/sourcetrack/trackindex") for t in audio] == ["1", "2", "3", "4"]


def test_clip_solo_audio_en_pista_de_audio():
    a = clip("A001.MP4")
    zoom = clip("ZOOM0001.WAV", pistas=(2,), tipo="audio", fotogramas=500, camara="ZOOM F3")
    seq = secuencia(proyecto(Pista("Cámara A", [Item(a, 40, 0, 250)]), Pista("Grabadora", [Item(zoom, 0, 0, 500)])))
    assert len(pistas_de(seq, "video")) == 1          # la grabadora no ocupa pista de vídeo
    audio = pistas_de(seq, "audio")
    assert [t.findtext("clipitem/name") for t in audio] == ["A001.MP4", "A001.MP4", "ZOOM0001.WAV", "ZOOM0001.WAV"]
    de_zoom = audio[2].find("clipitem")
    assert (de_zoom.findtext("start"), de_zoom.findtext("end")) == ("0", "500")
    assert {enlace.findtext("mediatype") for enlace in de_zoom.findall("link")} == {"audio"}


def test_audio_desactivado():
    a, b = clip("A001.MP4"), clip("B001.MP4", camara="Cámara B")
    seq = secuencia(proyecto(Pista("Cámara A", [Item(a, 0, 0, 250)], audio_activo=False),
                             Pista("Cámara B", [Item(b, 0, 0, 250)])))
    assert [t.findtext("clipitem/enabled") for t in pistas_de(seq, "video")] == ["TRUE", "TRUE"]
    assert [t.findtext("clipitem/enabled") for t in pistas_de(seq, "audio")] == ["FALSE", "FALSE", "TRUE", "TRUE"]


def test_links_apuntan_a_su_pista():
    a1, a2 = clip("A001.MP4"), clip("A002.MP4")
    b = clip("B001.MP4", camara="Cámara B")
    seq = secuencia(proyecto(Pista("Cámara A", [Item(a1, 0, 0, 100), Item(a2, 100, 0, 100)]),
                             Pista("Cámara B", [Item(b, 50, 0, 100)])))
    por_id = {c.get("id"): c for c in seq.iter("clipitem")}
    posicion = {}
    for tipo in ("video", "audio"):
        for n_pista, pista in enumerate(pistas_de(seq, tipo), start=1):
            for n_clip, c in enumerate(pista.findall("clipitem"), start=1):
                posicion[c.get("id")] = (tipo, n_pista, n_clip)
    for c in por_id.values():
        enlaces = c.findall("link")
        assert len(enlaces) == 3
        assert {por_id[e.findtext("linkclipref")].findtext("name") for e in enlaces} == {c.findtext("name")}
        for e in enlaces:
            assert posicion[e.findtext("linkclipref")] == (e.findtext("mediatype"), int(e.findtext("trackindex")),
                                                           int(e.findtext("clipindex")))
    de_b = next(c for c in pistas_de(seq, "video")[1].findall("clipitem"))
    assert sorted(posicion[e.findtext("linkclipref")] for e in de_b.findall("link")) == \
        [("audio", 3, 1), ("audio", 4, 1), ("video", 2, 1)]


def test_clip_definido_una_vez_en_varias_pistas():
    a = clip("A001.MP4")
    raiz = ET.fromstring(escribir_xmeml(proyecto(Pista("Uno", [Item(a, 0, 0, 100)]), Pista("Dos", [Item(a, 0, 100, 200)]))))
    completos = [f for f in raiz.iter("file") if f.find("pathurl") is not None]
    assert len(completos) == 1
    assert len({f.get("id") for f in raiz.iter("file")}) == 1
    ids = [c.get("id") for c in raiz.iter("clipitem")]
    assert len(ids) == len(set(ids))


def test_pista_sin_audio_no_crea_pistas_de_audio():
    mudo = clip("Dron.MP4", pistas=())
    a = clip("A001.MP4")
    seq = secuencia(proyecto(Pista("Dron", [Item(mudo, 0, 0, 100)]), Pista("Cámara A", [Item(a, 0, 0, 100)])))
    assert len(pistas_de(seq, "video")) == 2
    assert [t.findtext("clipitem/name") for t in pistas_de(seq, "audio")] == ["A001.MP4", "A001.MP4"]


def test_misma_entrada_mismo_xml():
    def crear():
        a, b = clip("A001.MP4"), clip("B001.MP4", pistas=(4,), camara="Cámara B")
        return escribir_xmeml(proyecto(Pista("Cámara A", [Item(a, 0, 0, 250)]), Pista("Cámara B", [Item(b, 30, 0, 200)])))
    assert crear() == crear()


def test_duracion_de_la_secuencia_cuenta_todas_las_pistas():
    a = clip("A001.MP4")
    zoom = clip("ZOOM0001.WAV", tipo="audio", fotogramas=900, camara="ZOOM F3")
    seq = secuencia(proyecto(Pista("Cámara A", [Item(a, 0, 0, 250)]), Pista("Grabadora", [Item(zoom, 0, 0, 900)])))
    assert seq.findtext("duration") == "900"
