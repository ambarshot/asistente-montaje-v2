"""Programas aparte (ffmpeg) con vigilante: progreso, cancelar y matar si se cuelgan."""

import subprocess
import threading
import time
from collections import deque
from typing import Callable

from asistente.trabajos import Cancelado

SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class FfmpegFallido(Exception):
    def __init__(self, mensaje: str, detalle: str = ""):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalle = detalle


def matar_arbol(proceso: subprocess.Popen) -> None:
    """Mata el proceso y sus hijos (si no, un hijo puede dejar las tuberías abiertas)."""
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proceso.pid)], capture_output=True,
                   stdin=subprocess.DEVNULL, creationflags=SIN_VENTANA, timeout=10)
    proceso.kill()
    proceso.communicate()


def _leer_progreso(tuberia, estado: dict) -> None:
    for linea in tuberia:
        clave, _, valor = linea.decode("utf-8", errors="replace").strip().partition("=")
        if clave == "out_time_us" and valor.lstrip("-").isdigit():
            estado["segundos"] = max(0, int(valor)) / 1_000_000


def _leer_errores(tuberia, ultimas: deque) -> None:
    for linea in tuberia:
        texto = linea.decode("utf-8", errors="replace").rstrip()
        if texto:
            ultimas.append(texto)


def ejecutar_ffmpeg(ctx, argumentos: list[str], duracion: float,
                    al_avanzar: Callable[[float], None] | None = None, sin_avance: float = 120,
                    limite: float | None = None) -> None:
    """`argumentos[0]` es la ruta de ffmpeg. Lo mata (con sus hijos) si se cancela, si pasa
    `sin_avance` s sin avanzar o si supera `limite` (por defecto 300 s + 30 × duración)."""
    limite = 300 + 30 * duracion if limite is None else limite
    orden = [argumentos[0], "-nostdin", "-hide_banner", "-nostats", "-progress", "pipe:1", *argumentos[1:]]
    try:
        proceso = subprocess.Popen(orden, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   stdin=subprocess.DEVNULL, creationflags=SIN_VENTANA)
    except OSError as error:
        raise FfmpegFallido("No he podido ejecutar ffmpeg.", str(error)) from error

    estado: dict = {"segundos": None}
    ultimas: deque = deque(maxlen=20)
    hilos = [threading.Thread(target=_leer_progreso, args=(proceso.stdout, estado), daemon=True),
             threading.Thread(target=_leer_errores, args=(proceso.stderr, ultimas), daemon=True)]
    for hilo in hilos:
        hilo.start()

    inicio = ultimo_avance = time.monotonic()
    visto = None
    try:
        while proceso.poll() is None:
            ahora = time.monotonic()
            segundos = estado["segundos"]
            if segundos is not None and (visto is None or segundos > visto):
                visto, ultimo_avance = segundos, ahora
                if al_avanzar:
                    al_avanzar(segundos)
            if ctx is not None:
                ctx.comprobar_cancelado()
            if ahora - ultimo_avance > sin_avance:
                raise FfmpegFallido("ffmpeg se ha quedado parado con este archivo y lo he detenido.",
                                    f"{sin_avance:g} s sin avanzar")
            if ahora - inicio > limite:
                raise FfmpegFallido("ffmpeg ha tardado demasiado con este archivo y lo he detenido.",
                                    f"Límite: {limite:g} s")
            time.sleep(0.05)
    except (Cancelado, FfmpegFallido):
        matar_arbol(proceso)
        raise
    for hilo in hilos:
        hilo.join(5)
    if estado["segundos"] is not None and (visto is None or estado["segundos"] > visto) and al_avanzar:
        al_avanzar(estado["segundos"])
    if proceso.returncode != 0:
        raise FfmpegFallido("ffmpeg no ha podido procesar este archivo.",
                            "\n".join(ultimas) or f"ffmpeg terminó con código {proceso.returncode}")
