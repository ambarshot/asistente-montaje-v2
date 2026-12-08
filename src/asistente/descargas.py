"""Descargas de la primera vez (modelo de voz, librerías de NVIDIA). Portado de la v1.

Todo va a la carpeta de datos del usuario, nunca al proyecto ni a la instalación. Cada descarga se
puede cancelar y sigue donde se quedó («.parte» + petición del resto), y se comprueba con su huella
SHA-256 antes de darla por buena.
"""

import hashlib
import json
import shutil
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

Avance = Callable[[int, int], None]   # (bytes bajados, bytes totales)
BLOQUE = 1 << 20
AGENTE = {"User-Agent": "AsistenteMontaje/2"}


class ErrorDescarga(RuntimeError):
    """Fallo de descarga, con un mensaje en lenguaje sencillo."""


@dataclass
class Archivo:
    url: str
    destino: Path
    tamano: int = 0
    sha256: str = ""


def _abrir(url: str, desde: int = 0, timeout: float = 30):
    cabeceras = dict(AGENTE)
    if desde:
        cabeceras["Range"] = f"bytes={desde}-"
    return urllib.request.urlopen(urllib.request.Request(url, headers=cabeceras), timeout=timeout)


_SIN_RED = "No he podido conectar a internet. Hace falta internet solo la primera vez, para descargarlo."


def leer_json(url: str):
    try:
        with _abrir(url) as r:
            return json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise ErrorDescarga(_SIN_RED) from e


def huella(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        while bloque := f.read(BLOQUE):
            h.update(bloque)
    return h.hexdigest()


def descargar(ctx, archivo: Archivo, avance: Avance | None = None) -> Path:
    """Descarga un archivo (reanudando si ya había una parte). Devuelve su ruta final."""
    destino = Path(archivo.destino)
    if destino.is_file() and (not archivo.tamano or destino.stat().st_size == archivo.tamano):
        return destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    parte = destino.with_name(destino.name + ".parte")
    ya = parte.stat().st_size if parte.exists() else 0
    if archivo.tamano and ya > archivo.tamano:
        parte.unlink()
        ya = 0
    try:
        respuesta = _abrir(archivo.url, ya)
    except urllib.error.HTTPError as e:
        if e.code == 416 and ya:   # ya estaba entera
            respuesta = None
        else:
            raise ErrorDescarga(f"No he podido descargar «{destino.name}» (el servidor dice {e.code}).") from e
    except (urllib.error.URLError, OSError) as e:
        raise ErrorDescarga(_SIN_RED) from e
    if respuesta is not None:
        with respuesta:
            if ya and respuesta.status != 206:   # el servidor no deja reanudar: desde el principio
                ya = 0
            total = archivo.tamano or (ya + int(respuesta.headers.get("Content-Length") or 0))
            try:
                with open(parte, "ab" if ya else "wb") as f:
                    while True:
                        ctx.comprobar_cancelado()
                        bloque = respuesta.read(BLOQUE)
                        if not bloque:
                            break
                        f.write(bloque)
                        ya += len(bloque)
                        if avance:
                            avance(ya, total)
            except (urllib.error.URLError, OSError) as e:
                raise ErrorDescarga(f"Se ha cortado la descarga de «{destino.name}». "
                                    "Vuelve a intentarlo: seguirá donde se quedó.") from e
    if archivo.tamano and parte.stat().st_size != archivo.tamano:
        raise ErrorDescarga(f"La descarga de «{destino.name}» ha quedado incompleta. Vuelve a intentarlo.")
    if archivo.sha256 and huella(parte) != archivo.sha256.lower():
        parte.unlink()
        raise ErrorDescarga(f"«{destino.name}» ha llegado dañado. Vuelve a intentarlo.")
    parte.replace(destino)
    return destino


def descargar_varios(ctx, archivos: list[Archivo], avance: Avance | None = None) -> None:
    """Varios archivos con una sola barra de progreso."""
    total = sum(a.tamano for a in archivos)
    hecho = 0
    for a in archivos:
        base = hecho
        descargar(ctx, a, (lambda n, _t, base=base: avance(base + n, total)) if avance else None)
        hecho += a.tamano


def extraer(zip_: Path, destino: Path, filtro: Callable[[str], bool]) -> list[Path]:
    """Saca de un .zip (o .whl) solo los archivos que pasan el filtro, sin carpetas."""
    destino.mkdir(parents=True, exist_ok=True)
    sacados = []
    with zipfile.ZipFile(zip_) as z:
        for nombre in z.namelist():
            if filtro(nombre) and not nombre.endswith("/"):
                salida = destino / Path(nombre).name
                temporal = salida.with_name(salida.name + ".tmp")
                with z.open(nombre) as origen, open(temporal, "wb") as f:
                    shutil.copyfileobj(origen, f, BLOQUE)
                temporal.replace(salida)
                sacados.append(salida)
    return sacados
