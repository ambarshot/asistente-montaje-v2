from fractions import Fraction

from asistente.montaje import STRINGOUTS, Formato, construir_proyecto

from test_montaje import ficha

FX3, IPHONE = "Sony ILME-FX3", "Apple iPhone 16"


def _rodaje():
    return [
        ficha("C0001.MP4", "2026-11-10 10:00"),
        ficha("IMG_1.MOV", "2026-11-10 11:00", camara=IPHONE, ancho=1920, alto=1080),
        ficha("C0002.MP4", "2026-11-10 12:00"),
        ficha("C0003.MP4", "2026-11-11 09:00"),
        ficha("IMG_2.MOV", "2026-11-11 10:00", camara=IPHONE, ancho=1920, alto=1080),
        ficha("ZOOM0001.WAV", "2026-11-10 10:05", camara="ZOOM F3", tipo="audio"),
    ]


def _por(p, carpeta):
    return [s for s in p.secuencias if s.carpeta == ("00_Stringouts", carpeta)]


def _clips(s):
    return [i.clip.nombre for i in s.items]


def test_stringouts_por_defecto():
    assert STRINGOUTS == ("dia", "camara")


def test_un_stringout_por_dia_con_todas_las_camaras():
    p = construir_proyecto(_rodaje(), "Boda")
    assert p.secuencias[0].nombre == "Todo el material" and p.secuencias[0].carpeta == ("00_Stringouts",)
    dias = _por(p, "Por día")
    assert [s.nombre for s in dias] == ["Día 1 — 10 nov 2026", "Día 2 — 11 nov 2026"]
    assert [s.id for s in dias] == ["secuencia-dia-1", "secuencia-dia-2"]
    assert _clips(dias[0]) == ["C0001.MP4", "IMG_1.MOV", "C0002.MP4"]
    assert _clips(dias[1]) == ["C0003.MP4", "IMG_2.MOV"]


def test_stringout_seguido_sin_huecos():
    dia = _por(construir_proyecto(_rodaje(), "Boda"), "Por día")[0]
    fin = 0
    for item in dia.items:
        assert item.inicio == fin
        fin = item.inicio + item.salida - item.entrada


def test_stringout_usa_el_mismo_clip_con_su_audio_de_camara():
    p = construir_proyecto(_rodaje(), "Boda")
    todo = {i.clip.nombre: i.clip for i in p.secuencias[0].items}
    for s in p.secuencias[1:]:
        for item in s.items:
            assert item.clip is todo[item.clip.nombre]   # mismo clip: su audio enlazado va con él
            assert item.clip.ficha.canales_audio == 2


def test_un_stringout_por_camara_con_marcador_de_dia():
    p = construir_proyecto(_rodaje(), "Boda")
    camaras = _por(p, "Por cámara")
    assert [s.nombre for s in camaras] == [IPHONE, FX3]
    assert [s.id for s in camaras] == ["secuencia-camara-1", "secuencia-camara-2"]
    sony = camaras[1]
    assert _clips(sony) == ["C0001.MP4", "C0002.MP4", "C0003.MP4"]
    assert [(m.nombre, m.entrada) for m in sony.marcadores] == [
        ("Día 1 — 10 nov 2026", 0), ("Día 2 — 11 nov 2026", sony.items[2].inicio)]


def test_por_camara_sin_marcadores_si_hay_un_solo_dia():
    fichas = [ficha("C0001.MP4", "2026-11-10 10:00"),
              ficha("IMG_1.MOV", "2026-11-10 11:00", camara=IPHONE)]
    camaras = _por(construir_proyecto(fichas, "Reel"), "Por cámara")
    assert len(camaras) == 2 and all(not s.marcadores for s in camaras)


def test_un_solo_dia_no_crea_por_dia():
    fichas = [ficha("C0001.MP4", "2026-11-10 10:00"),
              ficha("IMG_1.MOV", "2026-11-10 11:00", camara=IPHONE)]
    assert _por(construir_proyecto(fichas, "Reel"), "Por día") == []


def test_una_sola_camara_no_crea_por_camara():
    fichas = [ficha("C0001.MP4", "2026-11-10 10:00"), ficha("C0002.MP4", "2026-11-11 10:00")]
    p = construir_proyecto(fichas, "Corto")
    assert _por(p, "Por cámara") == []
    assert len(_por(p, "Por día")) == 2


def test_audio_suelto_no_entra():
    p = construir_proyecto(_rodaje(), "Boda")
    for s in p.secuencias:
        assert "ZOOM0001.WAV" not in _clips(s)
    assert "ZOOM F3" not in [s.nombre for s in p.secuencias]


def test_formato_mayoritario_por_secuencia():
    fichas = [ficha("C0001.MP4", "2026-11-10 10:00"),
              ficha("C0002.MP4", "2026-11-10 10:30"),
              ficha("IMG_1.MOV", "2026-11-10 11:00", camara=IPHONE, ancho=1080, alto=1920,
                    fps=Fraction(30000, 1001))]
    p = construir_proyecto(fichas, "Reel")
    movil = next(s for s in p.secuencias if s.nombre == IPHONE)
    assert (movil.ancho, movil.alto, movil.fps) == (1080, 1920, Fraction(30000, 1001))
    sony = next(s for s in p.secuencias if s.nombre == FX3)
    assert (sony.ancho, sony.alto) == (3840, 2160)


def test_formato_del_perfil_manda_en_todas():
    formato = Formato(1920, 1080, Fraction(25))
    p = construir_proyecto(_rodaje(), "Boda", formato=formato)
    assert all((s.ancho, s.alto, s.fps) == (1920, 1080, Fraction(25)) for s in p.secuencias)


def test_clip_de_duracion_cero_no_entra():
    fichas = _rodaje() + [ficha("ROTO.MP4", "2026-11-10 13:00", segundos=0)]
    for s in construir_proyecto(fichas, "Boda").secuencias:
        assert "ROTO.MP4" not in _clips(s)
        assert all(i.salida > i.entrada for i in s.items)


def test_camara_sin_clips_validos_no_crea_secuencia_vacia():
    fichas = _rodaje() + [ficha("GX1.MP4", "2026-11-10 13:00", camara="GoPro", segundos=0)]
    assert "GoPro" not in [s.nombre for s in construir_proyecto(fichas, "Boda").secuencias]


def test_madrugada_cuenta_como_dia_anterior():
    fichas = [ficha("C0001.MP4", "2026-11-10 22:00"), ficha("C0002.MP4", "2026-11-11 03:00"),
              ficha("C0003.MP4", "2026-11-11 10:00")]
    dias = _por(construir_proyecto(fichas, "Boda"), "Por día")
    assert _clips(dias[0]) == ["C0001.MP4", "C0002.MP4"]


def test_sin_stringouts_igual_que_fase_3():
    p = construir_proyecto(_rodaje(), "Boda", stringouts=())
    assert [s.nombre for s in p.secuencias] == ["Todo el material"]


def test_solo_por_camara():
    p = construir_proyecto(_rodaje(), "Boda", stringouts=("camara",))
    assert {s.carpeta for s in p.secuencias[1:]} == {("00_Stringouts", "Por cámara")}
