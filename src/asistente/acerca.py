"""Datos de la ventana "Acerca de": versión, herramientas externas y licencias."""

import subprocess
from pathlib import Path

from asistente import NOMBRE_APP, __version__
from asistente.rutas import buscar_herramienta, carpeta_licencias

HERRAMIENTAS = ("ffmpeg", "ffprobe")
SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def version_herramienta(nombre: str) -> str | None:
    """Primera línea de `<herramienta> -version`, o None si no está o no responde."""
    ruta = buscar_herramienta(nombre)
    if ruta is None:
        return None
    try:
        salida = subprocess.run(
            [str(ruta), "-hide_banner", "-version"], capture_output=True, text=True,
            timeout=10, creationflags=SIN_VENTANA, encoding="utf-8", errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return None
    primera = (salida.stdout or "").splitlines()
    return primera[0].strip() if primera else None


def info_acerca() -> dict:
    licencias: Path = carpeta_licencias()
    nombres = sorted(p.name for p in licencias.iterdir() if p.is_file()) if licencias.is_dir() else []
    return {
        "nombre": NOMBRE_APP,
        "version": __version__,
        "herramientas": [{"nombre": n, "version": version_herramienta(n)} for n in HERRAMIENTAS],
        "licencias": nombres,
        "carpeta_licencias": str(licencias),
    }
