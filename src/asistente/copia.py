"""Copia verificada: el original se lee una vez y cada copia se comprueba releyéndola (xxh64)."""

from pathlib import Path

import xxhash

BLOQUE = 8 * 1024 * 1024


def huella_archivo(ruta: Path) -> str:
    """Huella xxh64 (hex) del archivo, leído en bloques de 8 MB (solo lectura)."""
    huella = xxhash.xxh64()
    with open(ruta, "rb") as archivo:
        while bloque := archivo.read(BLOQUE):
            huella.update(bloque)
    return huella.hexdigest()
