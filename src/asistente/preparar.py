"""Trabajo «Preparar»: los clips del proyecto pasan por los pasos encendidos y sale un informe.

Una sola preparación a la vez por proyecto. Lo elegido (pasos encendidos y ajustes) se guarda en el
proyecto para la próxima vez.
"""

import threading
from pathlib import Path

from asistente import bd, cancion
from asistente.codificadores import detectar, orden
from asistente.importar import _fichas_del_proyecto
from asistente.informe import escribir_informe_preparacion
from asistente.pasos import Entorno, ejecutar_pasos
from asistente.perfiles import guardar_pasos, pasos_del_proyecto
from asistente.proyecto import plantilla_del_proyecto
from asistente.rutas import buscar_herramienta
from asistente.trabajos import ErrorParaUsuario

_CANDADO = threading.Lock()
_EN_MARCHA: set[str] = set()

_NOMBRES = {"nvenc": "la gráfica NVIDIA (NVENC)", "qsv": "la gráfica Intel (Quick Sync)",
            "amf": "la gráfica AMD (AMF)"}


def codificador_previsto(disponibles: dict) -> dict:
    """Con qué se harán los proxies y convertidos (el primero de la lista; si falla, el siguiente)."""
    primero = orden(disponibles, "h264", False)[0]
    if primero.startswith("lib"):
        return {"id": primero, "texto": "el procesador (no hay gráfica compatible)"}
    return {"id": primero, "texto": _NOMBRES[primero.split("_", 1)[1]]}


class _Anotador:
    """El contexto del trabajo, guardando también las incidencias para el informe."""

    def __init__(self, ctx):
        self._ctx = ctx
        self.incidencias: list[str] = []

    def incidencia(self, texto: str) -> None:
        self.incidencias.append(texto)
        self._ctx.incidencia(texto)

    def __getattr__(self, nombre):
        return getattr(self._ctx, nombre)


def _mezclar(guardados: dict, pedidos: dict) -> dict:
    for id_, ajustes in (pedidos or {}).items():
        if id_ in guardados and isinstance(ajustes, dict):
            guardados[id_].update(ajustes)
    return guardados


def preparar(ctx, proyecto: Path, pasos: dict) -> dict:
    proyecto = Path(proyecto)
    clave = str(proyecto.resolve()).lower()
    with _CANDADO:
        if clave in _EN_MARCHA:
            raise ErrorParaUsuario("Ya hay una preparación en marcha en este proyecto. "
                                   "Espera a que termine o cancélala.")
        _EN_MARCHA.add(clave)
    try:
        return _preparar(_Anotador(ctx), proyecto, pasos)
    finally:
        with _CANDADO:
            _EN_MARCHA.discard(clave)


def _preparar(ctx, proyecto: Path, pedidos: dict) -> dict:
    con = bd.abrir_bd(proyecto)
    try:
        tipo = bd.leer_dato(con, "tipo_trabajo")
        ajustes = _mezclar(pasos_del_proyecto(con, tipo), pedidos)
        guardar_pasos(con, ajustes)
        fichas, carpetas = _fichas_del_proyecto(con, proyecto)
        if not fichas:
            raise ErrorParaUsuario("Todavía no hay material en este proyecto. Importa primero una tarjeta o carpeta.")
        ffmpeg, ffprobe = buscar_herramienta("ffmpeg"), buscar_herramienta("ffprobe")
        if ffmpeg is None or ffprobe is None:
            raise ErrorParaUsuario("Falta ffmpeg en la instalación. Vuelve a instalar la app.")
        ctx.progreso(0, None, "Comprobando la gráfica…")
        disponibles = detectar(ffmpeg)
        codificador = codificador_previsto(disponibles)
        entorno = Entorno(proyecto=proyecto, con=con, ffmpeg=ffmpeg, ffprobe=ffprobe, fichas=fichas,
                          carpetas=carpetas, nombre=bd.leer_dato(con, "nombre") or proyecto.name,
                          bins_vacios=tuple(plantilla_del_proyecto(con).bins_fijos()), disponibles=disponibles,
                          tipo=tipo, cancion=cancion.elegida(con, proyecto, fichas, carpetas, tipo))
        resultados = ejecutar_pasos(ctx, entorno, ajustes)
        informe = escribir_informe_preparacion(proyecto, resultados, codificador, ctx.incidencias,
                                               _fallidos(resultados))
    finally:
        con.close()
    xml = resultados.get("xml")
    sonido = {id_: resultados[id_].datos for id_ in ("sincronizar", "beats", "transcribir", "analizar") if id_ in resultados}
    return {**sonido, "pasos": {id_: {"hechos": r.hechos, "saltados": r.saltados, "errores": list(r.errores)}
                      for id_, r in resultados.items()},
            "xml": xml.datos.get("xml") if xml else None, "fcpxml": xml.datos.get("fcpxml") if xml else None,
            "informe_html": str(informe), "codificador": codificador, "fallidos": _fallidos(resultados)}


def _fallidos(resultados: dict) -> list[dict]:
    return [f for r in resultados.values() for f in r.datos.get("fallidos", [])]
