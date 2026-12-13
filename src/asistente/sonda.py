"""Leer los datos técnicos de un archivo con ffprobe (programa aparte, con límite de tiempo)."""

import json
import subprocess
from pathlib import Path

from asistente.idiomas import t
from asistente.procesos import SIN_VENTANA as _SIN_VENTANA, matar_arbol


class SondaFallida(Exception):
    def __init__(self, mensaje: str, detalle: str = ""):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalle = detalle


def sondear(ruta: Path, ffprobe: Path, limite: float = 30) -> dict:
    """Devuelve el JSON de ffprobe (format + streams). Nunca modifica el archivo."""
    orden = [str(ffprobe), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(ruta)]
    try:
        proceso = subprocess.Popen(
            orden, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
            creationflags=_SIN_VENTANA,
        )
    except OSError as error:
        raise SondaFallida(t("sonda.no-ejecutada"), str(error)) from error
    try:
        salida, errores = proceso.communicate(timeout=limite)
    except subprocess.TimeoutExpired as error:
        matar_arbol(proceso)
        raise SondaFallida(t("sonda.tiempo-agotado"),
                           t("sonda.limite", limite=limite)) from error

    try:
        datos = json.loads(salida.decode("utf-8", errors="replace") or "{}")
    except json.JSONDecodeError:
        datos = {}
    # ffprobe a veces acaba con error aunque haya leído las pistas: se acepta si las trae.
    if datos.get("streams"):
        return datos
    detalle = errores.decode("utf-8", errors="replace").strip()
    raise SondaFallida(t("sonda.no-leido"),
                       detalle or t("sonda.codigo", returncode=proceso.returncode))
