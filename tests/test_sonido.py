"""Sacar el sonido mono de un clip con ffmpeg y calcular su huella (Fase 5)."""

import tracemalloc

import numpy as np
import pytest

from asistente.fichas import ficha_desde_ffprobe
from asistente.rutas import buscar_herramienta
from asistente.sonda import sondear
from asistente.sonido import HZ, HZ_HUELLA, SinSonido, huella, sacar_mono
from asistente.trabajos import Cancelado
from ayudas import Ctx
from sonidos import escena, guardar_clip, guardar_wav

FFMPEG, FFPROBE = buscar_herramienta("ffmpeg"), buscar_herramienta("ffprobe")
con_ffmpeg = pytest.mark.skipif(FFMPEG is None or FFPROBE is None, reason="falta ffmpeg en tools/")


def ficha_de(ruta):
    return ficha_desde_ffprobe(sondear(ruta, FFPROBE), ruta, ruta.stat().st_mtime)


@pytest.fixture
def tmp(tmp_path):
    carpeta = tmp_path / "_asistente" / "tmp"
    return carpeta


@con_ffmpeg
def test_mono_de_un_clip_estereo(tmp_path, tmp):
    clip = guardar_clip(FFMPEG, tmp_path / "A001.mp4", escena(1, 6))
    mono = sacar_mono(Ctx(), FFMPEG, ficha_de(clip), tmp)
    assert mono.dtype == np.int16 and mono.ndim == 1
    assert abs(len(mono) - 6 * HZ) < HZ // 10
    assert np.abs(mono).max() > 1000


@con_ffmpeg
def test_mono_de_4_canales_mezcla_todos(tmp_path, tmp):
    wav = guardar_wav(tmp_path / "ZOOM0001.WAV", escena(2, 5), canales=4, solo_canal=2)
    assert ficha_de(wav).pistas_audio == (4,)
    mono = sacar_mono(Ctx(), FFMPEG, ficha_de(wav), tmp)
    assert np.abs(mono).max() > 500   # el sonido solo estaba en el canal 3


@con_ffmpeg
def test_sin_pista_o_silencio_es_sin_sonido(tmp_path, tmp):
    mudo = guardar_clip(FFMPEG, tmp_path / "Dron.mp4", None, segundos=4)
    silencio = guardar_wav(tmp_path / "silencio.wav", np.zeros(5 * 48000, dtype=np.float32))
    corto = guardar_wav(tmp_path / "corto.wav", escena(3, 1.5))
    for ruta in (mudo, silencio, corto):
        with pytest.raises(SinSonido):
            sacar_mono(Ctx(), FFMPEG, ficha_de(ruta), tmp)
    assert not list(tmp.glob("*"))


@con_ffmpeg
def test_el_temporal_se_borra(tmp_path, tmp):
    clip = guardar_wav(tmp_path / "a.wav", escena(4, 4))
    sacar_mono(Ctx(), FFMPEG, ficha_de(clip), tmp)
    assert not list(tmp.glob("*"))


@con_ffmpeg
def test_cancelar_no_deja_temporal(tmp_path, tmp):
    clip = guardar_wav(tmp_path / "a.wav", escena(5, 30))
    with pytest.raises(Cancelado):
        sacar_mono(Ctx(cancelar_tras=0), FFMPEG, ficha_de(clip), tmp)
    assert not list(tmp.glob("*"))


@con_ffmpeg
def test_no_toca_el_original(tmp_path, tmp):
    from ayudas import huella_carpeta
    material = tmp_path / "Material"
    guardar_wav(material / "a.wav", escena(6, 4))
    antes = huella_carpeta(material)
    sacar_mono(Ctx(), FFMPEG, ficha_de(material / "a.wav"), tmp)
    assert huella_carpeta(material) == antes


def _a_8k(sonido):
    return (sonido[::6] * 32767).astype(np.int16)


def test_huella_forma_y_determinista():
    mono = _a_8k(escena(7, 10))
    h = huella(mono)
    assert h.dtype == np.float32 and h.ndim == 2 and h.shape[1] == 8
    assert abs(h.shape[0] - 10 * HZ_HUELLA) <= 4
    assert np.isfinite(h).all()
    assert np.array_equal(h, huella(mono))


def test_huella_no_depende_del_volumen():
    mono = _a_8k(escena(8, 10))
    bajo = (mono * 0.2).astype(np.int16)
    a, b = huella(mono), huella(bajo)
    parecido = float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum()))
    assert parecido > 0.95


def test_huella_de_sonidos_distintos_no_se_parece():
    a, b = huella(_a_8k(escena(9, 10))), huella(_a_8k(escena(10, 10)))
    parecido = float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum()))
    assert abs(parecido) < 0.2


def test_huella_de_muy_poco_sonido_esta_vacia():
    assert huella(np.zeros(10, dtype=np.int16)).shape == (0, 8)


def test_huella_de_2_horas_no_pasa_de_500_mb():
    rng = np.random.default_rng(1)
    tracemalloc.start()
    try:
        mono = np.empty(2 * 3600 * HZ, dtype=np.int16)
        for desde in range(0, len(mono), 60 * HZ):
            mono[desde:desde + 60 * HZ] = rng.integers(-8000, 8000, size=len(mono[desde:desde + 60 * HZ]))
        h = huella(mono)
        _, pico = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert h.shape[0] > 2 * 3600 * HZ_HUELLA - 10
    assert pico < 500 * 1024 * 1024
