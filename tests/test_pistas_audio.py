"""Canales de cada pista de audio que ve el editor (Fase 5): Sony de 4 canales, MXF, grabadoras."""

from pathlib import Path

from asistente.fichas import ficha_a_dict, ficha_de_dict, ficha_desde_ffprobe
from test_fichas import MTIME, audio, datos, video

RUTA = Path("D:/Rodaje/C0001.MP4")


def test_sony_una_pista_de_4_canales():
    f = ficha_desde_ffprobe(datos(video(), audio(4, "pcm_s16be")), RUTA, MTIME)
    assert f.pistas_audio == (4,)
    assert f.canales_audio == 4


def test_mxf_cuatro_pistas_mono():
    pistas = [audio(1, "pcm_s24le", index=i) for i in range(1, 5)]
    f = ficha_desde_ffprobe(datos(video(), *pistas, formato="mxf"), Path("D:/Rodaje/A001.MXF"), MTIME)
    assert f.pistas_audio == (1, 1, 1, 1)
    assert f.canales_audio == 1


def test_iphone_sin_apac():
    f = ficha_desde_ffprobe(datos(video(), audio(2), audio(4, "apac", index=2)), RUTA, MTIME)
    assert f.pistas_audio == (2,)


def test_apac_delante_no_cuenta():
    f = ficha_desde_ffprobe(datos(video(), audio(4, "apac"), audio(2, index=2)), RUTA, MTIME)
    assert f.pistas_audio == (2,)
    assert f.canales_audio == 2


def test_wav_poly_6_canales():
    f = ficha_desde_ffprobe(datos(audio(6, "pcm_s24le", index=0), formato="wav"),
                            Path("D:/Zoom/ZOOM0001.WAV"), MTIME)
    assert f.tipo == "audio"
    assert f.pistas_audio == (6,)


def test_mudo():
    f = ficha_desde_ffprobe(datos(video()), RUTA, MTIME)
    assert f.pistas_audio == ()
    assert f.canales_audio == 0


def test_pista_sin_canales_no_cuenta():
    f = ficha_desde_ffprobe(datos(video(), audio(2), audio(0, index=2)), RUTA, MTIME)
    assert f.pistas_audio == (2,)


def test_ida_y_vuelta_a_json():
    f = ficha_desde_ffprobe(datos(video(), audio(2), audio(4, "pcm_s16be", index=2)), RUTA, MTIME)
    assert f.pistas_audio == (2, 4)
    assert ficha_de_dict(ficha_a_dict(f)) == f


def test_ficha_antigua_se_lee():
    """Proyectos de la Fase 4: la ficha guardada no trae `pistas_audio`."""
    con_sonido = ficha_a_dict(ficha_desde_ffprobe(datos(video(), audio(2)), RUTA, MTIME))
    del con_sonido["pistas_audio"]
    assert ficha_de_dict(con_sonido).pistas_audio == (2,)
    muda = ficha_a_dict(ficha_desde_ffprobe(datos(video()), RUTA, MTIME))
    del muda["pistas_audio"]
    assert ficha_de_dict(muda).pistas_audio == ()
