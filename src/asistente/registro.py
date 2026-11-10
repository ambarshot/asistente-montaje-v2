"""Registro de la app (registro.log en la carpeta de datos del usuario)."""

import logging
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from asistente.rutas import carpeta_datos

_manejador: logging.Handler | None = None


def configurar_registro() -> Path:
    global _manejador
    ruta = carpeta_datos() / "registro.log"
    quitar_registro()
    _manejador = RotatingFileHandler(ruta, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    _manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    raiz = logging.getLogger()
    raiz.addHandler(_manejador)
    raiz.setLevel(logging.INFO)

    def sin_capturar(tipo, valor, traza):
        logging.getLogger("asistente").critical("Fallo no previsto", exc_info=(tipo, valor, traza))

    sys.excepthook = sin_capturar
    threading.excepthook = lambda a: sin_capturar(a.exc_type, a.exc_value, a.exc_traceback)
    return ruta


def quitar_registro() -> None:
    global _manejador
    if _manejador is not None:
        logging.getLogger().removeHandler(_manejador)
        _manejador.close()
        _manejador = None
