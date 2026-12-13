"""Cámara de los archivos derivados de otro (estabilizados, exportados, versiones…).

Un «C0363_stabilized.mp4» lo hace un programa a partir de «C0363.MP4»: no trae los datos de la cámara y, si
no se hace nada, acabaría con el nombre de su carpeta como cámara («SIN ESTABILIZAR»), con su propia
secuencia en «Por cámara». Aquí va con la cámara (y la fecha de rodaje) del original; sin original, a
«Cámara desconocida» y con aviso. Nunca el nombre de la carpeta.
"""

import dataclasses
import re

from asistente.fichas import Ficha, camara_por_carpeta
from asistente.idiomas import idioma_actual, t, t_en

CAMARA_DESCONOCIDA = "Cámara desconocida"
_SUFIJOS = (r"stabili[sz]ed|stab|estabilizad[oa]|edit|edited|editad[oa]|export|exported|exportad[oa]|final|"
            r"graded|cc|color|denoised?|dnr|render|rendered|copy|copia|v\d{1,2}")
_DERIVADO = re.compile(rf"^(?P<base>.+?)[ _\-.]+(?:{_SUFIJOS})$", re.IGNORECASE)
_PARECE_CLIP = re.compile(r"\d")   # «C0363», «IMG_0001», «GX010042»: los originales llevan número


def original_de(nombre: str) -> str | None:
    """El nombre base del original («C0363») si `nombre` parece un derivado suyo; si no, None."""
    tallo = nombre.rsplit(".", 1)[0] if "." in nombre else nombre
    encontrado = _DERIVADO.match(tallo)
    if not encontrado or not _PARECE_CLIP.search(encontrado["base"]):
        return None
    return encontrado["base"]


def nombre_camara(camara: str, idioma: str | None = None) -> str:
    clave = {"Sin cámara": "plantillas.sin-camara", CAMARA_DESCONOCIDA: "plantillas.camara-desconocida"}.get(camara)
    return t_en(idioma or idioma_actual(), clave) if clave else camara


def ajustar_derivados(fichas: list[Ficha], idioma_carpetas: str | None = None) -> tuple[list[Ficha], list[str]]:
    """Las mismas fichas, con los derivados en la cámara de su original (y su fecha, para que caigan en el
    mismo día). Devuelve también los avisos para el informe."""
    originales: dict[str, Ficha] = {}
    for f in fichas:
        if original_de(f.ruta.name) is None:
            originales.setdefault(f.ruta.stem.lower(), f)
    salida, avisos = [], []
    for f in fichas:
        base = original_de(f.ruta.name)
        if base is None:
            salida.append(f)
            continue
        original = originales.get(base.lower())
        if original is not None:
            salida.append(dataclasses.replace(f, camara=original.camara, fecha=original.fecha))
        elif f.camara == camara_por_carpeta(f.ruta):        # sin datos de cámara: solo tenía el de la carpeta
            salida.append(dataclasses.replace(f, camara=CAMARA_DESCONOCIDA))
            avisos.append(t("camaras.derivado-sin-original", archivo=f.ruta.name, base=base,
                            camara=nombre_camara(CAMARA_DESCONOCIDA, idioma_carpetas)))
        else:
            salida.append(f)
    return salida, avisos


__all__ = ["CAMARA_DESCONOCIDA", "ajustar_derivados", "original_de"]
