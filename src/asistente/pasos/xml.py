"""Paso «Crear XML»: el XML «preparado», con los clips convertidos, los stringouts elegidos y, si los
pasos de sonido han hecho algo, la secuencia sincronizada y los marcadores de beat."""

from asistente.crear_xml import xml_de_fichas
from asistente.importar import ETIQUETA_RAPIDO
from asistente.montaje import STRINGOUTS
from asistente.notas import info_parte
from asistente.pasos.base import Paso, ResultadoPaso
from asistente.salida import carpeta_xml
from asistente.sincronizado import nombre_de_la_secuencia

ETIQUETA_PREPARADO = "preparado"
AVISO_SIN_CAMBIOS = ("No hay clips convertidos, ni sincronizados, ni beats: el XML «rápido para empezar» ya vale "
                     "y no he creado otro (importarlo dos veces duplicaría los clips).")


def ejecutar(ctx, entorno, ajustes: dict):
    destino = entorno.destino_xml or carpeta_xml(entorno.proyecto)
    rapido = destino / f"{entorno.nombre} — {ETIQUETA_RAPIDO} — Premiere y DaVinci.xml"
    sincronia = entorno.resultado_sincronia
    if sincronia is not None and nombre_de_la_secuencia(sincronia) is None:
        sincronia = None
    notas = info_parte(entorno.con, entorno.proyecto) if entorno.con is not None else {}
    for original, nueva in entorno.sustituciones.items():     # el convertido lleva la nota de su original
        if original in notas:
            notas[nueva.ruta] = notas[original]
    if (not entorno.sustituciones and sincronia is None and not entorno.beats and not entorno.analisis
            and not notas and rapido.exists()):
        return ResultadoPaso(saltados=1, datos={"xml": None, "fcpxml": None, "aviso": AVISO_SIN_CAMBIOS})
    if not any(f.tipo == "video" for f in entorno.fichas):
        return ResultadoPaso(saltados=1, datos={"xml": None, "fcpxml": None,
                                                "aviso": "No hay vídeos en el proyecto: no he creado el XML."})
    ctx.comprobar_cancelado()
    ctx.progreso(0, 1, "Escribiendo el XML…")
    entorno.avance(0, 1)
    stringouts = tuple(s for s in STRINGOUTS if ajustes.get(s, True))
    avisos: list[str] = []
    xml, fcpxml, cuantos = xml_de_fichas(entorno.fichas, entorno.nombre, destino, entorno.carpetas,
                                         entorno.bins_vacios, stringouts=stringouts, etiqueta=ETIQUETA_PREPARADO,
                                         sobrescribir=True, sincronia=sincronia, beats=entorno.beats,
                                         compactar=entorno.compactar, cancion=entorno.cancion,
                                         analisis=entorno.analisis, nota_minima=entorno.nota_minima, notas=notas,
                                         avisos=avisos)
    for aviso in avisos:
        ctx.incidencia(aviso)
    entorno.avance(1, 1)
    return ResultadoPaso(hechos=1, datos={"xml": str(xml), "fcpxml": str(fcpxml), "stringouts": cuantos,
                                          "secuencia": nombre_de_la_secuencia(sincronia) if sincronia else None,
                                          "avisos": avisos})


PASO_XML = Paso("xml", "Crear XML",
                "XML para Premiere, DaVinci y Final Cut con los clips preparados y los stringouts.",
                (), ejecutar)
