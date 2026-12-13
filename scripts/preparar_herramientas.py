"""Descarga y comprueba lo que necesita la build: ffmpeg GPL (con su código fuente) e
Inno Setup portátil. Todo queda dentro del proyecto:

- tools/                      ffmpeg.exe, ffprobe.exe y sus DLL (van en el instalador)
- licencias/GPL-3.0.txt       texto de la licencia que trae ffmpeg
- .herramientas/descargas/    copia de cada descarga (caché; la URL de BtbN caduca)
- .herramientas/innosetup/    ISCC.exe para compilar el instalador

Uso: .venv\\Scripts\\python scripts\\preparar_herramientas.py
"""

import argparse
import hashlib
import json
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DESCARGAS = RAIZ / ".herramientas" / "descargas"
INNO = RAIZ / ".herramientas" / "innosetup"
TOOLS = RAIZ / "tools"
LICENCIAS = RAIZ / "licencias"
PROGRAMAS_FFMPEG = {"ffmpeg.exe", "ffprobe.exe"}


class HuellaIncorrecta(Exception):
    pass


def sha256_de(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def descargar(url: str, destino: Path, sha256: str, *, sin_internet: bool = False) -> Path:
    """Descarga a `destino` si no está ya con la huella correcta. Si no coincide, para."""
    if destino.is_file() and sha256_de(destino) == sha256:
        return destino
    if sin_internet:
        raise OSError(f"{destino.name}: falta una copia válida en la caché local.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    parte = destino.with_name(destino.name + ".parte")
    print(f"Descargando {url}")
    peticion = urllib.request.Request(url, headers={"User-Agent": "asistente-montaje-build"})
    with urllib.request.urlopen(peticion, timeout=60) as respuesta, open(parte, "wb") as f:
        while bloque := respuesta.read(1 << 20):
            f.write(bloque)
    real = sha256_de(parte)
    if real != sha256:
        parte.unlink()
        raise HuellaIncorrecta(f"{destino.name}: huella {real}, se esperaba {sha256}")
    parte.replace(destino)
    return destino


def extraer_ffmpeg(zip_ffmpeg: Path, tools: Path, licencias: Path) -> None:
    """Copia ffmpeg.exe, ffprobe.exe y las DLL (no ffplay) y el texto de la licencia."""
    if tools.exists():
        shutil.rmtree(tools)
    tools.mkdir(parents=True)
    licencias.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_ffmpeg) as zf:
        for nombre in zf.namelist():
            partes = nombre.split("/")
            base = partes[-1]
            if len(partes) >= 3 and partes[-2] == "bin" and (base in PROGRAMAS_FFMPEG or base.endswith(".dll")):
                (tools / base).write_bytes(zf.read(nombre))
            elif len(partes) == 2 and base == "LICENSE.txt":
                (licencias / "GPL-3.0.txt").write_bytes(zf.read(nombre))


def extraer_inno(nupkg: Path, destino: Path) -> Path:
    if destino.exists():
        shutil.rmtree(destino)
    with zipfile.ZipFile(nupkg) as zf:
        for nombre in zf.namelist():
            if nombre.startswith("tools/") and not nombre.endswith("/"):
                salida = destino / nombre[len("tools/"):]
                salida.parent.mkdir(parents=True, exist_ok=True)
                salida.write_bytes(zf.read(nombre))
    iscc = destino / "ISCC.exe"
    if not iscc.is_file():
        raise FileNotFoundError(f"No encuentro ISCC.exe dentro de {nupkg.name}")
    return iscc


def main(sin_internet: bool = False) -> int:
    datos = json.loads((RAIZ / "empaquetado" / "herramientas.json").read_text(encoding="utf-8"))
    try:
        archivos = {
            clave: descargar(d["url"], DESCARGAS / d["archivo"], d["sha256"], sin_internet=sin_internet)
            for clave, d in datos.items() if not clave.startswith("_")
        }
    except (HuellaIncorrecta, OSError) as error:
        print(f"PARO: una descarga no es la esperada ({error}). No se usa.")
        return 1
    extraer_ffmpeg(archivos["ffmpeg"], TOOLS, LICENCIAS)
    iscc = extraer_inno(archivos["innosetup"], INNO)
    print(f"Listo: {len(list(TOOLS.iterdir()))} archivos en tools/, Inno Setup en {iscc}")
    return 0


if __name__ == "__main__":
    opciones = argparse.ArgumentParser(description=__doc__)
    opciones.add_argument("--sin-internet", action="store_true", help="Usa solo archivos de la caché local.")
    sys.exit(main(opciones.parse_args().sin_internet))
