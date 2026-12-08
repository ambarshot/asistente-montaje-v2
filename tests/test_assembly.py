"""Assembly del corto (Fase 8): tomas buenas por escena y plano, con su sonido debajo."""

from fractions import Fraction

from asistente.assembly import ID_ASSEMBLY, InfoToma, secuencia_assembly
from asistente.montaje import Clip, Formato
from asistente.plan_sincronia import Colocacion, Resultado
from test_cruce_parte import SONIDOS, VIDEOS

F25 = Formato(3840, 2160, Fraction(25))
CLIPS = {f.ruta: Clip(f.ruta.stem, f, f.ruta.name) for f in VIDEOS + SONIDOS}


def info(escena, plano, toma, nota, sonido=None):
    return InfoToma(escena, plano, toma, nota, sonido)


def test_orden_natural_y_solo_buenas():
    v = [f.ruta for f in VIDEOS]
    tomas = {v[0]: info("3", "24", "1", "mala"), v[1]: info("3", "24", "2", "buena"),
             v[2]: info("10", "1", "1", "buena"), v[3]: info("3", "24A", "1", "buena"),
             v[4]: info("3", "25", "4", "buena")}
    s, avisos = secuencia_assembly(CLIPS, tomas, F25)
    assert s.id == ID_ASSEMBLY and s.nombre == "Assembly"
    nombres = [i.clip.nombre for p in s.todas_las_pistas() for i in p.items]
    assert nombres == ["C0342.MP4", "C0344.MP4", "C0345.MP4", "C0343.MP4"]       # 24, 24A, 25 y luego la 10
    marcador = s.todas_las_pistas()[0].items[0].marcadores[0]
    assert marcador.nombre == "Esc 3 · Pl 24 · T 2" and avisos == []


def test_plano_sin_buena_entra_la_ultima_no_mala_con_aviso():
    v = [f.ruta for f in VIDEOS]
    tomas = {v[0]: info("3", "26", "1", "dudosa"), v[1]: info("3", "26", "2", ""), v[2]: info("3", "26", "3", "mala"),
             v[3]: info("3", "27", "1", "mala")}
    s, avisos = secuencia_assembly(CLIPS, tomas, F25)
    items = s.todas_las_pistas()[0].items
    assert [i.clip.nombre for i in items] == ["C0342.MP4"]
    assert items[0].marcadores[-1].color == "rojo" and "Sin toma buena" in items[0].marcadores[-1].nombre
    assert any("plano 27" in a for a in avisos)


def test_sonido_sincronizado_debajo_y_camara_muda():
    v, s0 = VIDEOS[0], SONIDOS[0]
    r = Resultado("directo", [Colocacion(s0, 0, 0.0), Colocacion(v, 0, 2.0)], [], 1)   # el vídeo empieza a los 2 s
    s, _ = secuencia_assembly(CLIPS, {v.ruta: info("3", "24", "1", "buena", s0.ruta)}, F25, r)
    camara, sonido = s.todas_las_pistas()
    assert camara.audio_activo is False and sonido.audio_activo is True
    i = sonido.items[0]
    assert (i.clip.nombre, i.inicio, i.entrada, i.salida) == ("080101-002.wav", 0, 50, 750)   # el WAV se acaba 2 s antes que el vídeo


def test_sin_tomas_no_hay_assembly():
    s, avisos = secuencia_assembly(CLIPS, {}, F25)
    assert s is None


def test_xml_con_assembly_y_notas(tmp_path):
    from asistente.crear_xml import xml_de_fichas
    from asistente.notas import InfoClip
    notas = {VIDEOS[0].ruta: InfoClip("3", "24", "1", SONIDOS[0].ruta, nota_parte="mala", audio="mala"),
             VIDEOS[1].ruta: InfoClip("3", "24", "2", nota_parte="buena")}
    xml, _fcpxml, _n = xml_de_fichas(VIDEOS + SONIDOS, "Faro", tmp_path, notas=notas)
    texto = xml.read_text(encoding="utf-8")
    assert "<name>Assembly</name>" in texto and "Esc 3 · Pl 24 · T 2" in texto
    assert "Mala (parte)" in texto and "Buena (parte)" in texto
