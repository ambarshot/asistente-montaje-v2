"""Trabajo «Crear XML»: lee la carpeta (sin copiar ni tocar nada) y escribe XML FCP7 y FCPXML."""

import logging
from pathlib import Path

from asistente.fcpxml import escribir_fcpxml
from asistente.fichas import FichaNoValida, ficha_desde_ffprobe
from asistente.inventario import listar_archivos, tipo_de
from asistente.montaje import construir_proyecto, incidencias_de
from asistente.rutas import buscar_herramienta
from asistente.salida import dentro_de, guardar_seguro, ruta_libre
from asistente.sonda import SondaFallida, sondear
from asistente.trabajos import ErrorParaUsuario
from asistente.xmeml import escribir_xmeml

registro = logging.getLogger(__name__)


def _relativa(ruta: Path, carpeta: Path) -> str:
    try:
        return str(ruta.relative_to(carpeta))
    except ValueError:
        return str(ruta)


def crear_xml(ctx, carpeta: Path, destino: Path) -> dict:
    carpeta, destino = Path(carpeta), Path(destino)
    if dentro_de(destino, carpeta):
        raise ErrorParaUsuario(
            "No puedo guardar el XML dentro de la carpeta del material: el original no se toca. "
            "Elige la subcarpeta concreta del material (por ejemplo, la de la tarjeta), no una tan general.",
            f"Destino: {destino}")
    ffprobe = buscar_herramienta("ffprobe")
    if ffprobe is None:
        raise ErrorParaUsuario("Falta una pieza de la app (ffprobe). Vuelve a instalarla.")

    ctx.progreso(0, None, "Buscando archivos…")
    utiles = [e for e in listar_archivos(ctx, carpeta)
              if tipo_de(e.name) != "otros" and not e.name.startswith("._")]
    # Las fotos no entran en el XML: se cuentan sin pasarlas por ffprobe (los RAW no los entiende).
    fotos = sum(1 for e in utiles if tipo_de(e.name) == "foto")
    candidatos = sorted((e for e in utiles if tipo_de(e.name) != "foto"), key=lambda e: e.path.lower())

    fichas = []
    total = len(candidatos)
    for numero, entrada in enumerate(candidatos, start=1):
        ctx.comprobar_cancelado()
        ctx.progreso(numero - 1, total, f"Leyendo {numero} de {total}")
        ruta = Path(entrada.path)
        try:
            datos = sondear(ruta, ffprobe)
            fichas.append(ficha_desde_ffprobe(datos, ruta, entrada.stat().st_mtime))
        except SondaFallida as error:
            ctx.incidencia(f"«{_relativa(ruta, carpeta)}»: {error.mensaje}")
        except (FichaNoValida, OSError) as error:
            ctx.incidencia(f"«{_relativa(ruta, carpeta)}»: {error}")
        except Exception as error:  # un archivo raro nunca tumba el trabajo
            registro.exception("Fallo inesperado leyendo %s", ruta)
            ctx.incidencia(f"«{_relativa(ruta, carpeta)}»: no he podido leerlo ({error}). Lo he saltado.")

    cuenta = {t: sum(1 for f in fichas if f.tipo == t) for t in ("video", "audio", "foto")}
    cuenta["foto"] += fotos
    if not cuenta["video"]:
        raise ErrorParaUsuario("No he encontrado vídeos en esta carpeta.",
                               f"Audio: {cuenta['audio']} · Fotos: {cuenta['foto']} · Carpeta: {carpeta}")
    for aviso in incidencias_de(fichas):
        ctx.incidencia(aviso)

    nombre = carpeta.name or "Material"
    proyecto = construir_proyecto(fichas, nombre)
    ctx.comprobar_cancelado()
    ctx.progreso(total, total, "Escribiendo los XML…")
    xml, fcpxml = escribir_xmeml(proyecto), escribir_fcpxml(proyecto)
    destino.mkdir(parents=True, exist_ok=True)
    ruta_xml = ruta_libre(destino, f"{nombre} — Premiere y DaVinci.xml")
    guardar_seguro(ruta_xml, xml)
    ruta_fcpxml = ruta_libre(destino, f"{nombre} — Final Cut y DaVinci.fcpxml")
    guardar_seguro(ruta_fcpxml, fcpxml)
    return {"xml": str(ruta_xml), "fcpxml": str(ruta_fcpxml), "carpeta": str(destino),
            "clips": cuenta["video"], "audios": cuenta["audio"], "fotos": cuenta["foto"]}
