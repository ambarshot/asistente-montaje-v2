"""Paso «Crear XML»: el XML «preparado», con los clips convertidos y los stringouts elegidos."""

from asistente.crear_xml import xml_de_fichas
from asistente.importar import ETIQUETA_RAPIDO
from asistente.montaje import STRINGOUTS
from asistente.pasos.base import Paso, ResultadoPaso
from asistente.salida import carpeta_xml

ETIQUETA_PREPARADO = "preparado"
AVISO_SIN_CAMBIOS = ("No hay clips convertidos: el XML «rápido para empezar» ya vale y no he creado otro "
                     "(importarlo dos veces duplicaría los clips).")


def ejecutar(ctx, entorno, ajustes: dict):
    destino = entorno.destino_xml or carpeta_xml(entorno.proyecto)
    rapido = destino / f"{entorno.nombre} — {ETIQUETA_RAPIDO} — Premiere y DaVinci.xml"
    if not entorno.sustituciones and rapido.exists():
        return ResultadoPaso(saltados=1, datos={"xml": None, "fcpxml": None, "aviso": AVISO_SIN_CAMBIOS})
    if not any(f.tipo == "video" for f in entorno.fichas):
        return ResultadoPaso(saltados=1, datos={"xml": None, "fcpxml": None,
                                                "aviso": "No hay vídeos en el proyecto: no he creado el XML."})
    ctx.comprobar_cancelado()
    ctx.progreso(0, 1, "Escribiendo el XML…")
    entorno.avance(0, 1)
    stringouts = tuple(s for s in STRINGOUTS if ajustes.get(s, True))
    xml, fcpxml, cuantos = xml_de_fichas(entorno.fichas, entorno.nombre, destino, entorno.carpetas,
                                         entorno.bins_vacios, stringouts=stringouts, etiqueta=ETIQUETA_PREPARADO,
                                         sobrescribir=True)
    entorno.avance(1, 1)
    return ResultadoPaso(hechos=1, datos={"xml": str(xml), "fcpxml": str(fcpxml), "stringouts": cuantos})


PASO_XML = Paso("xml", "Crear XML",
                "XML para Premiere, DaVinci y Final Cut con los clips preparados y los stringouts.",
                (), ejecutar)
