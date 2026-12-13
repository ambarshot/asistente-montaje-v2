"""Trabajo «Crear XML»: lee la carpeta (sin copiar ni tocar nada) y escribe XML FCP7 y FCPXML."""

import logging
from collections import Counter
from pathlib import Path

from asistente.idiomas import con_idioma, idioma_actual, t, t_en
from asistente.fcpxml import escribir_fcpxml
from asistente.fichas import FichaNoValida, ficha_desde_ffprobe
from asistente.inventario import listar_archivos, tipo_de
from asistente.montaje import STRINGOUTS, Bin, Clip, Formato, construir_proyecto, incidencias_de
from asistente.ritmo import marcadores
from asistente.rutas import buscar_herramienta
from asistente.assembly import InfoToma, secuencia_assembly
from asistente.camaras import ajustar_derivados
from asistente.fechas import aviso_fecha, fechas_dudosas
from asistente.notas import marcar_nota
from asistente.selects import NOTA_MINIMA, marcar_avisos, secuencia_selects
from asistente.salida import dentro_de, guardar_seguro, ruta_libre
from asistente.sincronizado import secuencias_sincronizadas
from asistente.sonda import SondaFallida, sondear
from asistente.trabajos import ErrorParaUsuario
from asistente.xmeml import escribir_xmeml

registro = logging.getLogger(__name__)


def _relativa(ruta: Path, carpeta: Path) -> str:
    try:
        return str(ruta.relative_to(carpeta))
    except ValueError:
        return str(ruta)


def _aviso_de_otros(otros: list) -> str:
    """Una sola línea con lo que no entra en el XML, agrupado por tipo: nada se salta en silencio."""
    cuenta = Counter(Path(e.name).suffix.lower() or t("crear_xml.sin-extension") for e in otros)
    detalle = ", ".join(f"{ext} ({n})" for ext, n in sorted(cuenta.items(), key=lambda par: (-par[1], par[0])))
    if len(otros) == 1:
        return t("crear_xml.no-es-medio", detalle=detalle)
    return t("crear_xml.no-son-medios", valor=len(otros), detalle=detalle)


def nombre_archivo_xml(base: str, idioma: str, formato: str) -> str:
    return t_en(idioma, f"crear_xml.archivo-{formato}", base=base)


def xml_de_fichas(*args, idioma_archivo: str | None = None, **kwargs) -> tuple[Path, Path, int]:
    """Bins, secuencias y marcadores en el idioma del proyecto (`idioma_archivo`), no en el de la app:
    un proyecto creado en español sigue en español aunque la app esté en inglés."""
    with con_idioma(idioma_archivo):
        return _xml_de_fichas(*args, idioma_archivo=idioma_archivo, **kwargs)


def _xml_de_fichas(fichas: list, nombre: str, destino: Path, carpetas: dict | None = None,
                  bins_vacios=(), stringouts=STRINGOUTS, etiqueta: str | None = None,
                  sobrescribir: bool = False, sincronia=None, beats=None, compactar: bool = False,
                  cancion: Path | None = None, analisis: dict | None = None,
                  nota_minima: int = NOTA_MINIMA, notas: dict | None = None,
                  avisos: list | None = None, idioma_archivo: str | None = None) -> tuple[Path, Path, int]:
    """Escribe el XML FCP7 y el FCPXML en `destino` (no sobrescribe: añade « (2)»; con `sobrescribir`,
    reescribe el suyo, p. ej. el «preparado», para que no se acumulen copias que duplicarían clips).
    Con `carpetas` (ruta → partes), los bins siguen las carpetas del proyecto. `etiqueta` va en el
    nombre del archivo («rápido para empezar», «preparado»). Devuelve también cuántos stringouts hay.
    `sincronia` (el `Resultado` del paso de sonido) añade la secuencia sincronizada y «Sin sincronizar»;
    `beats` [(segundo, ¿primer tiempo?)] van como marcadores en esa secuencia y en el clip de `cancion`."""
    proyecto = construir_proyecto(fichas, nombre, carpetas=carpetas, bins_vacios=bins_vacios,
                                  stringouts=stringouts)
    cuantos = sum(1 for s in proyecto.secuencias if len(s.carpeta) > 1)    # Por día y Por cámara
    if proyecto.secuencias and (sincronia is not None or beats):
        todo = proyecto.secuencias[0]
        clips = _clips_por_ruta(proyecto.bins)
        marcas = marcadores(beats or [], todo.fps)
        proyecto.secuencias += secuencias_sincronizadas(clips, sincronia, Formato(todo.ancho, todo.alto, todo.fps),
                                                        beats=marcas, compactar=compactar)
        if cancion in clips and marcas:
            clips[cancion].marcadores = clips[cancion].marcadores + marcadores(beats, todo.fps)
    if proyecto.secuencias and (analisis or notas):
        todo = proyecto.secuencias[0]
        formato = Formato(todo.ancho, todo.alto, todo.fps)
        clips = _clips_por_ruta(proyecto.bins)
        notas = notas or {}
        manuales = {r: i.nota_para_montar for r, i in notas.items() if i.nota_para_montar in ("buena", "mala")}
        for ruta, (_tramos, evs) in (analisis or {}).items():
            if ruta in clips:
                marcar_avisos(clips[ruta], evs, todo.fps)
        for ruta, info in notas.items():
            if ruta in clips:
                marcar_nota(clips[ruta], info)
        if analisis:
            selects = secuencia_selects(list(clips.values()), {r: t for r, (t, _e) in analisis.items()}, formato,
                                        nota_minima, notas_manuales=manuales,
                                        del_parte={r for r, i in notas.items() if not i.nota_manual},
                                        sincronia=sincronia)
            if selects is not None:
                proyecto.secuencias.append(selects)
        tomas = {r: InfoToma(i.escena, i.plano, i.toma, i.nota, i.sonido, solo_imagen=i.solo_imagen,
                             audio_malo=not i.nota_manual and i.audio == "mala")
                 for r, i in notas.items()}
        assembly, de_assembly = secuencia_assembly(clips, tomas, formato, sincronia)
        if assembly is not None:
            proyecto.secuencias.append(assembly)
        elif any(t.escena or t.plano for t in tomas.values()):
            de_assembly.append(t("crear_xml.sin-tomas"))
        if avisos is not None:
            avisos += de_assembly
    # En el orden del montaje: 00_Stringouts (con sus sub-bins) y luego 01, 02, 03… 99 por su número.
    proyecto.secuencias.sort(key=lambda s: (0, "") if s.carpeta else (1, s.nombre.lower()))
    xml, fcpxml = escribir_xmeml(proyecto), escribir_fcpxml(proyecto)
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    base = f"{nombre} — {etiqueta}" if etiqueta else nombre
    def ruta(nombre_archivo):
        return destino / nombre_archivo if sobrescribir else ruta_libre(destino, nombre_archivo)

    idioma_archivo = idioma_archivo or idioma_actual()
    ruta_xml = ruta(nombre_archivo_xml(base, idioma_archivo, "fcp7"))
    guardar_seguro(ruta_xml, xml)
    ruta_fcpxml = ruta(nombre_archivo_xml(base, idioma_archivo, "fcpxml"))
    guardar_seguro(ruta_fcpxml, fcpxml)
    return ruta_xml, ruta_fcpxml, cuantos


