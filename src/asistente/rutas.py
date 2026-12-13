"""Dónde están las cosas: recursos de la app, datos del usuario y herramientas externas.

Toda ruta de la app pasa por aquí, para que funcione igual en desarrollo y en la
versión instalada (PyInstaller).
"""

import os
import shutil
import sys
from pathlib import Path

# Distinta de la de la v1 (%APPDATA%AsistenteMontaje), que no se toca nunca.
CARPETA_DATOS = "AsistenteMontajeV2"


def _congelada() -> bool:
    return bool(getattr(sys, "frozen", False))


def ruta_recurso(*partes: str) -> Path:
    """Archivo que viaja con la app (interfaz, licencias...)."""
    if _congelada():
        return Path(sys._MEIPASS).joinpath(*partes)
    return Path(__file__).parent.joinpath(*partes)


def icono_app() -> Path:
    """El logo en .ico (ventana y barra de tareas). Lo genera scripts/icono.py desde assets/logo.svg."""
    if _congelada():
        return Path(sys._MEIPASS) / "assets" / "logo.ico"
    return raiz_app() / "assets" / "logo.ico"


ID_BARRA_DE_TAREAS = "Ambarshot.AsistenteMontaje.2"   # el mismo en los accesos directos del instalador


def raiz_app() -> Path:
    """Carpeta de la app: la del .exe instalado o la raíz del repositorio."""
    if _congelada():
        return Path(sys.executable).parent
    return Path(__file__).resolve().parents[2]


def carpeta_datos(*, crear: bool = True) -> Path:
    """Datos del usuario (ajustes, registro). Nunca dentro de la instalación."""
    propia = os.environ.get("ASISTENTE_DATOS")
    if propia:
        carpeta = Path(propia)
    else:
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        carpeta = Path(base) / CARPETA_DATOS
    if crear:
        carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def buscar_herramienta(nombre: str) -> Path | None:
    """ffmpeg, ffprobe...: primero la copia de la app (tools/), si no, la del sistema."""
    propia = raiz_app() / "tools" / f"{nombre}.exe"
    if propia.is_file():
        return propia
    sistema = shutil.which(nombre)
    return Path(sistema) if sistema else None


def carpeta_licencias() -> Path:
    """Textos de licencia (GPL de ffmpeg, terceros). Van junto al .exe, visibles."""
    return raiz_app() / "licencias"
