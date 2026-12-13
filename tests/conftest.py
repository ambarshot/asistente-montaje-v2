import pytest


@pytest.fixture(autouse=True)
def datos_temporales(tmp_path, monkeypatch):
    """Los datos de usuario de la app van a una carpeta temporal en cada test."""
    carpeta = tmp_path / "datos_app"
    monkeypatch.setenv("ASISTENTE_DATOS", str(carpeta))
    monkeypatch.setenv("ASISTENTE_SALIDA", str(tmp_path / "documentos"))  # nunca los Documentos reales
    return carpeta


@pytest.fixture(autouse=True)
def idioma_de_prueba(monkeypatch):
    from asistente import idiomas

    monkeypatch.setattr(idiomas, "_idioma_sistema", lambda: "es-ES")


class _VozDePrueba:
    """Motor de voz falso para todas las pruebas: nunca se descarga ni se carga Whisper de verdad."""

    def __init__(self, nombre, gpu):
        pass

    def transcribir(self, ctx, audio, idioma="es", avance=None):
        from asistente.voz import Resultado
        return Resultado(idioma, 1.0, len(audio) / 16000, 0.0, [])

    def repasar(self, *a, **k):
        return []

    def cerrar(self):
        pass


@pytest.fixture(autouse=True)
def sin_whisper_de_verdad(monkeypatch):
    from asistente import voz
    from asistente.pasos import transcribir
    monkeypatch.setattr(transcribir, "crear_motor", _VozDePrueba)
    monkeypatch.setattr(voz, "hay_nvidia", lambda: False)
    monkeypatch.setattr(voz, "modelo_listo", lambda nombre: True)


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


_SONY_XML = """<?xml version="1.0" encoding="UTF-8"?>
<NonRealTimeMeta xmlns="urn:schemas-professionalDisc:nonRealTimeMeta:ver.2.20" lastUpdate="2026-11-10T10:00:00+01:00">
<TargetMaterial umidRef="060A2B340101010501010D4313000000"/>
<Duration value="50"/>
<LtcChangeTable tcFps="25" halfStep="false">
<LtcChange frameCount="0" value="{tc}" status="increment"/>
<LtcChange frameCount="49" value="{tc}" status="end"/>
</LtcChangeTable>
<CreationDate value="{fecha}"/>
<VideoFormat><VideoFrame videoCodec="AVC_3840_2160_HP@L51" captureFps="25p" formatFps="25p"/></VideoFormat>
<Device manufacturer="Sony" modelName="ILME-FX3" serialNo="{serie}"/>
</NonRealTimeMeta>
"""


def _clip(ffmpeg, destino, fps=25, fecha="2026-11-10T10:00:00", tono=440, extra=()):
    destino.parent.mkdir(parents=True, exist_ok=True)
    _ffmpeg(ffmpeg, "-f", "lavfi", "-i", f"testsrc=size=160x90:rate={fps}:duration=2",
            "-f", "lavfi", "-i", f"sine=frequency={tono}:duration=2:sample_rate=48000", *_X264,
            "-metadata", f"creation_time={fecha}", *extra, str(destino))


