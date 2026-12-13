"""Reconocer tarjetas de cámara (a cualquier profundidad) y clasificar cada archivo de una carpeta.

Solo lista y lee tamaños y fechas: nunca abre, mueve ni cambia nada del material.
Clases: video, audio, foto (por extensión; el contenido real lo mira ffprobe después),
documento, auxiliar (viaja con su clip), sistema (estructura de la tarjeta) y revisar.
La basura (Thumbs.db, ._*…) no se devuelve: se cuenta en una incidencia.
"""

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePath
from asistente.idiomas import t

from asistente.inventario import listar_archivos, tipo_de

DOCUMENTOS = {"pdf", "doc", "docx", "xls", "xlsx", "csv", "ods", "odt", "txt", "rtf", "fdx", "fountain",
              "pages", "numbers", "md"}
EXT_AUXILIAR = {"xml", "thm", "xmp", "lrf", "srt", "aae", "cpi", "bim"}
BASURA_NOMBRES = {"thumbs.db", "desktop.ini", ".ds_store", "ehthumbs.db"}
BASURA_CARPETAS = {"system volume information", "$recycle.bin", ".spotlight-v100", ".trashes", ".fseventsd"}
SISTEMA_NOMBRES = {"MEDIAPRO.XML", "CUEUP.XML", "STATUS.BIN", "INDEX.MIF", "DISCMETA.XML"}
SISTEMA_CARPETAS = {"AVF_INFO", "CANONMSC"}
SISTEMA_SONY = {"GENERAL", "SUB", "THMBNL", "AMBIENT", "MISC"}
_AVIN = re.compile(r"^AVIN\d+\.(BNP|INT|BK)$", re.IGNORECASE)
_DCIM_GOPRO = re.compile(r"^\d{3}GOPRO$", re.IGNORECASE)
_DCIM_DJI = re.compile(r"^(DJI_\d+|\d{3}MEDIA)$", re.IGNORECASE)
_DCIM_CANON = re.compile(r"^\d{3}CANON$", re.IGNORECASE)
_SUFIJO_SONY = re.compile(r"^(.*?)(M|R)\d{2}$", re.IGNORECASE)


@dataclass
class Entrada:
    ruta: Path
    relativa: str            # respecto a la carpeta arrastrada
    tamano: int
    mtime_ns: int
    clase: str
    tarjeta: str             # nombre de la tarjeta, o de la carpeta de primer nivel
    principal: Path | None = None   # solo auxiliares: el clip con el que viajan
    marca: str | None = None


def _es_basura(partes: tuple[str, ...]) -> bool:
    nombre = partes[-1]
    return (nombre.lower() in BASURA_NOMBRES or nombre.startswith("._") or nombre.startswith("~$")
            or any(p.lower() in BASURA_CARPETAS for p in partes[:-1]))


def _raiz_de_tarjeta(partes: tuple[str, ...]) -> tuple[int, str] | None:
    """(índice donde empieza la estructura de la tarjeta, marca) o None si es carpeta suelta."""
    mayus = [p.upper() for p in partes[:-1]]
    for i, parte in enumerate(mayus):
        siguiente = mayus[i + 1] if i + 1 < len(mayus) else ""
        if parte == "PRIVATE" and siguiente in ("M4ROOT", "XDROOT"):
            return i, "Sony"
        if parte == "XDROOT":
            return i, "Sony"
        if parte == "PRIVATE" and siguiente in ("PANA_GRP", "AVCHD"):
            return i, "Panasonic" if siguiente == "PANA_GRP" else "AVCHD"
        if parte == "AVCHD" and siguiente == "BDMV":
            return i, "AVCHD"
        if parte == "CONTENTS" and siguiente.startswith("CLIPS0"):
            return i, "Canon"
        if parte == "DCIM":
            if _DCIM_GOPRO.match(siguiente):
                return i, "GoPro"
            if _DCIM_DJI.match(siguiente):
                return i, "DJI"
            if _DCIM_CANON.match(siguiente) or "CANONMSC" in mayus:
                return i, "Canon"
            return i, "Cámara"
    return None


