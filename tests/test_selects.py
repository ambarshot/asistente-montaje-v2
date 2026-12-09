"""Secuencia «Selects» (Fase 7): los mejores tramos, recortados, en orden de rodaje."""

from datetime import datetime
from fractions import Fraction
from pathlib import Path

from asistente.analisis import Evento, Tramo
from asistente.fichas import Ficha
from asistente.montaje import Clip, Formato
from asistente.selects import ID_SELECTS, marcar_avisos, secuencia_selects

F25 = Formato(1920, 1080, Fraction(25))


def clip(nombre, minuto, segundos=20.0, fps=Fraction(25)):
    ficha = Ficha(ruta=Path(f"C:/p/{nombre}"), tipo="video", fps=fps, fotogramas=int(segundos * fps),
                  duracion=Fraction(segundos), ancho=1920, alto=1080, rotacion=0, tc_inicio=None, canales_audio=2,
                  frecuencia_audio=48000, fecha=datetime(2026, 5, 1, 10, minuto), camara="A", vfr=False)
    return Clip(nombre, ficha, nombre)


def test_orden_de_rodaje_recorte_y_marcador():
    b, a = clip("B.mp4", 5), clip("A.mp4", 1)
    analisis = {a.ficha.ruta: [Tramo(0, 4, 50, ["−50: algo"]), Tramo(4, 8, 90, [])],
                b.ficha.ruta: [Tramo(2, 6, 80, ["−20: Audio saturado del 0:03 al 0:04"])]}
    s = secuencia_selects([b, a], analisis, F25)
    assert s.id == ID_SELECTS and s.nombre == "02_Selects" and s.carpeta == ()
    assert [(i.clip.nombre, i.inicio, i.entrada, i.salida) for i in s.items] == \
        [("A.mp4", 0, 100, 200), ("B.mp4", 100, 50, 150)]
    m = s.items[1].marcadores[0]
    assert m.nombre == "Nota 80" and "Audio saturado" in m.comentario and m.color is None


def test_maximo_por_clip_los_mejores_y_en_orden():
    a = clip("A.mp4", 1, 60)
    tramos = [Tramo(t, t + 4, nota, []) for t, nota in zip(range(0, 40, 4), [71, 95, 72, 99, 73, 98, 50, 50, 50, 50])]
    s = secuencia_selects([a], {a.ficha.ruta: tramos}, F25, max_por_clip=3)
    assert [i.entrada for i in s.items] == [100, 300, 500]     # 95, 99 y 98, en el orden del clip


def test_tramos_seguidos_se_juntan_en_uno():
    a = clip("A.mp4", 1)
    s = secuencia_selects([a], {a.ficha.ruta: [Tramo(0, 4, 90, []), Tramo(4, 8, 80, [])]}, F25)
    assert [(i.entrada, i.salida) for i in s.items] == [(0, 200)]
    assert s.items[0].marcadores[0].nombre == "Nota 80"


def test_notas_manuales_mandan():
    a, b = clip("A.mp4", 1), clip("B.mp4", 2)
    analisis = {a.ficha.ruta: [Tramo(0, 4, 30, [])], b.ficha.ruta: [Tramo(0, 4, 100, [])]}
    s = secuencia_selects([a, b], analisis, F25, notas_manuales={a.ficha.ruta: "buena", b.ficha.ruta: "mala"})
    assert [i.clip.nombre for i in s.items] == ["A.mp4"]
    assert s.items[0].marcadores[0].nombre == "Buena (tu nota)"


def test_nada_llega_a_la_nota_no_hay_secuencia():
    a = clip("A.mp4", 1)
    assert secuencia_selects([a], {a.ficha.ruta: [Tramo(0, 4, 60, [])]}, F25) is None
    assert secuencia_selects([a], {}, F25) is None


def test_fps_distinto_se_pasa_a_la_secuencia():
    a = clip("A.mp4", 1, fps=Fraction(50))
    s = secuencia_selects([a], {a.ficha.ruta: [Tramo(2, 6, 90, [])]}, F25)
    assert (s.items[0].entrada, s.items[0].salida) == (50, 150)


def test_avisos_como_marcadores_rojos_en_el_clip():
    a = clip("A.mp4", 1, fps=Fraction(50))
    marcar_avisos(a, [Evento("desenfoque", 4.0, 7.0), Evento("corte", 9.0, 9.0), Evento("barrido", 1.0, 3.0)])
    assert [(m.nombre, m.entrada, m.salida, m.color) for m in a.marcadores] == \
        [("Desenfocado", 200, 350, "rojo"), ("Barrido intencionado", 50, 150, "azul")]


def test_avisos_de_un_wav_al_ritmo_de_la_secuencia_y_dentro_del_clip():
    """Un WAV no tiene fotogramas: sus marcadores van al ritmo de la secuencia (como los escribe el XML)."""
    import dataclasses
    wav = clip("080101-002.wav", 2, segundos=12.0)
    wav.ficha = dataclasses.replace(wav.ficha, tipo="audio", fps=None, fotogramas=0)
    marcar_avisos(wav, [Evento("saturado", 10.0, 11.0), Evento("silencio", 11.5, 13.0)], fps_sin_video=Fraction(50))
    assert [(m.entrada, m.salida) for m in wav.marcadores] == [(500, 550), (575, 600)]


def test_tramos_de_menos_de_2_s_no_entran():
    from asistente.selects import elegidos
    assert elegidos([Tramo(0, 1.5, 100, [])], 70, 3) == []
    assert len(elegidos([Tramo(0, 2.0, 100, [])], 70, 3)) == 1


def test_buena_del_parte_dice_que_es_del_parte():
    a = clip("A.mp4", 1)
    s = secuencia_selects([a], {}, F25, notas_manuales={a.ficha.ruta: "buena"}, del_parte={a.ficha.ruta})
    assert s.items[0].marcadores[0].nombre == "Buena (parte)"
