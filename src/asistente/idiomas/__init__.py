"""Catálogos locales y preferencia de idioma de la aplicación."""

import ctypes
from contextlib import contextmanager
from contextvars import ContextVar
import json
import locale
import os
import tempfile
from functools import cache

from asistente.rutas import carpeta_datos, ruta_recurso


@cache
def idiomas_disponibles() -> dict[str, str]:
    return {
        archivo.stem: textos(archivo.stem)["idioma.nombre"]
        for archivo in sorted(ruta_recurso("idiomas").glob("*.json"), reverse=True)
    }


@cache
def textos(codigo: str) -> dict[str, str]:
    archivo = ruta_recurso("idiomas", f"{codigo}.json")
    return json.loads(archivo.read_text(encoding="utf-8"))


# Idioma principal de Windows (LANGID & 0x3FF) → idioma de la app. Catalán, gallego y euskera: español.
_PRINCIPAL = {0x0A: "es", 0x03: "es", 0x56: "es", 0x2D: "es", 0x09: "en"}


def _idioma_de_langid(langid: int) -> str:
    """Por el idioma principal: así entra cualquier variante (es-419, es-MX, en-GB…)."""
    return _PRINCIPAL.get(langid & 0x3FF, "")


def _idioma_sistema() -> str:
    if os.name == "nt":
        return _idioma_de_langid(ctypes.windll.kernel32.GetUserDefaultUILanguage())
    return locale.getlocale()[0] or ""


_forzado: ContextVar[str | None] = ContextVar("idioma_forzado", default=None)


@contextmanager
def con_idioma(codigo: str | None):
    """Mientras dura, `t()` usa `codigo` (p. ej. el idioma del proyecto al escribir su XML)."""
    marca = _forzado.set(codigo if codigo in idiomas_disponibles() else None)
    try:
        yield
    finally:
        _forzado.reset(marca)


def idioma_actual() -> str:
    try:
        elegido = (carpeta_datos(crear=False) / "idioma.txt").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        elegido = ""
    if elegido in idiomas_disponibles():
        return elegido
    sistema = _idioma_sistema().replace("_", "-").split("-")[0].lower()
    return sistema if sistema in idiomas_disponibles() else "en"


def cambiar_idioma(codigo: str) -> None:
    if codigo not in idiomas_disponibles():
        raise ValueError(codigo)
    archivo = carpeta_datos() / "idioma.txt"
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=archivo.parent,
                                     delete=False) as temporal:
        ruta_temporal = temporal.name
        temporal.write(codigo)
    try:
        os.replace(ruta_temporal, archivo)
    finally:
        if os.path.exists(ruta_temporal):
            os.unlink(ruta_temporal)


def t(clave: str, **datos) -> str:
    return t_en(_forzado.get() or idioma_actual(), clave, **datos)


def t_en(idioma: str, clave: str, **datos) -> str:
    mensaje = textos(idioma).get(clave, textos("es").get(clave))
    return mensaje.format(**datos) if mensaje is not None else clave
