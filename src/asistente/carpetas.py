"""Comprobar que lo que llega (arrastrado o elegido) es una carpeta que se puede leer."""

import os
from pathlib import Path

from asistente.idiomas import t


class CarpetaNoValida(Exception):
    def __init__(self, mensaje: str, detalle: str = ""):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalle = detalle


def validar_carpeta(ruta: str) -> Path:
    limpia = (ruta or "").strip().strip('"').strip()
    if not limpia:
        raise CarpetaNoValida(t("carpetas.carpeta-vacia"))
    carpeta = Path(limpia)
    if not carpeta.is_absolute():
        raise CarpetaNoValida(
            t("carpetas.ruta-incompleta"),
            t("carpetas.ruta-recibida", limpia=limpia),
        )
    if not carpeta.exists():
        raise CarpetaNoValida(
            t("carpetas.no-encontrada"),
            t("carpetas.ruta", carpeta=carpeta),
        )
    if not carpeta.is_dir():
        raise CarpetaNoValida(
            t("carpetas.no-es-carpeta"),
            t("carpetas.ruta", carpeta=carpeta),
        )
    try:
        with os.scandir(carpeta) as entradas:
            next(entradas, None)
    except PermissionError as error:
        raise CarpetaNoValida(t("carpetas.sin-permiso"), str(error)) from error
    except OSError as error:
        raise CarpetaNoValida(t("carpetas.no-abierta"), str(error)) from error
    return carpeta
