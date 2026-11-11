"""XML de prueba para comprobar en Premiere los bins que siguen la plantilla de carpetas.

Uso:  .venv\\Scripts\\python scripts\\xml_bins_de_prueba.py
Crea en pruebas-xml\\Corto de prueba\\ (no va a git) un proyecto pequeño con la plantilla
«Ficción (corto / largo)»: un clip en 01_BRUTOS\\día\\cámara, un WAV en 02_SONIDO\\DIRECTO\\día\\
grabadora, y el XML en su subcarpeta XML. Comprueba:
  - Bins iguales a las carpetas, también los vacíos (02_SONIDO › MUSICA, 04_GRAFICOS…).
  - El bin «Secuencias» (el último) con «Todo el material» dentro.
  - «ZZ Prueba B»: la alternativa si Premiere borra los bins vacíos (un bin con una secuencia vacía).
"""

import sys
from fractions import Fraction
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "scripts"))

from xml_de_prueba import X264, ffmpeg, imagen, sonido  # noqa: E402

from asistente.fcpxml import escribir_fcpxml  # noqa: E402
from asistente.fichas import ficha_desde_ffprobe  # noqa: E402
from asistente.montaje import Bin, Secuencia, construir_proyecto  # noqa: E402
from asistente.plantillas import cargar_plantillas  # noqa: E402
from asistente.rutas import buscar_herramienta  # noqa: E402
from asistente.salida import guardar_seguro  # noqa: E402
from asistente.sonda import sondear  # noqa: E402
from asistente.xmeml import escribir_xmeml  # noqa: E402

PROYECTO = RAIZ / "pruebas-xml" / "Corto de prueba"
VIDEO = "01_BRUTOS/2026-11-10/Sony ILME-FX3/C0001.MP4"
AUDIO = "02_SONIDO/DIRECTO/2026-11-10/ZOOM F6/ZOOM0001.WAV"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if buscar_herramienta("ffmpeg") is None or buscar_herramienta("ffprobe") is None:
        sys.exit("Falta ffmpeg/ffprobe en tools\\ (ejecuta scripts\\preparar_herramientas.py).")
    plantilla = cargar_plantillas()["ficcion"]
    for carpeta in plantilla.carpetas_a_crear():
        (PROYECTO / carpeta).mkdir(parents=True, exist_ok=True)
    video, audio = PROYECTO / VIDEO, PROYECTO / AUDIO
    video.parent.mkdir(parents=True, exist_ok=True)
    audio.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg(*imagen(25, 6, "C0001 bins"), *sonido(440, 6), *X264, "-c:a", "aac", "-ac", "2",
           "-metadata", "creation_time=2026-11-10T09:00:00Z", str(video))
    ffmpeg(*sonido(220, 6), "-ac", "2", "-c:a", "pcm_s16le", str(audio))

    fichas, carpetas = [], {}
    for ruta, relativa in ((video, VIDEO), (audio, AUDIO)):
        ficha = ficha_desde_ffprobe(sondear(ruta, buscar_herramienta("ffprobe")), ruta, ruta.stat().st_mtime)
        fichas.append(ficha)
        carpetas[ruta] = Path(relativa).parent.parts
    proyecto = construir_proyecto(fichas, "Corto de prueba", carpetas=carpetas, bins_vacios=plantilla.bins_fijos())
    proyecto.bins.append(Bin("ZZ Prueba B", [Secuencia("vacia-1", "Bin vacío (secuencia de relleno)",
                                                       Fraction(25), 1920, 1080)]))
    salida = PROYECTO / "XML"
    salida.mkdir(exist_ok=True)
    xml = salida / "Prueba bins — Premiere y DaVinci.xml"
    guardar_seguro(xml, escribir_xmeml(proyecto))
    guardar_seguro(salida / "Prueba bins — Final Cut y DaVinci.fcpxml", escribir_fcpxml(proyecto))
    print(f"Listo: {xml}")


if __name__ == "__main__":
    main()
