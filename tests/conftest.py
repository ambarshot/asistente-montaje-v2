import pytest


@pytest.fixture(autouse=True)
def datos_temporales(tmp_path, monkeypatch):
    """Los datos de usuario de la app van a una carpeta temporal en cada test."""
    carpeta = tmp_path / "datos_app"
    monkeypatch.setenv("ASISTENTE_DATOS", str(carpeta))
    monkeypatch.setenv("ASISTENTE_SALIDA", str(tmp_path / "documentos"))  # nunca los Documentos reales
    return carpeta


# --- Muestras pequeñas generadas con ffmpeg (una vez por sesión) ---
import shutil  # noqa: E402
import subprocess  # noqa: E402

from asistente.rutas import buscar_herramienta  # noqa: E402

_BASE = ["-f", "lavfi", "-i", "testsrc=size=320x180:rate={fps}:duration=2",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=2:sample_rate=48000"]
_X264 = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2"]


def _ffmpeg(ffmpeg, *args):
    subprocess.run([str(ffmpeg), "-v", "error", "-y", *args], check=True,
                   stdin=subprocess.DEVNULL, timeout=60)


@pytest.fixture(scope="session")
def muestras(tmp_path_factory):
    """Carpeta con clips de pocos KB: 25p con TC, 29,97 DF, vertical con 2 pistas de audio,
    solo audio, foto, archivo roto y dos C0001.MP4 en tarjetas distintas (una con &, tildes y º)."""
    ffmpeg = buscar_herramienta("ffmpeg")
    if ffmpeg is None:
        pytest.skip("No hay ffmpeg para generar muestras")
    raiz = tmp_path_factory.mktemp("muestras") / "Rodaje día 1"
    raiz.mkdir()
    _ffmpeg(ffmpeg, *[a.format(fps=25) for a in _BASE], *_X264,
            "-timecode", "01:00:00:00", str(raiz / "h25.mp4"))
    _ffmpeg(ffmpeg, *[a.format(fps="30000/1001") for a in _BASE], *_X264,
            "-timecode", "00:59:59;00", str(raiz / "n2997.mov"))
    temporal = raiz.parent / "vertical_base.mov"
    _ffmpeg(ffmpeg, *[a.format(fps=30) for a in _BASE],
            "-f", "lavfi", "-i", "anoisesrc=duration=2:sample_rate=48000",
            "-map", "0:v", "-map", "1:a", "-map", "2:a", *_X264[:-2], "-ac:a:0", "2",
            "-filter:a:1", "pan=quad|c0=c0|c1=c0|c2=c0|c3=c0", str(temporal))
    _ffmpeg(ffmpeg, "-display_rotation", "-90", "-i", str(temporal), "-map", "0", "-c", "copy",
            str(raiz / "vertical.mov"))
    temporal.unlink()
    _ffmpeg(ffmpeg, "-f", "lavfi", "-i", "sine=frequency=220:duration=2:sample_rate=48000",
            "-c:a", "pcm_s16le", str(raiz / "solo_audio.wav"))
    _ffmpeg(ffmpeg, "-f", "lavfi", "-i", "testsrc=size=320x180:rate=1", "-frames:v", "1",
            str(raiz / "foto.jpg"))
    (raiz / "roto.mp4").write_bytes(b"\0" * 5000)
    for tarjeta in ("Tarjeta Año 2º & cía", "Tarjeta B"):
        (raiz / tarjeta).mkdir()
        shutil.copy2(raiz / "h25.mp4", raiz / tarjeta / "C0001.MP4")
    return raiz
