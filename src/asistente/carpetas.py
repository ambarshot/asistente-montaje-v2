"""Comprobar que lo que llega (arrastrado o elegido) es una carpeta que se puede leer."""

import os
from pathlib import Path


class CarpetaNoValida(Exception):
    def __init__(self, mensaje: str, detalle: str = ""):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalle = detalle


def validar_carpeta(ruta: str) -> Path:
    limpia = (ruta or "").strip().strip('"').strip()
    if not limpia:
        raise CarpetaNoValida("No has indicado ninguna carpeta.")
    carpeta = Path(limpia)
    if not carpeta.is_absolute():
        raise CarpetaNoValida(
            "Escribe la ruta completa de la carpeta, empezando por la unidad "
            "(por ejemplo, D:\Rodaje\Tarjeta A).",
            f"Ruta recibida: {limpia}",
        )
    if not carpeta.exists():
        raise CarpetaNoValida(
            "No encuentro esa carpeta. Puede que se haya desconectado el disco o la tarjeta.",
            f"Ruta: {carpeta}",
        )
    if not carpeta.is_dir():
        raise CarpetaNoValida(
            "Eso es un archivo, no una carpeta. Arrastra la carpeta que lo contiene.",
            f"Ruta: {carpeta}",
        )
    try:
        with os.scandir(carpeta) as entradas:
            next(entradas, None)
    except PermissionError as error:
        raise CarpetaNoValida("No tengo permiso para abrir esa carpeta.", str(error)) from error
    except OSError as error:
        raise CarpetaNoValida("No he podido abrir esa carpeta.", str(error)) from error
    return carpeta
