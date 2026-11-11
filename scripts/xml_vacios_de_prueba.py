"""XML de prueba para los bins vacíos en Premiere (Fase 4).

Uso:  .venv\\Scripts\\python scripts\\xml_vacios_de_prueba.py
Crea pruebas-xml\\Vacios de prueba\\ (no va a git) con la plantilla «Ficción» y un solo clip.
Comprueba dos cosas:
  1. Que salen TODOS los bins vacíos de la plantilla (02_SONIDO › EFECTOS y MUSICA, 03_FOTOS,
     04_GRAFICOS, 05_DOCUMENTOS › GUION y PARTES, 06_PROYECTOS, 07_EXPORTS), cada uno con su
     secuencia «(vacío) <bin>, puedes borrarla» (nombre único).
  2. Qué secuencia de relleno dura de verdad 1 fotograma (en el bin «Pruebas de relleno»):
     - A: vacía (como ahora), con <duration>1</duration>.
     - B: con 1 fotograma de negro (generador «Slug» de FCP7).
     - C: con 1 fotograma de mate de color negro (generador «Color» de FCP7).
"""

import sys
from fractions import Fraction
import xml.etree.ElementTree as ET
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "scripts"))

from xml_de_prueba import X264, ffmpeg, imagen, sonido  # noqa: E402

from asistente.fichas import ficha_desde_ffprobe  # noqa: E402
from asistente.montaje import Bin, Secuencia, construir_proyecto  # noqa: E402
from asistente.plantillas import cargar_plantillas  # noqa: E402
from asistente.rutas import buscar_herramienta  # noqa: E402
from asistente.salida import guardar_seguro  # noqa: E402
from asistente.sonda import sondear  # noqa: E402
from asistente.xmeml import escribir_xmeml  # noqa: E402

PROYECTO = RAIZ / "pruebas-xml" / "Vacios de prueba"
VIDEO = "01_BRUTOS/2026-11-10/Sony ILME-FX3/C0001.MP4"


def _sub(padre, etiqueta, texto=None):
    e = ET.SubElement(padre, etiqueta)
    if texto is not None:
        e.text = str(texto)
    return e


def _generador(pista, id_: str, nombre: str, effectid: str, color: bool):
    g = ET.Element("generatoritem", id=id_)
    _sub(g, "name", nombre)
    _sub(g, "duration", 1)
    rate = _sub(g, "rate")
    _sub(rate, "timebase", 25)
    _sub(rate, "ntsc", "FALSE")
    for etiqueta, valor in (("start", 0), ("end", 1), ("in", 0), ("out", 1), ("enabled", "TRUE"),
                            ("anamorphic", "FALSE"), ("alphatype", "black")):
        _sub(g, etiqueta, valor)
    efecto = _sub(g, "effect")
    for etiqueta, valor in (("name", nombre), ("effectid", effectid), ("effectcategory", "Matte"),
                            ("effecttype", "generator"), ("mediatype", "video")):
        _sub(efecto, etiqueta, valor)
    if color:
        parametro = _sub(efecto, "parameter")
        _sub(parametro, "parameterid", "fillcolor")
        _sub(parametro, "name", "Color")
        valor = _sub(parametro, "value")
        for canal, n in (("alpha", 255), ("red", 0), ("green", 0), ("blue", 0)):
            _sub(valor, canal, n)
    pista.insert(0, g)   # antes de <enabled>/<locked>, como los clipitem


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
    pruebas = [Secuencia("prueba-a", "A · vacía (duration 1)", Fraction(25), 1920, 1080),
               Secuencia("prueba-b", "B · 1 fotograma de negro (Slug)", Fraction(25), 1920, 1080),
               Secuencia("prueba-c", "C · 1 fotograma de mate de color", Fraction(25), 1920, 1080)]
    p.bins.append(Bin("Pruebas de relleno", pruebas))

    raiz = ET.fromstring(escribir_xmeml(p))
    secuencias = {s.get("id"): s for s in raiz.iter("sequence")}
    _generador(secuencias["prueba-b"].find("media/video/track"), "generador-b", "Slug", "slug", color=False)
    _generador(secuencias["prueba-c"].find("media/video/track"), "generador-c", "Color", "Color", color=True)
    ET.indent(raiz, space="  ")
    datos = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n'
             + ET.tostring(raiz, encoding="unicode") + "\n").encode("utf-8")
    salida = PROYECTO / "XML"
    salida.mkdir(exist_ok=True)
    xml = salida / "Prueba vacios — Premiere y DaVinci.xml"
    guardar_seguro(xml, datos)
    print(f"Listo: {xml}")


if __name__ == "__main__":
    main()
