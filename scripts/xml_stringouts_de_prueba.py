"""XML de prueba para comprobar en Premiere los stringouts por día y por cámara (Fase 4).

Uso:  .venv\\Scripts\\python scripts\\xml_stringouts_de_prueba.py
Crea en pruebas-xml\\Boda de prueba\\ (no va a git) un proyecto pequeño con la plantilla
«Ficción»: 2 días × 3 cámaras (Sony y Canon en 25p horizontal; un móvil en 30p de pie, sin
marca de giro) y un WAV de grabadora. Comprueba:
  - «Secuencias» con «Todo el material» y los sub-bins «Por día» y «Por cámara».
  - «Por día»: Día 1 y Día 2 con las tres cámaras en orden de rodaje y su audio.
  - «Por cámara»: una por cámara, con un marcador al empezar cada día; la del móvil, vertical 30p.
  - El WAV de la grabadora no está en ninguna secuencia.
  - Los bins vacíos (02_SONIDO › MUSICA…) llevan «(vacío) <bin>, puedes borrarla» de 1 fotograma
    desde 00:00:00:00.
"""

import dataclasses
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "scripts"))

from xml_de_prueba import X264, ffmpeg, sonido  # noqa: E402

from asistente.crear_xml import xml_de_fichas  # noqa: E402
from asistente.fichas import ficha_desde_ffprobe  # noqa: E402
from asistente.montaje import dia_de_rodaje  # noqa: E402
from asistente.plantillas import cargar_plantillas  # noqa: E402
from asistente.rutas import buscar_herramienta  # noqa: E402
from asistente.sonda import sondear  # noqa: E402

PROYECTO = RAIZ / "pruebas-xml" / "Boda de prueba"
# (archivo, cámara, fps, ancho×alto, hora local de rodaje, tono)
CLIPS = [
    ("C0001.MP4", "Sony ILME-FX3", 25, "1920x1080", "2026-11-10T10:00:00", 440),
    ("MVI_0001.MP4", "Canon EOS R6", 25, "1920x1080", "2026-11-10T10:05:00", 494),
    ("IMG_0001.MOV", "Apple iPhone 15", 30, "1080x1920", "2026-11-10T10:10:00", 523),
    ("C0002.MP4", "Sony ILME-FX3", 25, "1920x1080", "2026-11-10T10:20:00", 587),
    ("MVI_0002.MP4", "Canon EOS R6", 25, "1920x1080", "2026-11-11T09:00:00", 659),
    ("C0003.MP4", "Sony ILME-FX3", 25, "1920x1080", "2026-11-11T09:10:00", 698),
    ("IMG_0002.MOV", "Apple iPhone 15", 30, "1080x1920", "2026-11-11T09:20:00", 784),
]


def _imagen(fps, tamano, texto, segundos=4):
    filtro = (f"testsrc2=size={tamano}:rate={fps}:duration={segundos},"
              f"drawtext=text='{texto}':fontsize=80:fontcolor=white:x=40:y=40:box=1:boxcolor=black")
    return ["-f", "lavfi", "-i", filtro]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if buscar_herramienta("ffmpeg") is None or buscar_herramienta("ffprobe") is None:
        sys.exit("Falta ffmpeg/ffprobe en tools\\ (ejecuta scripts\\preparar_herramientas.py).")
    ffprobe = buscar_herramienta("ffprobe")
    plantilla = cargar_plantillas()["ficcion"]
    for carpeta in plantilla.carpetas_a_crear():
        (PROYECTO / carpeta).mkdir(parents=True, exist_ok=True)

    fichas, carpetas = [], {}

    def anotar(ruta: Path, camara: str, fecha: str, clase: str):
        ficha = ficha_desde_ffprobe(sondear(ruta, ffprobe), ruta, ruta.stat().st_mtime)
        ficha = dataclasses.replace(ficha, camara=camara, fecha=datetime.fromisoformat(fecha))
        fichas.append(ficha)
        carpetas[ruta] = plantilla.carpeta_para(clase, dia_de_rodaje(ficha.fecha).isoformat(), camara, "").parts

    for nombre, camara, fps, tamano, fecha, tono in CLIPS:
        dia = fecha[:10]
        ruta = PROYECTO / plantilla.carpeta_para("video", dia, camara, "") / nombre
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg(*_imagen(fps, tamano, f"{nombre} {dia[5:]}"), *sonido(tono, 4), *X264, "-c:a", "aac", "-ac", "2",
               str(ruta))
        anotar(ruta, camara, fecha, "video")

    wav = PROYECTO / plantilla.carpeta_para("audio", "2026-11-10", "ZOOM F6", "") / "ZOOM0001.WAV"
    wav.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg(*sonido(220, 30), "-ac", "2", "-c:a", "pcm_s16le", str(wav))
    anotar(wav, "ZOOM F6", "2026-11-10T09:58:00", "audio")

    xml, _, stringouts = xml_de_fichas(fichas, "Boda de prueba", PROYECTO / "XML", carpetas,
                                       plantilla.bins_fijos(), etiqueta="prueba stringouts")
    print(f"Listo ({stringouts} stringouts): {xml}")


if __name__ == "__main__":
    main()
