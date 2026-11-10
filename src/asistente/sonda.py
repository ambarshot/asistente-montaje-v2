"""Leer los datos técnicos de un archivo con ffprobe (programa aparte, con límite de tiempo)."""

import json
import subprocess
from pathlib import Path

_SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class SondaFallida(Exception):
    def __init__(self, mensaje: str, detalle: str = ""):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalle = detalle


def _matar_arbol(proceso: subprocess.Popen) -> None:
    """Mata el proceso y sus hijos (si no, un hijo puede dejar las tuberías abiertas)."""
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proceso.pid)], capture_output=True,
                   stdin=subprocess.DEVNULL, creationflags=_SIN_VENTANA, timeout=10)
    proceso.kill()
    proceso.communicate()


def sondear(ruta: Path, ffprobe: Path, limite: float = 30) -> dict:
    """Devuelve el JSON de ffprobe (format + streams). Nunca modifica el archivo."""
    orden = [str(ffprobe), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(ruta)]
    try:
        proceso = subprocess.Popen(
            orden, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
            creationflags=_SIN_VENTANA,
        )
    except OSError as error:
        raise SondaFallida("No he podido ejecutar ffprobe.", str(error)) from error
    try:
        salida, errores = proceso.communicate(timeout=limite)
    except subprocess.TimeoutExpired as error:
        _matar_arbol(proceso)
        raise SondaFallida("Leer este archivo ha tardado demasiado y lo he saltado.",
                           f"Límite: {limite} s") from error

    try:
        datos = json.loads(salida.decode("utf-8", errors="replace") or "{}")
    except json.JSONDecodeError:
        datos = {}
    # ffprobe a veces acaba con error aunque haya leído las pistas: se acepta si las trae.
    if datos.get("streams"):
        return datos
    detalle = errores.decode("utf-8", errors="replace").strip()
    raise SondaFallida("No he podido leer este archivo: puede estar dañado o incompleto.",
                       detalle or f"ffprobe terminó con código {proceso.returncode}")
