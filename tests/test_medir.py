"""Medir clips generados con ffmpeg (Fase 7): nítido frente a desenfocado, negro, vertical, sin audio."""

import dataclasses
import subprocess

import numpy as np
import pytest

from ayudas import Ctx
from asistente.analisis import eventos
from asistente.fichas import ficha_desde_ffprobe
from asistente.medir import NoMedible, medir, muestras_por_segundo
from asistente.rutas import buscar_herramienta
from asistente.sonda import sondear
from asistente.trabajos import Cancelado


@pytest.fixture(scope="module")
def herramientas():
    ffmpeg, ffprobe = buscar_herramienta("ffmpeg"), buscar_herramienta("ffprobe")
    if ffmpeg is None or ffprobe is None:
        pytest.skip("Sin ffmpeg")
    return ffmpeg, ffprobe


def _clip(herramientas, ruta, vf="null", audio=True, tamano="640x360", segundos=6):
    ffmpeg, ffprobe = herramientas
    args = [str(ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={tamano}:rate=25:duration={segundos}"]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={segundos}"]
    args += ["-vf", vf, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    args += ["-shortest", str(ruta)] if audio else ["-an", str(ruta)]
    subprocess.run(args, check=True)
    return ficha_desde_ffprobe(sondear(ruta, ffprobe), ruta, ruta.stat().st_mtime)


def test_desenfocado_a_mitad_se_detecta(tmp_path, herramientas):
    f = _clip(herramientas, tmp_path / "a.mp4", vf="gblur=sigma=12:enable='between(t,2,4)'")
    m = medir(Ctx(), herramientas[0], f, tmp_path / "tmp")
    assert abs(m.paso - 0.2) < 1e-6 and len(m.nitidez) in (29, 30, 31) and m.ancho == 320
    assert m.nitidez[15] < 0.3 * np.percentile(m.nitidez, 80)
    assert any(e.tipo in ("desenfoque", "borroso_barrido") and e.inicio <= 2.4 and e.fin >= 3.6 for e in eventos(m))
    assert len(m.rms_db) > 100 and float(np.median(m.rms_db)) > -30
    assert not list((tmp_path / "tmp").iterdir())


def test_negro_es_subexpuesto(tmp_path, herramientas):
    f = _clip(herramientas, tmp_path / "n.mp4", vf="lutyuv=y=0")
    assert "subexpuesto" in {e.tipo for e in eventos(medir(Ctx(), herramientas[0], f, tmp_path / "tmp"))}


def test_vertical_se_mide_de_pie_y_sin_audio(tmp_path, herramientas):
    f = _clip(herramientas, tmp_path / "v.mp4", tamano="360x640", audio=False)
    m = medir(Ctx(), herramientas[0], f, tmp_path / "tmp")
    assert m.ancho == 180 and len(m.rms_db) == 0


def test_sin_imagen_no_medible(tmp_path, herramientas):
    f = _clip(herramientas, tmp_path / "x.mp4")
    with pytest.raises(NoMedible):
        medir(Ctx(), herramientas[0], dataclasses.replace(f, ruta=tmp_path / "no-existe.mp4"), tmp_path / "tmp")
    assert not list((tmp_path / "tmp").iterdir())


def test_cancelar_sin_temporales(tmp_path, herramientas):
    f = _clip(herramientas, tmp_path / "c.mp4")
    with pytest.raises(Cancelado):
        medir(Ctx(cancelar_tras=0), herramientas[0], f, tmp_path / "tmp")
    assert not list((tmp_path / "tmp").iterdir())


def test_clips_largos_menos_muestras():
    assert muestras_por_segundo(60) == 5.0 and muestras_por_segundo(3600) == 1.0 and muestras_por_segundo(4 * 3600) == 0.5


def _wav(herramientas, ruta, izquierda, derecha):
    ffmpeg, ffprobe = herramientas
    subprocess.run([str(ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"aevalsrc={izquierda}|{derecha}:s=48000:d=4", "-c:a", "pcm_s16le", str(ruta)], check=True)
    return ficha_desde_ffprobe(sondear(ruta, ffprobe), ruta, ruta.stat().st_mtime)


@pytest.mark.parametrize("izquierda, derecha, saturado", [
    ("0.79*sin(2*PI*220*t)", "0.79*sin(2*PI*220*t)", False),     # estéreo limpio y alto: no está saturado
    ("1.6*sin(2*PI*220*t)", "0.01*sin(2*PI*220*t)", True),       # un solo canal recortado: sí
])
def test_saturacion_por_canal(tmp_path, herramientas, izquierda, derecha, saturado):
    ficha = _wav(herramientas, tmp_path / "s.wav", izquierda, derecha)
    m = medir(Ctx(), herramientas[0], ficha, tmp_path / "tmp")
    assert any(e.tipo == "saturado" for e in eventos(m)) == saturado


def test_fase_opuesta_no_es_silencio(tmp_path, herramientas):
    ficha = _wav(herramientas, tmp_path / "s.wav", "0.5*sin(2*PI*220*t)", "-0.5*sin(2*PI*220*t)")
    m = medir(Ctx(), herramientas[0], ficha, tmp_path / "tmp")
    assert not any(e.tipo == "silencio" for e in eventos(m))
