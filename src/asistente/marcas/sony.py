"""Sony: el XML que acompaña a cada clip (C0001M01.XML, «NonRealTimeMeta»).

Da modelo y número de serie (para distinguir dos cámaras iguales), fecha y timecode.
"""

import logging
import xml.etree.ElementTree as ET
from datetime import datetime
from fractions import Fraction
from pathlib import Path

registro = logging.getLogger(__name__)

_FPS = {"23.98": Fraction(24000, 1001), "24": Fraction(24), "25": Fraction(25),
        "29.97": Fraction(30000, 1001), "30": Fraction(30), "50": Fraction(50),
        "59.94": Fraction(60000, 1001), "60": Fraction(60), "100": Fraction(100),
        "119.88": Fraction(120000, 1001), "120": Fraction(120)}


def _sin_namespace(raiz: ET.Element) -> None:
    for elemento in raiz.iter():
        if "}" in elemento.tag:
            elemento.tag = elemento.tag.split("}", 1)[1]


def tc_desde_bcd(valor: str, fps: Fraction | None) -> str | None:
    """«FFSSMMHH» en BCD: «00364203» → «03:42:36:00». El bit 0x40 de FF indica drop frame."""
    if len(valor) != 8 or not all(c in "0123456789abcdefABCDEF" for c in valor):
        return None
    ff, ss, mm, hh = (int(valor[i:i + 2], 16) for i in range(0, 8, 2))
    drop = bool(ff & 0x40)

    def bcd(byte: int) -> int:
        return (byte >> 4) * 10 + (byte & 0x0F)

    h, m, s, f = bcd(hh & 0x3F), bcd(mm & 0x7F), bcd(ss & 0x7F), bcd(ff & 0x3F)
    if m > 59 or s > 59 or h > 23 or (fps and f >= round(fps)):
        return None
    separador = ";" if drop and fps in (Fraction(30000, 1001), Fraction(60000, 1001)) else ":"
    return f"{h:02d}:{m:02d}:{s:02d}{separador}{f:02d}"


def leer_xml(ruta: Path) -> dict:
    """{modelo, serie, fecha, tc, fps}; lo que falte va como None. XML roto o ausente → {}."""
    try:
        raiz = ET.parse(ruta).getroot()
    except (OSError, ET.ParseError) as error:
        registro.info("XML de Sony ilegible %s: %s", ruta, error)
        return {}
    _sin_namespace(raiz)
    dispositivo = raiz.find("Device")
    marca = modelo = serie = None
    if dispositivo is not None:
        marca = (dispositivo.get("manufacturer") or "").strip() or None
        modelo = (dispositivo.get("modelName") or "").strip() or None
        serie = (dispositivo.get("serialNo") or "").strip() or None
    nombre = " ".join(t for t in (marca, modelo) if t) or None
    if nombre and modelo and not nombre.lower().startswith("sony"):
        nombre = f"Sony {nombre}"

    fps = None
    cuadro = raiz.find("VideoFormat/VideoFrame")
    if cuadro is not None:
        texto = (cuadro.get("formatFps") or "").rstrip("pPiI")
        fps = _FPS.get(texto)
    fecha = None
    creacion = raiz.find("CreationDate")
    if creacion is not None and creacion.get("value"):
        try:
            fecha = datetime.fromisoformat(creacion.get("value"))
            if fecha.tzinfo is not None:
                fecha = fecha.astimezone().replace(tzinfo=None)
        except ValueError:
            fecha = None
    tc = None
    cambio = raiz.find("LtcChangeTable/LtcChange")
    if cambio is not None and cambio.get("value"):
        tc = tc_desde_bcd(cambio.get("value"), fps)
    return {"modelo": nombre, "serie": serie, "fecha": fecha, "tc": tc, "fps": fps}
