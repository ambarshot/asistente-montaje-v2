from datetime import datetime
from fractions import Fraction
from pathlib import Path

from asistente.fichas import Ficha
from asistente.montaje import Bin, Clip, Formato, construir_proyecto, incidencias_de

F2997 = Fraction(30000, 1001)


def ficha(nombre, fecha, camara="Sony ILME-FX3", tipo="video", fps=Fraction(25), segundos=4,
          ancho=3840, alto=2160, tc=None, vfr=False, canales=2):
    fotogramas = int(segundos * fps) if fps else 0
    return Ficha(Path("D:/Rodaje") / camara / nombre, tipo, fps if tipo == "video" else None,
                 fotogramas if tipo == "video" else 0, Fraction(segundos), ancho, alto, 0, tc,
                 canales, 48000, datetime.fromisoformat(fecha), camara, vfr)


def nombres_bin(b: Bin):
    return [h.nombre for h in b.hijos]


def test_bins_por_dia_y_camara():
    fichas = [
        ficha("C0001.MP4", "2026-11-10 10:00"),
        ficha("IMG_1.MOV", "2026-11-10 11:00", camara="Apple iPhone 16"),
        ficha("C0002.MP4", "2026-11-11 03:00"),   # madrugada: sigue siendo el día 1
        ficha("C0003.MP4", "2026-11-11 09:00"),
        ficha("ZOOM0001.WAV", "2026-11-10 10:05", camara="ZOOM F3", tipo="audio"),
    ]
    p = construir_proyecto(fichas, "Boda")
    assert [b.nombre for b in p.bins] == ["Día 1 — 10 nov 2026", "Día 2 — 11 nov 2026"]
    assert nombres_bin(p.bins[0]) == ["Apple iPhone 16", "Sony ILME-FX3", "ZOOM F3"]
    sony = p.bins[0].hijos[1]
    assert [c.nombre for c in sony.hijos] == ["C0001.MP4", "C0002.MP4"]
    assert all(isinstance(c, Clip) for c in sony.hijos)


def test_orden_de_rodaje():
    fichas = [
        ficha("B.MP4", "2026-11-10 10:00", tc="10:00:05:00"),
        ficha("C.MP4", "2026-11-10 09:00"),
        ficha("A.MP4", "2026-11-10 10:00", tc="10:00:01:00"),
    ]
    p = construir_proyecto(fichas, "x")
    seq = p.secuencias[0]
    assert seq.nombre == "Todo el material"
    assert [i.clip.nombre for i in seq.items] == ["C.MP4", "A.MP4", "B.MP4"]


def test_formato_mayoritario():
    fichas = [ficha("1.MP4", "2026-11-10 10:00", fps=F2997, ancho=1920, alto=1080),
              ficha("2.MP4", "2026-11-10 10:01"), ficha("3.MP4", "2026-11-10 10:02")]
    seq = construir_proyecto(fichas, "x").secuencias[0]
    assert (seq.ancho, seq.alto, seq.fps) == (3840, 2160, Fraction(25))


def test_formato_del_perfil_manda():
    fichas = [ficha("1.MP4", "2026-11-10 10:00"), ficha("2.MP4", "2026-11-10 10:01")]
    reel = Formato(1080, 1920, Fraction(30))
    seq = construir_proyecto(fichas, "x", formato=reel).secuencias[0]
    assert (seq.ancho, seq.alto, seq.fps) == (1080, 1920, Fraction(30))
    assert [i.salida - i.entrada for i in seq.items] == [120, 120]  # 4 s a 30 fps


def test_sin_huecos_ni_solapes():
    fichas = [ficha("1.MP4", "2026-11-10 10:00", segundos=3),
              ficha("2.MP4", "2026-11-10 10:01", fps=F2997, segundos=Fraction(1001, 300)),
              ficha("3.MP4", "2026-11-10 10:02", segundos=2)]
    seq = construir_proyecto(fichas, "x").secuencias[0]
    fin = 0
    for item in seq.items:
        assert item.inicio == fin
        assert item.salida > item.entrada == 0
        fin = item.inicio + item.salida - item.entrada
    assert [i.salida for i in seq.items] == [75, 83, 50]  # 3,337 s a 25 fps = 83 fotogramas


def test_audio_solo_en_bin():
    fichas = [ficha("C0001.MP4", "2026-11-10 10:00"),
              ficha("ZOOM0001.WAV", "2026-11-10 10:00", camara="ZOOM F3", tipo="audio")]
    p = construir_proyecto(fichas, "x")
    assert [i.clip.nombre for i in p.secuencias[0].items] == ["C0001.MP4"]
    assert "ZOOM F3" in nombres_bin(p.bins[0])


def test_fotos_fuera():
    fichas = [ficha("C0001.MP4", "2026-11-10 10:00"),
              ficha("IMG_1.JPG", "2026-11-10 10:00", tipo="foto", camara="Apple iPhone 16")]
    p = construir_proyecto(fichas, "x")
    assert nombres_bin(p.bins[0]) == ["Sony ILME-FX3"]


def test_sin_videos_no_hay_secuencia():
    p = construir_proyecto([ficha("Z.WAV", "2026-11-10 10:00", tipo="audio")], "x")
    assert p.secuencias == []


def test_vfr_da_incidencia():
    fichas = [ficha("IMG_1.MOV", "2026-11-10 10:00", vfr=True), ficha("C1.MP4", "2026-11-10 10:00")]
    avisos = incidencias_de(fichas)
    assert len(avisos) == 1
    assert avisos[0].startswith("«IMG_1.MOV» tiene velocidad de fotogramas variable")


def test_ids_deterministas():
    fichas = [ficha("B.MP4", "2026-11-10 10:01"), ficha("A.MP4", "2026-11-10 10:00")]
    p1 = construir_proyecto(fichas, "x")
    p2 = construir_proyecto(list(reversed(fichas)), "x")
    assert [i.clip.id for i in p1.secuencias[0].items] == ["clip-1", "clip-2"]
    assert [i.clip.id for i in p2.secuencias[0].items] == ["clip-1", "clip-2"]
    assert p1.secuencias[0].id == "secuencia-1"


def test_fps_mezclados_no_pasan_del_final_del_archivo():
    fichas = [ficha("1.MP4", "2026-11-10 10:00", fps=F2997, segundos=Fraction(1001, 100)),
              ficha("2.MP4", "2026-11-10 10:01", segundos=10)]
    seq = construir_proyecto(fichas, "x").secuencias[0]
    largo = seq.items[1].salida - seq.items[1].entrada
    assert Fraction(largo) / F2997 <= 10  # 299 fotogramas, no 300


def test_video_girado_avisa_de_que_puede_salir_tumbado():
    from dataclasses import replace
    vertical = replace(ficha("IMG_0001.MOV", "2026-11-10 10:00", ancho=1080, alto=1920), rotacion=270)
    del_reves = replace(ficha("IMG_0002.MOV", "2026-11-10 10:01"), rotacion=180)
    normal = ficha("C0001.MP4", "2026-11-10 10:02")
    avisos = incidencias_de([vertical, del_reves, normal])
    assert avisos == [
        "«IMG_0001.MOV»: vídeo vertical de móvil; puede salir tumbado en Premiere. Gíralo a mano.",
        "«IMG_0002.MOV»: vídeo grabado con el móvil del revés; puede salir boca abajo en Premiere. "
        "Gíralo a mano.",
    ]
