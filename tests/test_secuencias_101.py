"""1.0.1: secuencias numeradas en el orden del montaje, «Sincronizado» con una cámara y el WAV debajo en
Selects y Assembly (lo que se vio con el corto Faro: una Sony ZV-E10 y una Zoom H4n)."""

import dataclasses
from fractions import Fraction

from asistente.analisis import Tramo
from asistente.assembly import InfoToma, secuencia_assembly
from asistente.crear_xml import xml_de_fichas
from asistente.montaje import Clip, Formato, construir_proyecto
from asistente.notas import InfoClip
from asistente.plan_sincronia import Colocacion, Fuera, Resultado
from asistente.selects import secuencia_selects
from asistente.sincronizado import nombre_de_la_secuencia, secuencias_sincronizadas
from test_cruce_parte import SONIDOS, VIDEOS

F25 = Formato(3840, 2160, Fraction(25))
CLIPS = {f.ruta: Clip(f.ruta.stem, f, f.ruta.name) for f in VIDEOS + SONIDOS}
V0, V1, V2, S0, S1 = VIDEOS[0], VIDEOS[1], VIDEOS[2], SONIDOS[0], SONIDOS[1]
# Dos grupos: C0341 con 080101-002 (el vídeo empieza 2 s después); C0342 con 080101-003 (a la vez).
SINCRONIA = Resultado("directo", [Colocacion(S0, 0, 0.0), Colocacion(V0, 0, 2.0),
                                  Colocacion(S1, 1, 0.0), Colocacion(V1, 1, 0.0)],
                      [Fuera(V2, "no encaja")], 2)


def _nombres(proyecto):
    return [(s.carpeta, s.nombre) for s in proyecto.secuencias]


def test_stringouts_numerados_dentro_de_00():
    otra_camara = [dataclasses.replace(v, camara="B") for v in VIDEOS[3:5]]
    p = construir_proyecto(VIDEOS[:3] + otra_camara + SONIDOS, "Faro")
    carpetas = {c for c, _n in _nombres(p)}
    assert (("00_Stringouts",), "Todo el material") in _nombres(p)
    assert carpetas <= {("00_Stringouts",), ("00_Stringouts", "Por día"), ("00_Stringouts", "Por cámara")}
    assert ("00_Stringouts", "Por cámara") in carpetas


def test_una_camara_es_01_sincronizado_y_lo_de_fuera_99():
    s = secuencias_sincronizadas(CLIPS, SINCRONIA, F25)
    assert [(x.carpeta, x.nombre) for x in s] == [((), "01_Sincronizado"), ((), "99_Sin sincronizar")]
    assert nombre_de_la_secuencia(SINCRONIA) == "01_Sincronizado"


def test_multicamara_solo_si_dos_camaras_graban_a_la_vez():
    b = dataclasses.replace(V1, camara="B")
    # Dos cámaras, pero cada una en su grupo (nunca a la vez): sigue siendo «Sincronizado».
    separadas = Resultado("directo", [Colocacion(S0, 0, 0.0), Colocacion(V0, 0, 2.0),
                                      Colocacion(S1, 1, 0.0), Colocacion(b, 1, 0.0)], [], 2)
    assert nombre_de_la_secuencia(separadas) == "01_Sincronizado"
    juntas = Resultado("directo", [Colocacion(S0, 0, 0.0), Colocacion(V0, 0, 2.0), Colocacion(b, 0, 1.0)], [], 1)
    assert nombre_de_la_secuencia(juntas) == "01_Multicámara"
    clips = dict(CLIPS) | {b.ruta: Clip("b", b, b.ruta.name)}
    assert secuencias_sincronizadas(clips, juntas, F25)[0].nombre == "01_Multicámara"


def test_videoclip_numerado():
    r = Resultado("cancion", [Colocacion(S0, 0, 0.0), Colocacion(V0, 0, 3.0)], [], 1)
    assert nombre_de_la_secuencia(r) == "01_Videoclip — 080101-002"


