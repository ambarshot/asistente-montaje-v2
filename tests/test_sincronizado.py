"""De colocaciones a secuencias de varias pistas (Fase 5). Sin sonido ni XML."""

from datetime import datetime, timedelta
from fractions import Fraction
from pathlib import Path

from asistente.fichas import Ficha
from asistente.montaje import Clip, Formato, Marcador
from asistente.plan_sincronia import Colocacion, Fuera, Resultado
from asistente.sincronia import Encaje
from asistente.sincronizado import (HUECO_ENTRE_GRUPOS, secuencias_sincronizadas, tc_de_la_alternativa,
                                    tc_del_candidato)

HORA = datetime(2026, 11, 10, 21, 0, 0)
SEGURO = Encaje(0.0, 0.9, 30.0, None, "seguro")


def ficha(nombre, camara, dura, tipo="video", fps=25, empieza=0):
    fps = Fraction(fps)
    return Ficha(Path("D:/Rodaje") / camara / nombre, tipo, fps if tipo == "video" else None,
                 int(dura * fps) if tipo == "video" else 0, Fraction(dura), 1920, 1080, 0, None, 2, 48000,
                 HORA + timedelta(seconds=empieza), camara, False, (2,))


def clips_de(*fichas):
    return {f.ruta: Clip(f"clip-{f.ruta.name}", f, f.ruta.name) for f in fichas}


def puesta(f, grupo, inicio, encaje=SEGURO):
    return Colocacion(f, grupo, inicio, encaje)


def resumen(secuencia):
    """[(pista, suena, [(clip, inicio, entrada, salida)])]"""
    return [(p.nombre, p.audio_activo, [(i.clip.nombre, i.inicio, i.entrada, i.salida) for i in p.items])
            for p in secuencia.pistas]


TEMA = ficha("tema.wav", "Música", 200, "audio")
T1, T2, T3 = ficha("T1.MP4", "A", 200), ficha("T2.MP4", "A", 40, empieza=300), ficha("T3.MP4", "B", 30)


def videoclip(*tomas, fuera=(), **mas):
    r = Resultado("cancion", [Colocacion(TEMA, 0, 0.0), *tomas], list(fuera), 1)
    todas = [TEMA, T1, T2, T3] + [x.ficha for x in fuera]
    return r, secuencias_sincronizadas(clips_de(*todas), r, None, **mas)


def test_videoclip_cancion_abajo_y_tomas_en_su_sitio():
    _, (s,) = videoclip(puesta(T1, 0, 0.0), puesta(T2, 0, 60.5), puesta(T3, 0, 10.02))
    assert (s.id, s.nombre, s.fps, s.ancho) == ("secuencia-videoclip", "Videoclip — tema", 25, 1920)
    assert resumen(s)[0] == ("Canción", True, [("tema.wav", 0, 0, 5000)])
    assert resumen(s)[1:] == [("T1.MP4", False, [("T1.MP4", 0, 0, 5000)]),
                              ("T2.MP4", False, [("T2.MP4", 1513, 0, 1000)]),     # 60,5 s → fotograma más cercano
                              ("T3.MP4", False, [("T3.MP4", 251, 0, 750)])]


def test_una_pista_por_toma_de_serie():
    _, (s,) = videoclip(puesta(T2, 0, 0.0), puesta(T3, 0, 100.0))     # no se pisan, pero cada una en su pista
    assert len(s.pistas) == 3


def test_compactar_junta_las_que_no_se_pisan():
    _, (s,) = videoclip(puesta(T1, 0, 0.0), puesta(T2, 0, 0.0), puesta(T3, 0, 100.0), compactar=True)
    assert [(n, [x[0] for x in items]) for n, _, items in resumen(s)[1:]] == [
        ("Tomas 1", ["T1.MP4"]), ("Tomas 2", ["T2.MP4", "T3.MP4"])]
    assert all(not suena for _, suena, _ in resumen(s)[1:])


def test_toma_que_empieza_antes_se_recorta():
    _, (s,) = videoclip(puesta(T3, 0, -3.0))
    assert resumen(s)[1] == ("T3.MP4", False, [("T3.MP4", 0, 75, 750)])


