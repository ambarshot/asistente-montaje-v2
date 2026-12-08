"""Icono de la app (.ico con 16, 32, 48, 64, 128 y 256 px) a partir de assets/logo.svg.

El logo son formas sencillas (un rectángulo redondeado y polígonos), así que se dibuja aquí mismo con
numpy, sin instalar nada. Para 16 px se usa assets/logo-pequeno.svg: el corte del «play» es más ancho,
porque el del logo (5 de 100) se emborrona y a ese tamaño ya no se ve.

Uso: .venv\\Scripts\\python scripts\\icono.py      (escribe assets/logo.ico)
"""

import re
import struct
import sys
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
LOGO = RAIZ / "assets" / "logo.svg"
LOGO_PEQUENO = RAIZ / "assets" / "logo-pequeno.svg"
ICO = RAIZ / "assets" / "logo.ico"
TAMANOS = (16, 32, 48, 64, 128, 256)
PEQUENOS = (16,)            # tamaños que usan la versión simplificada
NITIDEZ = 40                # distancia (RGB) máxima al fondo para que el corte se vea limpio
_SVG = "{http://www.w3.org/2000/svg}"


def leer_svg(ruta: Path) -> tuple[float, list[dict]]:
    raiz = ET.parse(ruta).getroot()
    ancho = float(raiz.get("viewBox").split()[2])
    formas = []
    for e in raiz:
        color = tuple(int(e.get("fill")[i:i + 2], 16) for i in (1, 3, 5))
        if e.tag == _SVG + "rect":
            formas.append({"tipo": "rect", "color": color, "x": float(e.get("x", 0)), "y": float(e.get("y", 0)),
                           "ancho": float(e.get("width")), "alto": float(e.get("height")),
                           "radio": float(e.get("rx", 0))})
        elif e.tag == _SVG + "polygon":
            numeros = [float(n) for n in re.split(r"[ ,]+", e.get("points").strip())]
            formas.append({"tipo": "poligono", "color": color, "puntos": list(zip(numeros[::2], numeros[1::2]))})
        else:
            raise ValueError(f"No sé dibujar <{e.tag}> del logo")
    return ancho, formas


def _dentro(forma: dict, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    if forma["tipo"] == "rect":
        r = forma["radio"]
        x0, y0 = forma["x"], forma["y"]
        x1, y1 = x0 + forma["ancho"], y0 + forma["alto"]
        cx = np.clip(x, x0 + r, x1 - r)
        cy = np.clip(y, y0 + r, y1 - r)
        return (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1) & ((x - cx) ** 2 + (y - cy) ** 2 <= r * r)
    puntos = forma["puntos"]           # polígono convexo: dentro de todos los lados
    signos = []
    for (ax, ay), (bx, by) in zip(puntos, puntos[1:] + puntos[:1]):
        signos.append((bx - ax) * (y - ay) - (by - ay) * (x - ax))
    signos = np.stack(signos)
    return np.all(signos >= 0, axis=0) | np.all(signos <= 0, axis=0)


def dibujar(ruta: Path, tam: int, muestreo: int = 8) -> np.ndarray:
    """RGBA (tam × tam × 4, uint8) con bordes suavizados."""
    ancho, formas = leer_svg(ruta)
    n = tam * muestreo
    centros = (np.arange(n) + 0.5) * ancho / n
    x, y = np.meshgrid(centros, centros)
    color = np.zeros((n, n, 3))
    alfa = np.zeros((n, n))
    for forma in formas:
        m = _dentro(forma, x, y)
        color[m] = forma["color"]
        alfa[m] = 1.0
    color = (color * alfa[..., None]).reshape(tam, muestreo, tam, muestreo, 3).mean(axis=(1, 3))
    alfa = alfa.reshape(tam, muestreo, tam, muestreo).mean(axis=(1, 3))
    rgb = np.where(alfa[..., None] > 0, color / np.maximum(alfa[..., None], 1e-9), 0)
    return np.dstack([rgb, alfa * 255]).round().clip(0, 255).astype(np.uint8)


def png(imagen: np.ndarray) -> bytes:
    alto, ancho = imagen.shape[:2]
    filas = b"".join(b"\x00" + imagen[f].tobytes() for f in range(alto))

    def trozo(tipo: bytes, datos: bytes) -> bytes:
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos))
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 6, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(filas, 9)) + trozo(b"IEND", b""))


def ico(imagenes: dict[int, bytes]) -> bytes:
    """Un .ico con cada tamaño guardado como PNG (lo admite Windows desde Vista)."""
    cabecera = struct.pack("<HHH", 0, 1, len(imagenes))
    entradas, datos = b"", b""
    desplazamiento = 6 + 16 * len(imagenes)
    for tam, contenido in sorted(imagenes.items()):
        lado = 0 if tam >= 256 else tam
        entradas += struct.pack("<BBBBHHII", lado, lado, 0, 0, 1, 32, len(contenido), desplazamiento + len(datos))
        datos += contenido
    return cabecera + entradas + datos


def colores_de(ruta: Path) -> list[tuple]:
    return [f["color"] for f in leer_svg(ruta)[1]]


def se_ve_el_corte(imagen: np.ndarray, colores: list[tuple]) -> bool:
    """¿Hay en la fila del centro, entre lo azul y lo naranja, al menos un píxel que se vea como el fondo?"""
    fondo, azul, naranja = (np.array(c, dtype=float) for c in colores)
    fila = imagen[imagen.shape[0] // 2, :, :3].astype(float)
    clases = [int(np.argmin([np.linalg.norm(p - c) for c in (fondo, azul, naranja)])) for p in fila]
    if 1 not in clases or 2 not in clases:
        return False
    ultimo_azul = max(i for i, c in enumerate(clases) if c == 1)
    primer_naranja = min(i for i, c in enumerate(clases) if c == 2)
    # Nítido: un píxel casi del color del fondo, no una mezcla parda de los dos colores.
    return any(c == 0 and np.linalg.norm(fila[i] - fondo) < NITIDEZ
               for i, c in enumerate(clases) if ultimo_azul < i < primer_naranja)


def crear_ico(destino: Path = ICO) -> Path:
    imagenes = {t: png(dibujar(LOGO_PEQUENO if t in PEQUENOS else LOGO, t)) for t in TAMANOS}
    destino.write_bytes(ico(imagenes))
    return destino


if __name__ == "__main__":
    print(f"Icono: {crear_ico()}")
    sys.exit(0)
