"""Genera XML numerados, de menos a más, para encontrar qué parte rechaza Premiere.

Uso:  .venv\\Scripts\\python scripts\\xml_diagnostico.py [carpeta de salida]
Por defecto escribe en C:\\prueba. Usa las muestras de pruebas-xml\\ (créalas antes con
scripts\\xml_de_prueba.py). Cada XML añade UNA cosa al anterior.
"""

import sys
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from asistente.fichas import ficha_desde_ffprobe  # noqa: E402
from asistente.montaje import Clip, Item, Marcador, Secuencia, construir_proyecto  # noqa: E402
from asistente.prueba_xml import anadir_marcas_de_prueba  # noqa: E402
from asistente.rutas import buscar_herramienta  # noqa: E402
from asistente.sonda import sondear  # noqa: E402
from asistente.tiempo import fotogramas_completos  # noqa: E402
from asistente.xmeml import _Escritor, _sub, escribir_xmeml  # noqa: E402

# Estos XML ya van con la forma que exporta Premiere (uuid, pistas enabled/locked, audio en
# dos pistas, solo pproColor). El XML antiguo que Premiere 26.3 rechazó NO se regenera aquí.

MUESTRAS = RAIZ / "pruebas-xml" / "Prueba XML ñ á º"
CABECERA = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n'


def ficha(nombre):
    ruta = MUESTRAS / nombre
    return ficha_desde_ffprobe(sondear(ruta, buscar_herramienta("ffprobe")), ruta, ruta.stat().st_mtime)


def a_bytes(raiz) -> bytes:
    ET.indent(raiz, space="  ")
    return (CABECERA + ET.tostring(raiz, encoding="unicode") + "\n").encode("utf-8")


def clip_del(p) -> Clip:
    return p.bins[0].hijos[0].hijos[0]


def base():
    """Proyecto con un solo clip (A001) en sus bins y la secuencia «Todo el material»."""
    return construir_proyecto([ficha("A001 Sony 25p.mp4")], "Diagnostico", stringouts=())


def con_vertical(p):
    v = Secuencia("secuencia-2", "Prueba vertical 2160x3840 30p", Fraction(30), 2160, 3840)
    clip = clip_del(p)
    v.items.append(Item(clip, 0, 0, fotogramas_completos(clip.ficha.duracion, Fraction(30))))
    p.secuencias.append(v)
    return p


def con_subclip(p):
    clip = clip_del(p)
    p.bins[0].hijos[0].hijos.append(Clip("clip-sub", clip.ficha, "A001 (subclip 3 s desde el segundo 2)",
                                         subclip=(50, 125)))
    return p


def con_marcadores(p):
    clip = clip_del(p)
    clip.marcadores += [
        Marcador("1 Verde (sin color)", "", 25),
        Marcador("2 Rojo", "", 50, color="rojo"),
        Marcador("3 Azul (dura 1 s)", "", 75, 100, color="azul"),
    ]
    vertical = p.secuencias[1]
    vertical.items[0].marcadores.append(Marcador("Marcador en el clip de la linea de tiempo", "", 10))
    vertical.marcadores += [Marcador("Marcador de secuencia 1", "", 15),
                            Marcador("Marcador de secuencia 2", "", 60)]
    return p


def xml_1_un_clip() -> bytes:
    """Un clip maestro en la raíz del proyecto: sin bins, sin secuencia."""
    p = base()
    e = _Escritor(p)
    raiz = ET.Element("xmeml", version="4")
    proyecto = _sub(raiz, "project")
    _sub(proyecto, "name", "Diagnostico")
    e._clip(_sub(proyecto, "children"), clip_del(p))
    return a_bytes(raiz)


def xml_2_bins() -> bytes:
    p = base()
    p.secuencias.clear()
    return escribir_xmeml(p)


def xml_a_solo_secuencia() -> bytes:
    """Como exporta Premiere: <sequence> directamente bajo <xmeml>, sin proyecto ni clip maestro."""
    p = base()
    e = _Escritor(p)
    raiz = ET.Element("xmeml", version="4")
    e._secuencia(raiz, p.secuencias[0])
    return a_bytes(raiz)


def xml_b_clip_sin_proyecto() -> bytes:
    """El clip maestro directamente bajo <xmeml>, sin <project>."""
    p = base()
    raiz = ET.Element("xmeml", version="4")
    _Escritor(p)._clip(raiz, clip_del(p))
    return a_bytes(raiz)


def xml_7_completo() -> bytes:
    fichas = [ficha(r.name) for r in sorted(MUESTRAS.iterdir())]
    p = construir_proyecto(fichas, "Prueba XML", stringouts=())
    anadir_marcas_de_prueba(p)
    return escribir_xmeml(p)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    salida = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("C:/prueba")
    if not MUESTRAS.is_dir():
        sys.exit("Faltan las muestras: ejecuta antes scripts\\xml_de_prueba.py")
    salida.mkdir(parents=True, exist_ok=True)
    archivos = {
        "1-un-clip.xml": xml_1_un_clip(),
        "2-bins.xml": xml_2_bins(),
        "3-secuencia.xml": escribir_xmeml(base()),
        "4-vertical.xml": escribir_xmeml(con_vertical(base())),
        "5-subclip.xml": escribir_xmeml(con_subclip(con_vertical(base()))),
        "6-marcadores.xml": escribir_xmeml(con_marcadores(con_subclip(con_vertical(base())))),
        "7-completo.xml": xml_7_completo(),
        "A-solo-secuencia.xml": xml_a_solo_secuencia(),
        "B-clip-sin-proyecto.xml": xml_b_clip_sin_proyecto(),
    }
    for nombre, datos in archivos.items():
        ET.fromstring(datos)  # debe ser XML válido
        (salida / nombre).write_bytes(datos)
        print(f"{nombre}: {len(datos)} bytes")
    print(f"\nListo en {salida}")


if __name__ == "__main__":
    main()
