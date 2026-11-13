"""Qué pasos de Preparar vienen encendidos según el tipo de trabajo, y lo que eligió el montador."""

import copy
import json

from asistente import bd

_CON_PROXIES = {"cfr": {"activo": True},
                "proxies": {"activo": True, "solo_pesados": True},
                "xml": {"activo": True, "dia": True, "camara": True}}
_BEATS = {"activo": False, "cada": 1, "tempo": "normal", "desplazar_ms": 0, "primer_tiempo": 1}
_CON_PROXIES = {"cfr": _CON_PROXIES["cfr"], "proxies": _CON_PROXIES["proxies"],
                "sincronizar": {"activo": True, "compactar": False}, "beats": _BEATS, "xml": _CON_PROXIES["xml"]}
_SIN_PROXIES = {**_CON_PROXIES, "proxies": {"activo": False, "solo_pesados": True}}
_CON_BEATS = {**_CON_PROXIES, "beats": {**_BEATS, "activo": True}}

PERFILES = {"reel": _CON_BEATS, "videoclip": _CON_BEATS, "evento": _CON_PROXIES,
            "entrevista": _SIN_PROXIES, "cortometraje": _CON_PROXIES}
PERFIL_POR_DEFECTO = "cortometraje"


def pasos_del_proyecto(con, tipo: str | None) -> dict:
    """El perfil del tipo con lo guardado la última vez encima (lo guardado manda)."""
    pasos = copy.deepcopy(PERFILES.get(tipo or "", PERFILES[PERFIL_POR_DEFECTO]))
    try:
        guardados = json.loads(bd.leer_dato(con, "pasos") or "{}")
    except ValueError:
        guardados = {}
    for id_, ajustes in guardados.items():
        if id_ in pasos and isinstance(ajustes, dict):
            pasos[id_].update(ajustes)
    return pasos


def guardar_pasos(con, pasos: dict) -> None:
    bd.poner_dato(con, "pasos", json.dumps(pasos, ensure_ascii=False))
