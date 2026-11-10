"""Dónde y cómo se guardan los archivos que crea la app (nunca dentro del material original)."""

import ctypes
import os
import uuid
from ctypes import wintypes
from pathlib import Path

SUBCARPETA_SIN_PROYECTO = Path("Asistente de montaje") / "XML"
_FOLDERID_DOCUMENTS = uuid.UUID("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}")


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


def carpeta_documentos() -> Path:
    """La carpeta Documentos del usuario (aunque esté en OneDrive o en otra unidad)."""
    if os.environ.get("ASISTENTE_SALIDA"):
        return Path(os.environ["ASISTENTE_SALIDA"])
    try:
        guid = _GUID.from_buffer_copy(_FOLDERID_DOCUMENTS.bytes_le)
        puntero = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None,
                                                       ctypes.byref(puntero)) == 0:
            try:
                return Path(puntero.value)
            finally:
                ctypes.windll.ole32.CoTaskMemFree(puntero)
    except (AttributeError, OSError):
        pass
    return Path.home() / "Documents"


def carpeta_xml(proyecto: Path | None = None) -> Path:
    """Subcarpeta XML del proyecto; si aún no hay proyecto, Documentos\\Asistente de montaje\\XML."""
    # Solo calcula la ruta: se crea al guardar, después de comprobar que no cae en el material.
    return Path(proyecto) / "XML" if proyecto else carpeta_documentos() / SUBCARPETA_SIN_PROYECTO


def _normal(ruta: Path) -> str:
    return os.path.normcase(os.path.realpath(ruta))


def dentro_de(ruta: Path, carpeta: Path) -> bool:
    """¿`ruta` es `carpeta` o está dentro de ella? (resuelve enlaces y mayúsculas)."""
    hijo, padre = _normal(ruta), _normal(carpeta)
    return hijo == padre or hijo.startswith(padre.rstrip(os.sep) + os.sep)


def ruta_libre(carpeta: Path, nombre: str) -> Path:
    """Nunca se sobrescribe: «nombre (2).ext», «nombre (3).ext»…"""
    ruta = Path(carpeta) / nombre
    numero = 2
    while ruta.exists():
        ruta = Path(carpeta) / f"{Path(nombre).stem} ({numero}){Path(nombre).suffix}"
        numero += 1
    return ruta


def guardar_seguro(ruta: Path, datos: bytes) -> None:
    """Escribe en «.parte» y solo al final lo renombra: nunca queda un archivo a medias."""
    parte = ruta.with_name(ruta.name + ".parte")
    try:
        with open(parte, "wb") as archivo:
            archivo.write(datos)
            archivo.flush()
            os.fsync(archivo.fileno())
        os.replace(parte, ruta)
    except BaseException:
        parte.unlink(missing_ok=True)
        raise
