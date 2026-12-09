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
    assert s.id == ID_ASSEMBLY and s.nombre == "03_Assembly"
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
    assert camara.items[0].audio_activo is False and sonido.audio_activo is True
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
    assert "<name>03_Assembly</name>" in texto and "Esc 3 · Pl 24 · T 2" in texto
    assert "Mala (parte)" in texto and "Buena (parte)" in texto


def test_toma_buena_sin_wav_conserva_el_audio_de_camara():
    """Solo se silencia la cámara de las tomas que tienen su WAV debajo; las demás suenan."""
    import xml.etree.ElementTree as ET
    from asistente.fcpxml import escribir_fcpxml
    from asistente.montaje import Proyecto
    from asistente.xmeml import escribir_xmeml
    v0, v1, s0 = VIDEOS[0], VIDEOS[1], SONIDOS[0]
    r = Resultado("directo", [Colocacion(s0, 0, 0.0), Colocacion(v0, 0, 2.0)], [], 1)
    tomas = {v0.ruta: info("3", "24", "1", "buena", s0.ruta), v1.ruta: info("3", "25", "1", "buena")}
    s, _ = secuencia_assembly(CLIPS, tomas, F25, r)
    camara = s.todas_las_pistas()[0]
    assert [i.audio_activo is not False for i in camara.items] == [False, True]
    p = Proyecto("P", [], [s])
    xml = ET.fromstring(escribir_xmeml(p))
    audio = [(c.findtext("name"), c.findtext("enabled")) for c in xml.iter("clipitem")
             if c.findtext("name", "").endswith(".MP4") and c.find("sourcetrack/mediatype") is not None
             and c.findtext("sourcetrack/mediatype") == "audio"]
    assert ("C0341.MP4", "FALSE") in audio and ("C0342.MP4", "TRUE") in audio
    fcp = ET.fromstring(escribir_fcpxml(p))
    mudos = {c.get("name") for c in fcp.iter("asset-clip") if c.find("adjust-volume") is not None}
    assert mudos == {"C0341.MP4"}


def test_avisos_del_assembly_llegan_al_informe(tmp_path):
    """«Todas las tomas son malas» y «no hay Assembly» no se pueden perder por el camino."""
    from asistente.crear_xml import xml_de_fichas
    from asistente.notas import InfoClip
    avisos: list[str] = []
    notas = {VIDEOS[0].ruta: InfoClip("3", "24", "1", nota_parte="buena"),
             VIDEOS[6].ruta: InfoClip("3", "26", "1", nota_parte="mala")}
    xml_de_fichas(VIDEOS + SONIDOS, "Faro", tmp_path, notas=notas, avisos=avisos)
    assert any("plano 26" in a and "malas" in a for a in avisos)
    avisos.clear()
    xml_de_fichas(VIDEOS, "Faro", tmp_path / "b", notas={VIDEOS[6].ruta: InfoClip("3", "26", "1", nota_parte="mala")},
                  avisos=avisos)
    assert any("03_Assembly" in a for a in avisos)


def test_imagen_buena_con_audio_malo_gana_a_dudosa_y_mala_con_aviso():
    """Tres niveles: buena > imagen buena con audio malo > (dudosa) > mala."""
    v = [f.ruta for f in VIDEOS]
    tomas = {v[0]: info("3", "30", "1", "mala"),
             v[1]: InfoToma("3", "30", "2", "mala", solo_imagen=True),
             v[2]: info("3", "30", "3", "dudosa"),
             v[3]: info("3", "31", "1", "buena"),
             v[4]: InfoToma("3", "31", "2", "mala", solo_imagen=True)}
    s, avisos = secuencia_assembly(CLIPS, tomas, F25)
    items = s.todas_las_pistas()[0].items
    assert [i.clip.nombre for i in items] == ["C0342.MP4", "C0344.MP4"]   # plano 30: la de imagen buena; 31: la buena
    aviso = items[0].marcadores[-1]
    assert aviso.nombre == "Audio malo: busca sonido de otra toma o un wild" and aviso.color == "rojo"
    assert all("Audio malo" not in m.nombre for m in items[1].marcadores)
    assert avisos == []


def test_parte_con_imagen_buena_y_audio_malo_llega_al_assembly(tmp_path):
    """La nota del parte («vídeo ✓ audio ✗» queda mala en conjunto) entra en el Assembly si no hay nada mejor;
    si tú le pones nota en Visionado, manda la tuya."""
    from asistente.crear_xml import xml_de_fichas
    from asistente.notas import InfoClip
    notas = {VIDEOS[0].ruta: InfoClip("3", "40", "1", nota_parte="mala", imagen="buena", audio="mala"),
             VIDEOS[1].ruta: InfoClip("3", "41", "1", nota_parte="mala", imagen="buena", audio="mala",
                                      nota_manual="mala")}
    avisos: list[str] = []
    xml, _f, _n = xml_de_fichas(VIDEOS + SONIDOS, "Faro", tmp_path, notas=notas, avisos=avisos)
    texto = xml.read_text(encoding="utf-8")
    assert "<name>Esc 3 · Pl 40 · T 1</name>" in texto and "Audio malo: busca sonido" in texto
    assert "<name>Esc 3 · Pl 41 · T 1</name>" not in texto and any("plano 41" in a for a in avisos)


def test_imagen_buena_audio_malo_no_cuenta_como_mala_en_ningun_sitio(tmp_path):
    """«No cuenta como mala»: entra en Selects por su análisis y el bin no la marca como «Mala»."""
    from asistente.analisis import Tramo
    from asistente.crear_xml import xml_de_fichas
    from asistente.notas import InfoClip
    v = VIDEOS[0]
    notas = {v.ruta: InfoClip("3", "40", "1", nota_parte="mala", imagen="buena", audio="mala")}
    analisis = {v.ruta: ([Tramo(0, 4, 90, [])], [])}
    xml, _f, _n = xml_de_fichas(VIDEOS, "Faro", tmp_path, notas=notas, analisis=analisis)
    texto = xml.read_text(encoding="utf-8")
    selects = texto[texto.index("<name>02_Selects</name>"):]
    selects = selects[:selects.index("</sequence>")]
    assert "C0341" in selects
    assert "Mala (parte)" not in texto and "Imagen buena, audio malo (parte)" in texto


def test_buena_con_audio_malo_lleva_el_aviso_en_el_assembly():
    v = [f.ruta for f in VIDEOS]
    tomas = {v[0]: InfoToma("3", "50", "1", "buena", audio_malo=True)}
    s, _ = secuencia_assembly(CLIPS, tomas, F25)
    assert s.todas_las_pistas()[0].items[0].marcadores[-1].nombre.startswith("Audio malo")
