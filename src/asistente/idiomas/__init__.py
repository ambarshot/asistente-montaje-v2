"""Catálogos locales y preferencia de idioma de la aplicación."""

import ctypes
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


def _idioma_sistema() -> str:
    if os.name == "nt":
        codigo = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return locale.windows_locale.get(codigo, "")
    return locale.getlocale()[0] or ""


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
    return t_en(idioma_actual(), clave, **datos)


def t_en(idioma: str, clave: str, **datos) -> str:
    mensaje = textos(idioma).get(clave, textos("es").get(clave))
    return mensaje.format(**datos) if mensaje is not None else clave
