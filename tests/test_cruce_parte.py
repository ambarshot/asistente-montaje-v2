"""Cruce del parte con el material (Fase 8): clips por nombre o timecode, sonidos escritos de mil formas."""

from datetime import datetime
from fractions import Fraction
from pathlib import Path

from asistente.cruce_parte import cruzar
from asistente.fichas import Ficha
from asistente.parte import Fila


def ficha(nombre, tipo="video", tc=None, segundos=30):
    fps = Fraction(25) if tipo == "video" else None
    return Ficha(ruta=Path(f"C:/corto/{nombre}"), tipo=tipo, fps=fps, fotogramas=segundos * 25 if fps else 0,
                 duracion=Fraction(segundos), ancho=3840 if fps else 0, alto=2160 if fps else 0, rotacion=0,
                 tc_inicio=tc, canales_audio=2, frecuencia_audio=48000, fecha=datetime(2026, 4, 22, 10),
                 camara="A" if fps else "Grabadora", vfr=False)


VIDEOS = [ficha(f"C034{n}.MP4", tc=f"10:0{n}:00:00") for n in range(1, 8)]
SONIDOS = [ficha(f"080101-00{n}.wav", "audio") for n in range(2, 8)]          # falta el 008


def fila(n, clip="", sonido="", tc="", escena="3", plano="24", toma="1", valoracion="buena"):
    return Fila(numero=n, escena=escena, plano=plano, toma=toma, clip=clip, sonido=sonido, tc=tc,
                valoracion=valoracion)


def test_clips_y_sonidos_escritos_de_varias_formas():
    filas = [fila(2, "C0341", "MONO-080101-002"), fila(3, "c0342.mp4", "Mono 03"), fila(4, "C343", "MONO 04")]
    c = cruzar(filas, VIDEOS + SONIDOS)
    assert [(e.fila.numero, e.video.ruta.name, e.sonido.ruta.name) for e in c.emparejadas] == [
        (2, "C0341.MP4", "080101-002.wav"), (3, "C0342.MP4", "080101-003.wav"), (4, "C0343.MP4", "080101-004.wav")]
    assert c.ignoradas == 0


def test_sonido_que_falta_se_avisa_sin_inventar():
    c = cruzar([fila(2, "C0347", "MONO-080101-008")], VIDEOS + SONIDOS)
    assert c.emparejadas[0].sonido is None
    assert any("C0347" in a.texto and "080101-008" in a.texto and "no está" in a.texto for a in c.avisos)


def test_filas_de_otras_jornadas_se_ignoran_sin_error():
    otras = [fila(n, f"C0{200 + n}", "MONO 1") for n in range(2, 32)]
    c = cruzar(otras + [fila(40, "C0346", "Mono 07")], VIDEOS + SONIDOS)
    assert c.ignoradas == 30 and len(c.emparejadas) == 1
    assert not any(a.grave for a in c.avisos)
    assert any("30 filas" in a.texto for a in c.avisos)


def test_clip_por_timecode():
    c = cruzar([fila(2, tc="10:05:12:00")], VIDEOS)
    assert c.emparejadas[0].video.ruta.name == "C0345.MP4"


def test_ninguna_fila_casa():
    c = cruzar([fila(2, "C9999")], VIDEOS)
    assert c.emparejadas == [] and any(a.grave and "Ninguna fila" in a.texto for a in c.avisos)


def test_clips_que_no_salen_en_el_parte():
    c = cruzar([fila(2, "C0341")], VIDEOS)
    assert any("C0347.MP4" in a.texto and "no aparece" in a.texto for a in c.avisos)


def test_numero_de_sonido_ambiguo_prefiere_el_sincronizado():
    otro = ficha("090202-003.wav", "audio")
    c = cruzar([fila(2, "C0342", "Mono 03")], VIDEOS + SONIDOS + [otro],
               sincronizados={VIDEOS[1].ruta: {SONIDOS[1].ruta}})
    assert c.emparejadas[0].sonido.ruta.name == "080101-003.wav"
    c = cruzar([fila(2, "C0342", "Mono 03")], VIDEOS + SONIDOS + [otro])
    assert c.emparejadas[0].sonido is None and any("varios" in a.texto for a in c.avisos)