def test_assembly_lleva_el_wav_de_la_sincronia_aunque_el_parte_no_lo_nombre():
    """En Faro el parte no apuntaba el WAV de cada toma (o no casaba): el sonido sale de la sincronía."""
    tomas = {V0.ruta: InfoToma("3", "24", "1", "buena"), V1.ruta: InfoToma("3", "24", "2", "buena")}
    s, _ = secuencia_assembly(CLIPS, tomas, F25, SINCRONIA)
    assert s.nombre == "03_Assembly"
    camara, sonido = s.todas_las_pistas()
    assert [i.audio_activo for i in camara.items] == [False, False]
    assert [(i.clip.nombre, i.inicio, i.entrada) for i in sonido.items] == [
        ("080101-002.wav", 0, 50), ("080101-003.wav", 750, 0)]


def test_selects_con_el_wav_debajo_y_camara_muda():
    tramos = {V0.ruta: [Tramo(4.0, 10.0, 90)], V1.ruta: [Tramo(0.0, 6.0, 90)]}
    s = secuencia_selects(list(CLIPS.values()), tramos, F25, sincronia=SINCRONIA)
    assert s.nombre == "02_Selects"
    camara, sonido = s.todas_las_pistas()
    assert [(i.clip.nombre, i.inicio, i.entrada, i.salida) for i in camara.items] == [
        ("C0341.MP4", 0, 100, 250), ("C0342.MP4", 150, 0, 150)]
    assert [i.audio_activo for i in camara.items] == [False, False]
    # El tramo 4–10 s de C0341 es el 6–12 s del WAV (el vídeo empezó 2 s después de grabar sonido).
    assert [(i.clip.nombre, i.inicio, i.entrada, i.salida) for i in sonido.items] == [
        ("080101-002.wav", 0, 150, 300), ("080101-003.wav", 150, 0, 150)]


def test_selects_sin_sincronia_sigue_con_el_audio_de_camara():
    s = secuencia_selects(list(CLIPS.values()), {V0.ruta: [Tramo(0.0, 6.0, 90)]}, F25)
    pistas = s.todas_las_pistas()
    assert len(pistas) == 1 and pistas[0].items[0].audio_activo is None


def test_xml_completo_en_orden_de_montaje(tmp_path):
    notas = {V0.ruta: InfoClip("3", "24", "1", nota_parte="buena"), V1.ruta: InfoClip("3", "24", "2", nota_parte="buena")}
    analisis = {V0.ruta: ([Tramo(0.0, 6.0, 90)], []), V1.ruta: ([Tramo(0.0, 6.0, 90)], [])}
    xml, fcpxml, _n = xml_de_fichas(VIDEOS + SONIDOS, "Faro", tmp_path, sincronia=SINCRONIA, analisis=analisis,
                                    notas=notas)
    texto = xml.read_text(encoding="utf-8")
    posiciones = [texto.index(f"<name>{n}</name>") for n in
                  ("00_Stringouts", "01_Sincronizado", "02_Selects", "03_Assembly", "99_Sin sincronizar")]
    assert posiciones == sorted(posiciones)
    assert "<name>Multicámara</name>" not in texto and "<name>01_Multicámara</name>" not in texto
    assert "03_Assembly" in fcpxml.read_text(encoding="utf-8")


def test_wavs_a_la_vez_de_una_grabadora_en_pistas_distintas():
    """Revisión 1.0.1: la H4n en 4CH graba dos WAV a la vez (…M.wav y …I.wav): no pueden pisarse en una pista."""
    otro = dataclasses.replace(S0, ruta=S0.ruta.with_name("080101-002I.wav"))
    clips = dict(CLIPS) | {otro.ruta: Clip("i", otro, otro.ruta.name)}
    r = Resultado("directo", [Colocacion(S0, 0, 0.0), Colocacion(otro, 0, 0.0), Colocacion(V0, 0, 2.0)], [], 1)
    s, _ = secuencia_assembly(clips, {V0.ruta: InfoToma("3", "24", "1", "buena")}, F25, r)
    camara, *sonidos = s.todas_las_pistas()
    assert len(sonidos) == 2 and all(len(p.items) == 1 for p in sonidos)
