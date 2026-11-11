"""Nombres de carpeta válidos en Windows y comprobación de destinos (el original es sagrado)."""

import ctypes
import os
import re
import struct
from pathlib import Path

from asistente.salida import dentro_de
from asistente.trabajos import ErrorParaUsuario

_PROHIBIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVADOS = {"CON", "PRN", "AUX", "NUL", *(f"COM{n}" for n in range(1, 10)),
               *(f"LPT{n}" for n in range(1, 10))}


def nombre_seguro(texto: str, maximo: int = 80) -> str:
    """Conserva tildes, ñ y espacios; quita lo que Windows no admite en un nombre."""
    limpio = " ".join(_PROHIBIDOS.sub(" ", texto or "").split())
    limpio = limpio[:maximo].rstrip(" .")
    if not limpio:
        return "Sin nombre"
    if limpio.split(".")[0].upper() in _RESERVADOS:
        limpio += "_"
    return limpio


def validar_destinos(origenes: list[Path], proyecto: Path, copia: Path | None) -> None:
    """Lanza ErrorParaUsuario si algún destino pisa el material o se anidan entre sí."""
    for origen in origenes:
        if dentro_de(proyecto, origen):
            raise ErrorParaUsuario(
                "El proyecto no puede estar dentro de la carpeta del material: el original no se toca. "
                "Elige otro sitio para el proyecto.", f"Proyecto: {proyecto}\nMaterial: {origen}")
        if dentro_de(origen, proyecto):
            raise ErrorParaUsuario(
                "Esa carpeta ya está dentro del proyecto: no hace falta importarla.",
                f"Carpeta: {origen}\nProyecto: {proyecto}")
        if copia is not None and (dentro_de(copia, origen) or dentro_de(origen, copia)):
            raise ErrorParaUsuario(
                "La copia de seguridad no puede estar dentro de la carpeta del material ni al revés. "
                "Elige otra carpeta para la copia de seguridad, mejor en otro disco.",
                f"Copia: {copia}\nMaterial: {origen}")
    if copia is not None and (dentro_de(copia, proyecto) or dentro_de(proyecto, copia)):
        raise ErrorParaUsuario(
            "La copia de seguridad no puede estar dentro del proyecto ni el proyecto dentro de ella. "
            "Elige otra carpeta para la copia de seguridad, mejor en otro disco.",
            f"Copia: {copia}\nProyecto: {proyecto}")


_IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS = 0x00560000


def _discos_de(unidad: str) -> set[int] | None:
    """Números de disco físico de una unidad («D:»), o None si no se puede saber."""
    if os.name != "nt" or not unidad:
        return None
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = ctypes.c_void_p
    manejador = kernel32.CreateFileW(f"\\\\.\\{unidad.rstrip(chr(92))}", 0, 3, None, 3, 0, None)
    if manejador in (None, ctypes.c_void_p(-1).value):
        return None
    try:
        bufer = ctypes.create_string_buffer(8 + 24 * 32)
        devuelto = ctypes.c_ulong(0)
        ok = kernel32.DeviceIoControl(ctypes.c_void_p(manejador), _IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS,
                                      None, 0, bufer, len(bufer), ctypes.byref(devuelto), None)
        if not ok:
            return None
        cuantos = struct.unpack_from("<I", bufer, 0)[0]
        return {struct.unpack_from("<I", bufer, 8 + 24 * i)[0] for i in range(min(cuantos, 32))}
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(manejador))


def mismo_disco_fisico(a: Path, b: Path) -> bool | None:
    """¿Están en el mismo disco físico? (D: y E: pueden ser particiones del mismo disco)."""
    unidad_a, unidad_b = Path(a).drive.upper(), Path(b).drive.upper()
    if unidad_a and unidad_a == unidad_b:
        return True
    discos_a, discos_b = _discos_de(unidad_a), _discos_de(unidad_b)
    if discos_a is None or discos_b is None:
        return None
    return bool(discos_a & discos_b)
