"""XML de prueba para los bins vacíos en Premiere (Fase 4).

Uso:  .venv\\Scripts\\python scripts\\xml_vacios_de_prueba.py
Crea pruebas-xml\\Vacios de prueba\\ (no va a git) con la plantilla «Ficción» y un solo clip.
Comprueba que salen TODOS los bins vacíos de la plantilla (02_SONIDO › DIRECTO, EFECTOS y
MUSICA, 03_FOTOS, 04_GRAFICOS, 05_DOCUMENTOS › GUION y PARTES, 06_PROYECTOS, 07_EXPORTS), cada
uno con su secuencia vacía «(vacío) <bin>, puedes borrarla» (nombre único).
Premiere la muestra con fin de medio 23:00:00:01: es solo cosmético (ver skill premiere-xml).
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "scripts"))

from xml_de_prueba import X264, ffmpeg, imagen, sonido  # noqa: E402

from asistente.fichas import ficha_desde_ffprobe  # noqa: E402
from asistente.montaje import construir_proyecto  # noqa: E402
from asistente.plantillas import cargar_plantillas  # noqa: E402
from asistente.rutas import buscar_herramienta  # noqa: E402
from asistente.salida import guardar_seguro  # noqa: E402
from asistente.sonda import sondear  # noqa: E402
from asistente.xmeml import escribir_xmeml  # noqa: E402

PROYECTO = RAIZ / "pruebas-xml" / "Vacios de prueba"
VIDEO = "01_BRUTOS/2026-11-10/Sony ILME-FX3/C0001.MP4"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if buscar_herramienta("ffmpeg") is None or buscar_herramienta("ffprobe") is None:
        sys.exit("Falta ffmpeg/ffprobe en tools\\ (ejecuta scripts\\preparar_herramientas.py).")
    plantilla = cargar_plantillas()["ficcion"]
    for carpeta in plantilla.carpetas_a_crear():
        (PROYECTO / carpeta).mkdir(parents=True, exist_ok=True)
    video = PROYECTO / VIDEO
    video.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg(*imagen(25, 4, "C0001 vacios"), *sonido(440, 4), *X264, "-c:a", "aac", "-ac", "2",
           "-metadata", "creation_time=2026-11-10T09:00:00Z", str(video))
    ficha = ficha_desde_ffprobe(sondear(video, buscar_herramienta("ffprobe")), video, video.stat().st_mtime)

    p = construir_proyecto([ficha], "Vacios de prueba", carpetas={video: Path(VIDEO).parent.parts},
                           bins_vacios=plantilla.bins_fijos())
    salida = PROYECTO / "XML"
    salida.mkdir(exist_ok=True)
    xml = salida / "Prueba vacios — Premiere y DaVinci.xml"
    guardar_seguro(xml, escribir_xmeml(p))
    print(f"Listo: {xml}")


if __name__ == "__main__":
    main()