@pytest.fixture(scope="session")
def rodaje(tmp_path_factory):
    """Un rodaje «muy desordenado» de pocos KB: dos tarjetas Sony (una anidada) con el mismo
    C0001.MP4 y series distintas, dos móviles iguales, grabadora BWF, un mp4 solo sonido,
    un repetido, documentos, basura, un roto y un archivo sin extensión."""
    ffmpeg = buscar_herramienta("ffmpeg")
    if ffmpeg is None:
        pytest.skip("No hay ffmpeg para generar muestras")
    raiz = tmp_path_factory.mktemp("rodaje") / "Corto desordenado ñ"
    tarjeta_a = raiz / "Tarjeta A" / "PRIVATE" / "M4ROOT"
    _clip(ffmpeg, tarjeta_a / "CLIP" / "C0001.MP4", fecha="2026-11-10T10:00:00Z", tono=300)
    (tarjeta_a / "CLIP" / "C0001M01.XML").write_text(
        _SONY_XML.format(tc="00364203", fecha="2026-11-10T11:00:00+01:00", serie="1111111"), encoding="utf-8")
    (tarjeta_a / "MEDIAPRO.XML").write_text("<MediaProfile/>", encoding="utf-8")
    (tarjeta_a / "STATUS.BIN").write_bytes(b"\1\2\3")
    (tarjeta_a / "THMBNL").mkdir()
    (tarjeta_a / "THMBNL" / "C0001T01.JPG").write_bytes(b"\xff\xd8\xff")
    tarjeta_b = raiz / "Copias" / "varias" / "Tarjeta B" / "PRIVATE" / "M4ROOT"
    _clip(ffmpeg, tarjeta_b / "CLIP" / "C0001.MP4", fecha="2026-11-11T10:00:00Z", tono=500)
    (tarjeta_b / "CLIP" / "C0001M01.XML").write_text(
        _SONY_XML.format(tc="00000010", fecha="2026-11-11T11:00:00+01:00", serie="2222222"), encoding="utf-8")
    movil = ("-metadata", "com.apple.quicktime.make=Apple", "-metadata", "com.apple.quicktime.model=iPhone 15",
             "-movflags", "use_metadata_tags")
    _clip(ffmpeg, raiz / "Móvil Ana" / "IMG_0001.MOV", fps=30, fecha="2026-11-10T12:00:00Z", tono=600, extra=movil)
    (raiz / "Móvil Ana" / "IMG_0001.AAE").write_text("<plist/>", encoding="utf-8")
    _clip(ffmpeg, raiz / "Móvil Juan" / "IMG_0001.MOV", fps=30, fecha="2026-11-10T12:30:00Z", tono=700, extra=movil)
    (raiz / "Repetido").mkdir()
    shutil.copy2(raiz / "Móvil Ana" / "IMG_0001.MOV", raiz / "Repetido" / "copia del móvil.MOV")
    (raiz / "Sonido").mkdir()
    _ffmpeg(ffmpeg, "-f", "lavfi", "-i", "sine=duration=2:sample_rate=48000", "-c:a", "pcm_s24le",
            "-write_bext", "1", "-metadata", "encoded_by=ZOOM F6",
            "-metadata", "coding_history=A=PCM,F=48000,W=24,M=mono,T=ZOOM F6;",
            "-metadata", "origination_date=2026-11-10", "-metadata", "origination_time=10:00:00",
            str(raiz / "Sonido" / "ZOOM0001.WAV"))
    _ffmpeg(ffmpeg, "-f", "lavfi", "-i", "sine=duration=2:sample_rate=48000", "-c:a", "aac",
            "-metadata", "creation_time=2026-11-10T10:00:00Z", str(raiz / "Sonido" / "solo sonido.mp4"))
    (raiz / "parte de script.xlsx").write_bytes(b"PK\3\4 hoja falsa")
    (raiz / "Thumbs.db").write_bytes(b"x")
    (raiz / "Móvil Ana" / "._IMG_0001.MOV").write_bytes(b"x")
    (raiz / "notas").write_text("apuntes", encoding="utf-8")
    (raiz / "roto.mp4").write_bytes(b"\0" * 5000)
    return raiz


@pytest.fixture(scope="session")
def moviles_vfr(tmp_path_factory):
    """Clips de móvil con fps variable (pocos KB): «IMG_0001.MOV» tipo iPhone (30p VFR, H.264, pista
    estéreo + pista de 4 canales que hace de la espacial, timecode y marca Apple) e «IMG_0002.MOV»
    (HEVC 10 bits VFR)."""
    ffmpeg = buscar_herramienta("ffmpeg")
    if ffmpeg is None:
        pytest.skip("No hay ffmpeg para generar muestras")
    raiz = tmp_path_factory.mktemp("moviles")
    vfr = r"select='not(eq(mod(n\,7)\,3))*not(eq(mod(n\,11)\,5))'"
    movil = ["-metadata", "com.apple.quicktime.make=Apple", "-metadata", "com.apple.quicktime.model=iPhone 15",
             "-metadata", "creation_time=2026-11-10T10:00:00Z", "-movflags", "use_metadata_tags"]
    _ffmpeg(ffmpeg, "-f", "lavfi", "-i", "testsrc=size=160x90:rate=30:duration=3",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=3:sample_rate=48000",
            "-f", "lavfi", "-i", "anoisesrc=duration=3:sample_rate=48000",
            "-map", "0:v", "-map", "1:a", "-map", "2:a", "-vf", vfr, "-fps_mode", "vfr",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac:a:0", "2",
            "-filter:a:1", "pan=quad|c0=c0|c1=c0|c2=c0|c3=c0", "-timecode", "10:00:00:00", *movil,
            str(raiz / "IMG_0001.MOV"))
    _ffmpeg(ffmpeg, "-f", "lavfi", "-i", "testsrc=size=160x90:rate=30:duration=2",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2:sample_rate=48000",
            "-vf", vfr, "-fps_mode", "vfr", "-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p10le",
            "-x265-params", "log-level=error", "-tag:v", "hvc1", "-c:a", "aac", *movil, str(raiz / "IMG_0002.MOV"))
    return raiz
