"""Tiempo de vídeo: fps exactos, timecode y conversiones para los XML.

Los fps son siempre Fraction (30000/1001), nunca float. Drop frame solo a 29,97 y 59,94.
"""

import math
from fractions import Fraction

_DROP = {Fraction(30000, 1001): 2, Fraction(60000, 1001): 4}


def base_y_ntsc(fps: Fraction) -> tuple[int, bool]:
    """Timebase entero y si es NTSC (x/1001), como lo pide el XML FCP7."""
    return round(fps), fps.denominator == 1001


def es_drop(fps: Fraction) -> bool:
    return fps in _DROP


def tc_es_drop(tc: str, fps: Fraction) -> bool:
    """Drop frame solo si los fps lo permiten Y el timecode lo dice (separador ';' o '.')."""
    return es_drop(fps) and (";" in tc or "." in tc)


def fotogramas_completos(segundos: Fraction, fps: Fraction) -> int:
    """Fotogramas enteros que caben (hacia abajo): nunca pasa del final del archivo."""
    return math.floor(Fraction(segundos) * fps)


def segundos_a_fotogramas(segundos: Fraction, fps: Fraction) -> int:
    """Al fotograma más cercano (medio fotograma sube)."""
    return math.floor(Fraction(segundos) * fps + Fraction(1, 2))


def tc_a_fotogramas(tc: str, fps: Fraction) -> int:
    hh, mm, ss, ff = (int(p) for p in tc.replace(";", ":").replace(".", ":").split(":"))
    base = round(fps)
    total = (hh * 3600 + mm * 60 + ss) * base + ff
    caidos = _DROP.get(fps, 0) if tc_es_drop(tc, fps) else 0
    if caidos:
        minutos = hh * 60 + mm
        total -= caidos * (minutos - minutos // 10)
    return total


def fotogramas_a_tc(n: int, fps: Fraction) -> str:
    base = round(fps)
    caidos = _DROP.get(fps, 0)
    if caidos:
        por_10min = 600 * base - 9 * caidos
        por_min = 60 * base - caidos
        decenas, resto = divmod(n, por_10min)
        n += 9 * caidos * decenas
        if resto > caidos:
            n += caidos * ((resto - caidos) // por_min)
    ff = n % base
    segundos = n // base
    sep = ";" if caidos else ":"
    return f"{segundos // 3600:02d}:{segundos // 60 % 60:02d}:{segundos % 60:02d}{sep}{ff:02d}"


def fotogramas_a_fraccion(n: int, fps: Fraction) -> str:
    """Tiempo racional de FCPXML: '1001/30000s', '10s', '0s'."""
    segundos = Fraction(n) / fps
    if segundos.denominator == 1:
        return f"{segundos.numerator}s"
    return f"{segundos.numerator}/{segundos.denominator}s"


def fps_desde_texto(texto: str | None) -> Fraction | None:
    """'30000/1001' o '25' de ffprobe; None si no es válido ('0/0', vacío)."""
    try:
        valor = Fraction(texto or "")
    except (ValueError, ZeroDivisionError):
        return None
    return valor if valor > 0 else None
