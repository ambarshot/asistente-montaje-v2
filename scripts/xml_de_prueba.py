"""Genera muestras pequeñas con ffmpeg y el XML de prueba para importarlo en Premiere y DaVinci.

Uso:  .venv\\Scripts\\python scripts\\xml_de_prueba.py
Deja todo en pruebas-xml\\ (no va a git): las muestras en «Prueba XML ñ á º» y, al lado,
el .xml (Premiere/DaVinci) y el .fcpxml (Final Cut/DaVinci).
"""

import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from asistente.fcpxml import escribir_fcpxml  # noqa: E402
from asistente.fichas import ficha_desde_ffprobe  # noqa: E402
from asistente.montaje import construir_proyecto  # noqa: E402
from asistente.prueba_xml import anadir_marcas_de_prueba  # noqa: E402
from asistente.rutas import buscar_herramienta  # noqa: E402
from asistente.salida import guardar_seguro  # noqa: E402
from asistente.sonda import sondear  # noqa: E402
from asistente.xmeml import escribir_xmeml  # noqa: E402

SALIDA = RAIZ / "pruebas-xml"
MUESTRAS = SALIDA / "Prueba XML ñ á º"
X264 = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "30", "-pix_fmt", "yuv420p"]


def ffmpeg(*args):
    subprocess.run([str(buscar_herramienta("ffmpeg")), "-v", "error", "-y", *args], check=True,
                   stdin=subprocess.DEVNULL, timeout=120)


def imagen(fps, segundos, texto):
    filtro = (f"testsrc2=size=1920x1080:rate={fps}:duration={segundos},"
              f"drawtext=text='{texto}':fontsize=96:fontcolor=white:x=60:y=60:box=1:boxcolor=black")
    return ["-f", "lavfi", "-i", filtro]


FILTRO_VERTICAL = ("testsrc2=size=1080x1920:rate=30:duration=6,"
                   "drawtext=text='IMG DE PIE':fontsize=96:fontcolor=white:x=60:y=60:box=1:boxcolor=black")


def sonido(frecuencia, segundos):
    return ["-f", "lavfi", "-i", f"sine=frequency={frecuencia}:duration={segundos}:sample_rate=48000"]


def crear_muestras():
    MUESTRAS.mkdir(parents=True, exist_ok=True)
    hora = lambda minuto: ["-metadata", f"creation_time=2026-11-10T09:{minuto:02d}:00Z"]  # noqa: E731
    ffmpeg(*imagen(25, 6, "A001 25p TC 10h"), *sonido(440, 6), *X264, "-c:a", "aac", "-ac", "2",
           "-timecode", "10:00:00:00", *hora(0), str(MUESTRAS / "A001 Sony 25p.mp4"))
    ffmpeg(*imagen("30000/1001", 6, "B001 29,97 DF"), *sonido(550, 6), *X264, "-c:a", "aac", "-ac", "2",
           "-timecode", "00:59:58;00", *hora(1), str(MUESTRAS / "B001 29,97 DF.mov"))
    # Como un iPhone grabando en vertical: la imagen se guarda tumbada (1920x1080) con una marca
    # de giro; bien interpretada se ve DE PIE (1080x1920) y con el rótulo derecho. Una sola pista
    # estéreo: la pista espacial «apac» de un iPhone real no la ve Premiere, y aquí no se puede
    # imitar (una pista AAC de 4 canales sí la vería y falsearía la prueba).
    base = SALIDA / "vertical_base.mov"
    ffmpeg("-f", "lavfi", "-i", FILTRO_VERTICAL + ",transpose=2", *sonido(660, 6), *X264,
           "-c:a", "aac", "-ac", "2", str(base))
    ffmpeg("-display_rotation", "-90", "-i", str(base), "-map", "0", "-c", "copy",
           "-metadata", "make=Apple", "-metadata", "model=iPhone de prueba", *hora(2),
           str(MUESTRAS / "IMG_0001 vertical.mov"))
    base.unlink()
    ffmpeg(*imagen(25, 4, "Plano y toma"), *sonido(330, 4), *X264, "-c:a", "aac", "-ac", "2", *hora(3),
           str(MUESTRAS / "Plano & toma 1.mp4"))
    ffmpeg(*sonido(220, 6), "-ac", "2", "-c:a", "pcm_s16le", str(MUESTRAS / "ZOOM0001.WAV"))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if buscar_herramienta("ffmpeg") is None or buscar_herramienta("ffprobe") is None:
        sys.exit("Falta ffmpeg/ffprobe en tools\\ (ejecuta scripts\\preparar_herramientas.py).")
    crear_muestras()
    fichas = []
    for ruta in sorted(MUESTRAS.iterdir()):
        fichas.append(ficha_desde_ffprobe(sondear(ruta, buscar_herramienta("ffprobe")), ruta,
                                          ruta.stat().st_mtime))
    proyecto = construir_proyecto(fichas, "Prueba XML", stringouts=())
    anadir_marcas_de_prueba(proyecto)
    xml = SALIDA / "Prueba XML — Premiere y DaVinci.xml"
    fcpxml = SALIDA / "Prueba XML — Final Cut y DaVinci.fcpxml"
    guardar_seguro(xml, escribir_xmeml(proyecto))
    guardar_seguro(fcpxml, escribir_fcpxml(proyecto))
    for f in fichas:
        print(f"{f.ruta.name}: {f.tipo} {f.ancho}x{f.alto} fps={f.fps} tc={f.tc_inicio} "
              f"audio={f.canales_audio} cámara={f.camara} vfr={f.vfr}")
    print(f"\nListo:\n  {xml}\n  {fcpxml}")


if __name__ == "__main__":
    main()
