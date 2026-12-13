"""Paso «Crear XML»: el XML «preparado», con los clips convertidos, los stringouts elegidos y, si los
pasos de sonido han hecho algo, la secuencia sincronizada y los marcadores de beat."""

from asistente.idiomas import t, t_en
from asistente.crear_xml import nombre_archivo_xml, xml_de_fichas
from asistente.importar import ETIQUETA_RAPIDO
from asistente.montaje import STRINGOUTS
from asistente.notas import info_parte
from asistente.pasos.base import Paso, ResultadoPaso
from asistente.proyecto import idioma_carpetas, idioma_del_proyecto
from asistente.salida import carpeta_xml
from asistente.sincronizado import nombre_de_la_secuencia

ETIQUETA_PREPARADO = "crear_xml.preparado"
AVISO_SIN_CAMBIOS = ("pasos.xml.sin-cambios")


def ejecutar(ctx, entorno, ajustes: dict):
    destino = entorno.destino_xml or carpeta_xml(entorno.proyecto)
    idioma = idioma_carpetas(entorno.con) if entorno.con is not None else idioma_del_proyecto(entorno.proyecto)
    base = f"{entorno.nombre} — {t_en(idioma, ETIQUETA_RAPIDO)}"
    rapido = destino / nombre_archivo_xml(base, idioma, "fcp7")
    sincronia = entorno.resultado_sincronia
    if sincronia is not None and nombre_de_la_secuencia(sincronia) is None:
        sincronia = None
    notas = info_parte(entorno.con, entorno.proyecto) if entorno.con is not None else {}
    for original, nueva in entorno.sustituciones.items():     # el convertido lleva la nota de su original
        if original in notas:
            notas[nueva.ruta] = notas[original]
    if (not entorno.sustituciones and sincronia is None and not entorno.beats and not entorno.analisis
            and not notas and rapido.exists()):
        return ResultadoPaso(saltados=1, datos={"xml": None, "fcpxml": None, "aviso": t(AVISO_SIN_CAMBIOS)})
    if not any(f.tipo == "video" for f in entorno.fichas):
        return ResultadoPaso(saltados=1, datos={"xml": None, "fcpxml": None,
                                                "aviso": t("importar.sin-videos")})
    ctx.comprobar_cancelado()
    ctx.progreso(0, 1, t("pasos.xml.escribiendo"))
    entorno.avance(0, 1)
    stringouts = tuple(s for s in STRINGOUTS if ajustes.get(s, True))
    avisos: list[str] = []
    xml, fcpxml, cuantos = xml_de_fichas(entorno.fichas, entorno.nombre, destino, entorno.carpetas,
                                         entorno.bins_vacios, stringouts=stringouts,
                                         etiqueta=t_en(idioma, ETIQUETA_PREPARADO), idioma_archivo=idioma,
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


PASO_XML = Paso("xml", "pasos.xml.nombre",
                "pasos.xml.descripcion",
                (), ejecutar)
