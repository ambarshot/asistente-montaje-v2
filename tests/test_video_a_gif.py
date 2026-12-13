"""Las animaciones de la portada: GIF corto y ligero a partir de una grabación."""

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from asistente.rutas import buscar_herramienta

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("video_a_gif", RAIZ / "scripts" / "video_a_gif.py")
modulo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(modulo)


def test_video_a_gif_recorta_y_pesa_poco(tmp_path):
    ffmpeg, ffprobe = buscar_herramienta("ffmpeg"), buscar_herramienta("ffprobe")
    if ffmpeg is None or ffprobe is None:
        pytest.skip("No hay ffmpeg")
    video = tmp_path / "grabacion.webm"
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=6:size=1200x800:rate=25",
                    "-c:v", "libvpx", "-b:v", "1M", str(video)], check=True)
    gif = modulo.video_a_gif(video, tmp_path / "demo.gif", inicio=1.0, duracion=3.5)
    assert gif.is_file() and gif.stat().st_size < 3 * 1024 * 1024
    datos = json.loads(subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration:stream=width",
                                       "-of", "json", str(gif)], capture_output=True, text=True).stdout)
    assert 3.0 <= float(datos["format"]["duration"]) <= 4.0
    assert datos["streams"][0]["width"] == 960


def test_video_a_gif_sin_ffmpeg_lo_dice(tmp_path, monkeypatch):
    monkeypatch.setattr(modulo, "buscar_herramienta", lambda nombre: None)
    with pytest.raises(SystemExit, match="ffmpeg"):
        modulo.video_a_gif(tmp_path / "x.webm", tmp_path / "x.gif", inicio=0, duracion=3)
