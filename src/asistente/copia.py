"""Copia verificada: el original se lee una sola vez y cada copia se comprueba releyéndola (xxh64).

Cada destino se escribe como «.parte», se vuelca al disco, recibe las fechas del original y se
relee **sin la caché de Windows** (si no, se compararía la memoria consigo misma). Solo si la
huella coincide se renombra al nombre final. Del original solo se lee: nunca se toca.
"""

import ctypes
import errno
import logging
import mmap
import os
from collections.abc import Callable
from pathlib import Path

import xxhash

from asistente.trabajos import Cancelado

registro = logging.getLogger(__name__)

BLOQUE = 8 * 1024 * 1024
_ERRORES_DISCO_LLENO = {112, 39}  # ERROR_DISK_FULL, ERROR_HANDLE_DISK_FULL


class DiscoLleno(Exception):
    """No queda espacio en el destino: la importación se para (lo copiado queda verificado)."""


class FalloCopia(Exception):
    def __init__(self, fase: str, detalle: str):
        super().__init__(f"{fase}: {detalle}")
        self.fase = fase        # lectura | escritura | verificacion
        self.detalle = detalle


def _es_disco_lleno(error: OSError) -> bool:
    return error.errno == errno.ENOSPC or getattr(error, "winerror", None) in _ERRORES_DISCO_LLENO


def _nunca() -> bool:
    return False


def huella_archivo(ruta: Path, sin_cache: bool = False, cancelado: Callable[[], bool] = _nunca) -> str:
    """Huella xxh64 (hex) del archivo, leído en bloques de 8 MB (solo lectura). Cancelable en cada bloque."""
    if sin_cache:
        return leer_sin_cache(ruta, cancelado)
    huella = xxhash.xxh64()
    with open(ruta, "rb") as archivo:
        while bloque := archivo.read(BLOQUE):
            if cancelado():
                raise Cancelado()
            huella.update(bloque)
    return huella.hexdigest()


def _huella_sin_cache_windows(ruta: Path, cancelado: Callable[[], bool] = _nunca) -> str:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                     ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    kernel32.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
                                  ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    generic_read, compartir_lectura, open_existing = 0x80000000, 0x1, 3
    sin_bufer, secuencial = 0x20000000, 0x08000000
    manejador = kernel32.CreateFileW(str(ruta), generic_read, compartir_lectura, None, open_existing,
                                     sin_bufer | secuencial, None)
    if manejador in (None, ctypes.c_void_p(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    bufer = mmap.mmap(-1, BLOQUE)  # memoria alineada a página: lo que exige FILE_FLAG_NO_BUFFERING
    try:
        direccion = ctypes.addressof(ctypes.c_char.from_buffer(bufer))
        huella, leidos = xxhash.xxh64(), ctypes.c_uint32(0)
        while True:
            if cancelado():
                raise Cancelado()
            if not kernel32.ReadFile(manejador, direccion, BLOQUE, ctypes.byref(leidos), None):
                raise ctypes.WinError(ctypes.get_last_error())
            if leidos.value == 0:
                break
            huella.update(bufer[:leidos.value])
            if leidos.value < BLOQUE:
                break
        return huella.hexdigest()
    finally:
        kernel32.CloseHandle(manejador)
        try:
            bufer.close()
        except BufferError:
            pass  # aún hay una vista de ctypes; se libera al recoger la basura


def leer_sin_cache(ruta: Path, cancelado: Callable[[], bool] = _nunca) -> str:
    """Huella leyendo del disco y no de la memoria de Windows. Si no se puede, lectura normal."""
    if os.name == "nt":
        try:
            return _huella_sin_cache_windows(Path(ruta), cancelado)
        except OSError as error:
            registro.info("Lectura sin caché no disponible para %s (%s): lectura normal", ruta, error)
    return huella_archivo(ruta, cancelado=cancelado)


def copiar_verificado(origen: Path, destinos: list[Path], avance: Callable[[int], None],
                      cancelado: Callable[[], bool],
                      fase: Callable[[str], None] = lambda nombre: None) -> str:
    """Copia `origen` a todos los `destinos` leyéndolo una vez. Devuelve la huella del original.

    Lanza DiscoLleno, FalloCopia(fase) o Cancelado; en todos los casos borra sus «.parte».
    """
    origen, destinos = Path(origen), [Path(d) for d in destinos]
    for destino in destinos:
        if destino.exists():
            raise FalloCopia("escritura", f"Ya existe «{destino}» y no se sobrescribe nada.")
    partes = [d.with_name(d.name + ".parte") for d in destinos]
    abiertos = []
    try:
        try:
            for destino in destinos:
                destino.parent.mkdir(parents=True, exist_ok=True)
            entrada = open(origen, "rb")
        except FileNotFoundError as error:
            raise FalloCopia("lectura", f"No encuentro el original: {error}") from error
        except OSError as error:
            if _es_disco_lleno(error):
                raise DiscoLleno(str(error)) from error
            fase = "lectura" if not origen.is_file() else "escritura"
            raise FalloCopia(fase, str(error)) from error
        with entrada:
            datos_origen = os.fstat(entrada.fileno())
            try:
                for parte in partes:
                    abiertos.append(open(parte, "wb"))
            except OSError as error:
                if _es_disco_lleno(error):
                    raise DiscoLleno(str(error)) from error
                raise FalloCopia("escritura", str(error)) from error
            huella = xxhash.xxh64()
            fase("copiando")
            while True:
                if cancelado():
                    raise Cancelado()
                try:
                    bloque = entrada.read(BLOQUE)
                except OSError as error:
                    raise FalloCopia("lectura", str(error)) from error
                if not bloque:
                    break
                huella.update(bloque)
                try:
                    for archivo in abiertos:
                        archivo.write(bloque)
                except OSError as error:
                    if _es_disco_lleno(error):
                        raise DiscoLleno(str(error)) from error
                    raise FalloCopia("escritura", str(error)) from error
                avance(len(bloque))
        try:
            for archivo in abiertos:
                archivo.flush()
                os.fsync(archivo.fileno())
                archivo.close()
            abiertos.clear()
            for parte in partes:
                os.utime(parte, ns=(datos_origen.st_atime_ns, datos_origen.st_mtime_ns))
        except OSError as error:
            if _es_disco_lleno(error):
                raise DiscoLleno(str(error)) from error
            raise FalloCopia("escritura", str(error)) from error
        esperada = huella.hexdigest()
        fase("verificando")
        for parte in partes:
            if cancelado():
                raise Cancelado()
            try:
                obtenida = leer_sin_cache(parte, cancelado)
            except OSError as error:
                raise FalloCopia("verificacion", f"No he podido releer la copia: {error}") from error
            if obtenida != esperada:
                raise FalloCopia("verificacion", f"La copia de «{origen.name}» no es idéntica al original.")
        for parte, destino in zip(partes, destinos):
            if destino.exists():
                raise FalloCopia("escritura", f"Ya existe «{destino}» y no se sobrescribe nada.")
            os.replace(parte, destino)
        return esperada
    except BaseException:
        for archivo in abiertos:
            try:
                archivo.close()
            except OSError:
                pass
        for parte in partes:
            try:
                parte.unlink(missing_ok=True)
            except OSError:
                registro.warning("No he podido borrar %s", parte)
        raise
