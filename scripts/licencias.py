"""Escribe los avisos de licencia que van en el instalador (carpeta licencias/):

- ffmpeg-AVISO.txt   qué ffmpeg es, su huella y dónde está su código fuente (GPL)
- terceros.txt       paquetes Python incluidos en la app y su licencia

Uso: .venv\\Scripts\\python scripts\\licencias.py
"""

import json
import re
import sys
import tomllib
from importlib import metadata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
LICENCIAS = RAIZ / "licencias"


def raices_del_proyecto() -> list[str]:
    """Las dependencias de pyproject.toml: lo mismo que se instala y se empaqueta."""
    datos = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
    return [_nombre(r) for r in datos["project"]["dependencies"]]


def _nombre(requisito: str) -> str:
    return re.split(r"[\s;<>=!~\[(]", requisito, maxsplit=1)[0].lower().replace("_", "-")


def paquetes_incluidos(raices: list[str] | None = None) -> list[metadata.Distribution]:
    """Las dependencias de ejecución (sin extras opcionales), recorridas en profundidad."""
    raices = raices_del_proyecto() if raices is None else raices
    vistos: dict[str, metadata.Distribution] = {}
    pendientes = list(raices)
    while pendientes:
        nombre = _nombre(pendientes.pop())
        if nombre in vistos:
            continue
        try:
            dist = metadata.distribution(nombre)
        except metadata.PackageNotFoundError:
            continue
        vistos[nombre] = dist
        for req in dist.requires or []:
            marcador = req.split(";", 1)[1] if ";" in req else ""
            if "extra ==" in marcador:
                continue
            if "sys_platform" in marcador and "win32" not in marcador and "!=" not in marcador:
                continue
            pendientes.append(req)
    return sorted(vistos.values(), key=lambda d: d.metadata["Name"].lower())


def licencia_de(dist: metadata.Distribution) -> str:
    m = dist.metadata
    if m.get("License-Expression"):
        return m["License-Expression"]
    clasificadores = [c.split("::")[-1].strip() for c in m.get_all("Classifier") or [] if c.startswith("License ::")]
    if clasificadores:
        return ", ".join(clasificadores)
    texto = (m.get("License") or "").strip().splitlines()
    return texto[0][:80] if texto else "ver el paquete"


def texto_terceros() -> str:
    lineas = [
        "Componentes de terceros incluidos en Asistente de montaje",
        "=========================================================",
        "",
        f"Python {sys.version.split()[0]} — Python Software Foundation License",
        "PyInstaller (cargador de la app) — GPL-2.0 con excepción para programas empaquetados",
        "",
        "Paquetes Python:",
    ]
    for d in paquetes_incluidos():
        lineas.append(f"  {d.metadata['Name']} {d.version} — {licencia_de(d)}")
    lineas += [
        "",
        "Programas aparte (no enlazados con la app):",
        "  ffmpeg y ffprobe — GPL-3.0 (ver ffmpeg-AVISO.txt y GPL-3.0.txt)",
        "",
        "Bibliotecas de FFmpeg dentro de PyAV («av», lo usa faster-whisper para leer el audio):",
        "  van en la carpeta «av.libs» como DLL aparte, compiladas con licencia LGPL-2.1 o posterior.",
        "  Código fuente: https://ffmpeg.org/download.html y https://github.com/PyAV-Org/pyav-ffmpeg",
        "",
        "La ventana usa Microsoft Edge WebView2, que es parte de Windows y no va en el instalador.",
    ]
    return "\n".join(lineas) + "\n"


def texto_aviso_ffmpeg(datos: dict, sha_ffmpeg_exe: str) -> str:
    ff, fuente, scripts = datos["ffmpeg"], datos["ffmpeg_fuente"], datos["ffmpeg_scripts"]
    return f"""ffmpeg y ffprobe incluidos en Asistente de montaje
==================================================

Qué son: programas aparte (carpeta tools/ de la instalación). La app solo los ejecuta;
no mezcla su código con el suyo.

Versión: {ff['version']}, variante {ff['variante']}
Origen: {ff['origen']}
Archivo original: {ff['url']}
Huella SHA-256 del archivo original: {ff['sha256']}
Huella SHA-256 de tools/ffmpeg.exe: {sha_ffmpeg_exe}

Licencia: GNU General Public License versión 3 (texto completo en GPL-3.0.txt).
Esta compilación incluye bibliotecas GPL como libx264 y libx265.

Código fuente correspondiente:
- ffmpeg, commit {fuente['commit']}:
  {fuente['url']}
  (SHA-256 {fuente['sha256']})
- Scripts de compilación de BtbN, que fijan la versión exacta de cada biblioteca:
  {scripts['url']}
  (SHA-256 {scripts['sha256']})

- El código fuente de cada biblioteca que lleva esta compilación (x264, x265 y las
  demás), en la versión exacta que fija la receta de BtbN: carpeta «bibliotecas», con
  su lista (origen, versión y huella SHA-256 de cada una) en «bibliotecas\\lista.json».

Junto a cada instalador que se reparta se guarda la carpeta «codigo-fuente-ffmpeg»
con todo este código fuente. Si la necesitas, pídela a quien te pasó el instalador: se entrega
sin coste durante al menos tres años.
"""


def main() -> int:
    sys.path.insert(0, str(RAIZ / "scripts"))
    from preparar_herramientas import sha256_de

    datos = json.loads((RAIZ / "empaquetado" / "herramientas.json").read_text(encoding="utf-8"))
    exe = RAIZ / "tools" / "ffmpeg.exe"
    if not exe.is_file():
        print("Falta tools/ffmpeg.exe: ejecuta antes scripts/preparar_herramientas.py")
        return 1
    LICENCIAS.mkdir(exist_ok=True)
    (LICENCIAS / "ffmpeg-AVISO.txt").write_text(texto_aviso_ffmpeg(datos, sha256_de(exe)), encoding="utf-8")
    (LICENCIAS / "terceros.txt").write_text(texto_terceros(), encoding="utf-8")
    print("Avisos de licencia escritos en licencias/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