def test_audio_de_camara_desactivado_con_cancion():
    _, (s,) = videoclip(puesta(T1, 0, 0.0))
    assert [p.audio_activo for p in s.pistas] == [True, False]


def test_beats_como_marcadores_de_secuencia():
    beats = [Marcador("Compás 1", entrada=12, color="azul"), Marcador("Beat", entrada=25)]
    _, (s,) = videoclip(puesta(T1, 0, 0.0), beats=beats)
    assert s.marcadores == beats


def test_solo_la_cancion_no_hace_secuencia():
    assert videoclip()[1] == []
    assert secuencias_sincronizadas({}, None, None) == []
    assert secuencias_sincronizadas({}, Resultado("directo", [], [], 0), None) == []


def test_los_de_fuera_van_a_sin_sincronizar():
    mudo, dudoso, nada = ficha("mudo.MP4", "B", 10), ficha("dudoso.MP4", "B", 10), ficha("nada.MP4", "B", 20)
    fuera = [Fuera(mudo, "No tiene sonido para comparar.", sin_sonido=True), Fuera(dudoso, "…"), Fuera(nada, "…")]
    _, (s, sueltos) = videoclip(puesta(T1, 0, 0.0), fuera=fuera)
    assert (sueltos.id, sueltos.nombre, sueltos.carpeta) == ("secuencia-sin-sincronizar", "Sin sincronizar",
                                                             ("Sin sincronizar",))
    assert [(i.clip.nombre, i.inicio) for i in sueltos.items] == [("dudoso.MP4", 0), ("nada.MP4", 250)]


def test_los_de_fuera_no_entran():
    dudoso = ficha("dudoso.MP4", "B", 10)
    _, (s, _) = videoclip(puesta(T1, 0, 0.0), fuera=[Fuera(dudoso, "…", Colocacion(dudoso, 0, 50.0))])
    assert "dudoso.MP4" not in [i.clip.nombre for p in s.pistas for i in p.items]


def test_tc_del_candidato():
    dudoso, nada = ficha("dudoso.MP4", "B", 10), ficha("nada.MP4", "B", 10)
    encaje = Encaje(61.0, 0.45, 10.0, None, "dudoso", alternativa=151.4)
    con = Fuera(dudoso, "…", Colocacion(dudoso, 0, 61.0, encaje), TEMA, encaje)
    r, (s, _) = videoclip(puesta(T1, 0, 0.0), fuera=[con, Fuera(nada, "…")])
    assert tc_del_candidato(con, s, r) == "00:01:01:00"
    assert tc_de_la_alternativa(con, s, r) == "00:02:31:10"
    assert tc_del_candidato(r.fuera[1], s, r) is None and tc_de_la_alternativa(r.fuera[1], s, r) is None


# --- Modo directo -------------------------------------------------------------------------------------------

ZOOM = ficha("ZOOM0001.WAV", "Zoom", 600, "audio")
A1, A2 = ficha("A001.MP4", "A", 300, empieza=10), ficha("A002.MP4", "A", 100, empieza=2400)
B1, B2 = ficha("B001.MP4", "B", 200, empieza=50), ficha("B002.MP4", "B", 60, empieza=2420)


def directo(*colocadas, grupos=1, fuera=(), formato=None):
    r = Resultado("directo", list(colocadas), list(fuera), grupos)
    return r, secuencias_sincronizadas(clips_de(ZOOM, A1, A2, B1, B2, *[x.ficha for x in fuera]), r, formato)


def test_multicamara_una_pista_por_camara():
    _, (s,) = directo(puesta(A1, 0, 0.0, None), puesta(B1, 0, 40.0))
    assert (s.id, s.nombre) == ("secuencia-multicamara", "Multicámara")
    assert resumen(s) == [("A", True, [("A001.MP4", 0, 0, 7500)]), ("B", False, [("B001.MP4", 1000, 0, 5000)])]
    assert s.marcadores == []


def test_sin_grabadora_suena_v1():
    """V1 es la cámara que más grabó, aunque no sea la primera por nombre."""
    _, (s,) = directo(puesta(B1, 0, 0.0, None), puesta(A2, 0, 20.0))
    assert [(p.nombre, p.audio_activo) for p in s.pistas] == [("B", True), ("A", False)]


