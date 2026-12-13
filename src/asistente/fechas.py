"""Fechas de rodaje que no son de fiar.

Una grabadora (Zoom H4n, Tascam…) a la que nunca se le puso la hora graba con su fecha de fábrica
(01/01/2008 00:00 y poco). Con la regla de que lo grabado antes de las 5:00 cuenta para el día anterior,
eso acababa en una carpeta «2007-12-31». No se crea una carpeta con una fecha así: va a «Sin fecha fiable»
y se avisa. Todo en hora local (la que se ve en el reloj del PC y de la cámara).
"""

from datetime import datetime, timedelta

from asistente.idiomas import idioma_actual, t, t_en
from asistente.montaje import dia_de_rodaje

CARPETA_SIN_FECHA = "Sin fecha fiable"
AÑO_FIABLE = 2009                   # 2008 o antes: reloj sin poner (o pila gastada)
LEJOS_DE_LOS_VIDEOS = timedelta(days=60)


def fechas_dudosas(fichas) -> set:
    """Las rutas cuya fecha no es de fiar: anteriores a 2009, o un sonido a más de 60 días de cualquier vídeo
    con fecha buena del mismo lote."""
    dudosas = {f.ruta for f in fichas if f.fecha.year < AÑO_FIABLE}
    videos = [f.fecha for f in fichas if f.tipo == "video" and f.ruta not in dudosas]
    if videos:
        for f in fichas:
            if f.tipo == "audio" and f.ruta not in dudosas and \
                    min(abs(f.fecha - v) for v in videos) > LEJOS_DE_LOS_VIDEOS:
                dudosas.add(f.ruta)
    return dudosas


def carpeta_del_dia(fecha: datetime, dudosa: bool, idioma: str | None = None) -> str:
    """El nombre de la carpeta del día («2026-04-22») o «Sin fecha fiable»."""
    return t_en(idioma or idioma_actual(), "carpetas.sin-fecha") if dudosa else dia_de_rodaje(fecha).isoformat()


def aviso_fecha(archivos: list[tuple[str, datetime]], idioma_carpetas: str | None = None) -> str:
    """Un solo aviso para todos los archivos con fecha que no es de fiar (40 WAV de una Zoom = una línea)."""
    if len(archivos) == 1:
        nombre, fecha = archivos[0]
        que = t("fechas.dudosa", nombre=nombre, fecha=fecha)
    else:
        lista = ", ".join(t("comun.cita", texto=n) for n, _f in archivos[:10]) + (t("fechas.mas") if len(archivos) > 10 else "")
        que = t("fechas.dudosas", cantidad=len(archivos), ejemplo=archivos[0][1], lista=lista)
    nombre_carpeta = t_en(idioma_carpetas or idioma_actual(), "carpetas.sin-fecha")
    return t("fechas.consejo", que=que, carpeta=nombre_carpeta)


__all__ = ["AÑO_FIABLE", "CARPETA_SIN_FECHA", "aviso_fecha", "carpeta_del_dia", "fechas_dudosas"]