def _clips_por_ruta(bins) -> dict:
    clips = {}
    for elemento in bins:
        if isinstance(elemento, Bin):
            clips.update(_clips_por_ruta(elemento.hijos))
        elif isinstance(elemento, Clip):    # en un bin vacío hay una secuencia de relleno, no clips
            clips[elemento.ficha.ruta] = elemento
    return clips


def crear_xml(ctx, carpeta: Path, destino: Path) -> dict:
    carpeta, destino = Path(carpeta), Path(destino)
    if dentro_de(destino, carpeta):
        raise ErrorParaUsuario(
            t("crear_xml.destino-en-original"),
            t("crear_xml.destino", destino=destino))
    ffprobe = buscar_herramienta("ffprobe")
    if ffprobe is None:
        raise ErrorParaUsuario(t("servidor.falta-ffprobe"))

    ctx.progreso(0, None, t("crear_xml.buscando"))
    todos = listar_archivos(ctx, carpeta)
    utiles = [e for e in todos if tipo_de(e.name) != "otros" and not e.name.startswith("._")]
    otros = [e for e in todos if tipo_de(e.name) == "otros" or e.name.startswith("._")]
    # Las fotos no entran en el XML: se cuentan sin pasarlas por ffprobe (los RAW no los entiende).
    fotos = sum(1 for e in utiles if tipo_de(e.name) == "foto")
    candidatos = sorted((e for e in utiles if tipo_de(e.name) != "foto"), key=lambda e: e.path.lower())

    fichas = []
    total = len(candidatos)
    for numero, entrada in enumerate(candidatos, start=1):
        ctx.comprobar_cancelado()
        ctx.progreso(numero - 1, total, t("crear_xml.leyendo", numero=numero, total=total))
        ruta = Path(entrada.path)
        try:
            datos = sondear(ruta, ffprobe)
            fichas.append(ficha_desde_ffprobe(datos, ruta, entrada.stat().st_mtime))
        except SondaFallida as error:
            ctx.incidencia(f"{t('comun.cita', texto=_relativa(ruta, carpeta))}: {error.mensaje}")
        except (FichaNoValida, OSError) as error:
            ctx.incidencia(f"{t('comun.cita', texto=_relativa(ruta, carpeta))}: {error}")
        except Exception as error:  # un archivo raro nunca tumba el trabajo
            registro.exception("Fallo inesperado leyendo %s", ruta)
            ctx.incidencia(t("crear_xml.lectura-fallida", valor=_relativa(ruta, carpeta), error=error))

    fichas, de_derivados = ajustar_derivados(fichas)     # C0363_stabilized.mp4 con la cámara de C0363
    for aviso in de_derivados:
        ctx.incidencia(aviso)
    dudosas = fechas_dudosas(fichas)
    if dudosas:
        ctx.incidencia(aviso_fecha([(_relativa(f.ruta, carpeta), f.fecha) for f in
                                    sorted(fichas, key=lambda f: str(f.ruta).lower()) if f.ruta in dudosas]))
    cuenta = {t: sum(1 for f in fichas if f.tipo == t) for t in ("video", "audio", "foto")}
    cuenta["foto"] += fotos
    if not cuenta["video"]:
        raise ErrorParaUsuario(t("crear_xml.sin-videos"),
                               t("crear_xml.resumen-sin-videos", valor=cuenta['audio'], valor2=cuenta['foto'], carpeta=carpeta))
    for aviso in incidencias_de(fichas):
        ctx.incidencia(aviso)
    if otros:
        ctx.incidencia(_aviso_de_otros(otros))

    ctx.comprobar_cancelado()
    ctx.progreso(total, total, t("importar.escribiendo-xml"))
    ruta_xml, ruta_fcpxml, stringouts = xml_de_fichas(fichas, carpeta.name or "Material", destino)
    return {"xml": str(ruta_xml), "fcpxml": str(ruta_fcpxml), "carpeta": str(destino), "stringouts": stringouts,
            "clips": cuenta["video"], "audios": cuenta["audio"], "fotos": cuenta["foto"],
            "otros": len(otros)}