def test_grabadora_abajo_y_suena_ella():
    _, (s,) = directo(puesta(ZOOM, 0, 0.0, None), puesta(A1, 0, 10.0), puesta(B1, 0, 50.0))
    assert [(p.nombre, p.audio_activo) for p in s.pistas] == [("A", False), ("B", False), ("Zoom", True)]
    assert resumen(s)[2][2] == [("ZOOM0001.WAV", 0, 0, 15000)]


def test_grabadora_con_un_archivo_por_micro_cada_uno_en_su_pista():
    otro = ficha("ZOOM0001_Tr2.WAV", "Zoom", 600, "audio")
    r = Resultado("directo", [puesta(ZOOM, 0, 0.0, None), puesta(otro, 0, 0.0, None), puesta(A1, 0, 10.0)], [], 1)
    (s,) = secuencias_sincronizadas(clips_de(ZOOM, otro, A1), r, None)
    assert [(p.nombre, p.audio_activo, len(p.items)) for p in s.pistas] == [
        ("A", False, 1), ("Zoom", True, 1), ("Zoom (2)", True, 1)]


def test_una_camara_con_grabadora_se_llama_sincronizado():
    _, (s,) = directo(puesta(ZOOM, 0, 0.0, None), puesta(A1, 0, 10.0))
    assert (s.id, s.nombre) == ("secuencia-sincronizado", "Sincronizado")


def test_grupos_seguidos_con_marcador():
    _, (s,) = directo(puesta(A1, 0, 0.0, None), puesta(B1, 0, 40.0), puesta(A2, 1, 0.0, None), puesta(B2, 1, 20.0),
                      grupos=2)
    segundo = 7500 + HUECO_ENTRE_GRUPOS * 25
    assert resumen(s) == [("A", True, [("A001.MP4", 0, 0, 7500), ("A002.MP4", segundo, 0, 2500)]),
                          ("B", False, [("B001.MP4", 1000, 0, 5000), ("B002.MP4", segundo + 500, 0, 1500)])]
    assert [(m.nombre, m.entrada) for m in s.marcadores] == [("Grupo 1 — 21:00", 0), ("Grupo 2 — 21:40", segundo)]


def test_clip_de_la_guia_que_va_solo_tambien_entra():
    _, (s,) = directo(puesta(A1, 0, 0.0, None), puesta(B1, 0, 40.0), puesta(A2, 1, 0.0, None), grupos=2)
    assert [x[0] for x in resumen(s)[0][2]] == ["A001.MP4", "A002.MP4"]


def test_nada_emparejado_no_hace_secuencia():
    assert directo(puesta(A1, 0, 0.0, None), puesta(A2, 1, 0.0, None), grupos=2)[1] == []


def test_fps_mezclados_sin_solapes():
    """Cámara a 29,97 en secuencia de 25: dos clips seguidos que al redondear se pisarían un fotograma."""
    c1 = ficha("C001.MP4", "C", 10.02, fps=Fraction(30000, 1001))
    c2 = ficha("C002.MP4", "C", 10, fps=Fraction(30000, 1001), empieza=10)
    r = Resultado("directo", [puesta(A1, 0, 0.0, None), puesta(c1, 0, 0.0), puesta(c2, 0, 9.97)], [], 1)
    (s,) = secuencias_sincronizadas(clips_de(A1, c1, c2), r, Formato(1920, 1080, Fraction(25)))
    (pista,) = [p for p in s.pistas if p.nombre == "C"]
    primero, segundo = pista.items
    assert segundo.inicio == 249 and (primero.inicio, primero.entrada, primero.salida) == (0, 0, 249)


def test_tc_del_candidato_en_el_segundo_grupo():
    dudoso = ficha("C009.MP4", "C", 10)
    encaje = Encaje(5.0, 0.3, 10.0, None, "sin_encaje")
    fuera = Fuera(dudoso, "…", Colocacion(dudoso, 1, 25.0, encaje), B2, encaje)
    r, (s, _) = directo(puesta(A1, 0, 0.0, None), puesta(B1, 0, 40.0), puesta(A2, 1, 0.0, None), puesta(B2, 1, 20.0),
                        grupos=2, fuera=[fuera])
    assert tc_del_candidato(fuera, s, r) == "00:05:27:00"      # 300 s + 2 s de hueco + 25 s