def _es_sistema(partes_tarjeta: tuple[str, ...]) -> bool:
    nombre = partes_tarjeta[-1].upper()
    carpetas = [p.upper() for p in partes_tarjeta[:-1]]
    if nombre in SISTEMA_NOMBRES or _AVIN.match(nombre) or any(c in SISTEMA_CARPETAS for c in carpetas):
        return True
    bajo_sony = any(c in ("M4ROOT", "XDROOT") for c in carpetas) or carpetas[:1] == ["PRIVATE"]
    return bajo_sony and any(c in SISTEMA_SONY for c in carpetas)


def _tallos_de_principal(tallo: str) -> list[str]:
    """Posibles nombres (sin extensión) del clip al que acompaña un auxiliar."""
    candidatos = [tallo]
    sony = _SUFIJO_SONY.match(tallo)
    if sony:
        candidatos.append(sony.group(1))
    if tallo[:2].upper() == "GL":  # GoPro: GL010001.LRF acompaña a GX010001.MP4 / GH010001.MP4
        candidatos += ["GX" + tallo[2:], "GH" + tallo[2:]]
    return [c.lower() for c in candidatos]


def clasificar(ctx, origen: Path) -> list[Entrada]:
    origen = Path(origen)
    entradas: list[Entrada] = []
    basura: Counter = Counter()
    for entrada in listar_archivos(ctx, origen):
        ruta = Path(entrada.path)
        partes = PurePath(ruta.relative_to(origen)).parts
        if _es_basura(partes):
            basura[partes[-1] if not partes[-1].startswith("._") else "._*"] += 1
            continue
        try:
            datos = entrada.stat()
        except OSError as error:
            ctx.incidencia(t("inventario.no-lee-archivo", path=ruta, valor=error.strerror or error))
            continue
        raiz = _raiz_de_tarjeta(partes)
        if raiz:
            indice, marca = raiz
            tarjeta = partes[indice - 1] if indice > 0 else (origen.name or str(origen))
        else:
            marca = None
            tarjeta = partes[0] if len(partes) > 1 else (origen.name or str(origen))
        tipo = tipo_de(ruta.name)
        extension = ruta.suffix.lower().lstrip(".")
        if raiz and _es_sistema(partes[raiz[0]:]):
            clase = "sistema"
        elif tipo != "otros":
            clase = tipo
        elif extension in DOCUMENTOS:
            clase = "documento"
        else:
            clase = "revisar"
        entradas.append(Entrada(ruta, str(PurePath(*partes)), datos.st_size, datos.st_mtime_ns, clase,
                                tarjeta, None, marca))

    # Auxiliares: mismo nombre (o sufijo Sony / prefijo GoPro) que un clip de la misma carpeta.
    medios = {(e.ruta.parent, e.ruta.stem.lower()): e.ruta for e in entradas if e.clase in ("video", "audio", "foto")}
    for e in entradas:
        if e.clase in ("revisar", "sistema", "documento") and e.ruta.suffix.lower().lstrip(".") in EXT_AUXILIAR:
            for tallo in _tallos_de_principal(e.ruta.stem):
                principal = medios.get((e.ruta.parent, tallo))
                if principal is not None:
                    e.clase, e.principal = "auxiliar", principal
                    break
        partes = PurePath(e.relativa).parts
        if e.clase == "revisar" and _raiz_de_tarjeta(partes) and "DCIM" not in (p.upper() for p in partes):
            e.clase = "sistema"  # dentro de una tarjeta, lo que no es material es su estructura (no en DCIM)

    if basura:
        total = sum(basura.values())
        detalle = ", ".join(f"{n} ({c})" for n, c in basura.most_common())
        ctx.incidencia(t("tarjetas.sistema-omitido", total=total, detalle=detalle))
    return entradas
