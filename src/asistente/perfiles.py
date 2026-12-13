"""Qué pasos de Preparar vienen encendidos según el tipo de trabajo, y lo que eligió el montador."""

import copy
import json

from asistente import bd

_CON_PROXIES = {"cfr": {"activo": True},
                "proxies": {"activo": True, "solo_pesados": True},
                "xml": {"activo": True, "dia": True, "camara": True}}
_BEATS = {"activo": False, "cada": 1, "tempo": "normal", "desplazar_ms": 0, "primer_tiempo": 1}
_VOZ = {"activo": False, "idioma": "es", "modelo": "auto"}
_ANALIZAR = {"activo": True, "nota_minima": 70}     # encendido en todos: nunca bloquea el XML
_CON_PROXIES = {"cfr": _CON_PROXIES["cfr"], "proxies": _CON_PROXIES["proxies"],
                "sincronizar": {"activo": True, "compactar": False}, "beats": _BEATS, "transcribir": _VOZ,
                "analizar": _ANALIZAR, "xml": _CON_PROXIES["xml"]}
_SIN_PROXIES = {**_CON_PROXIES, "proxies": {"activo": False, "solo_pesados": True}}
_CON_BEATS = {**_CON_PROXIES, "beats": {**_BEATS, "activo": True}}
_CON_VOZ = {"transcribir": {**_VOZ, "activo": True}}

# Transcribir: encendido donde se habla (entrevista, corto, reel); en videoclip y evento casi todo es música.
PERFILES = {"reel": {**_CON_BEATS, **_CON_VOZ}, "videoclip": _CON_BEATS, "evento": _CON_PROXIES,
            "entrevista": {**_SIN_PROXIES, **_CON_VOZ}, "cortometraje": {**_CON_PROXIES, **_CON_VOZ}}
PERFIL_POR_DEFECTO = "cortometraje"


def idioma_de_voz(con) -> str:
    """El idioma del proyecto (los antiguos no lo guardan: eran todos en español)."""
    idioma = (bd.leer_dato(con, "idioma_carpetas") if con is not None else None) or "es"
    return idioma if idioma in ("es", "en") else "es"


def pasos_del_proyecto(con, tipo: str | None) -> dict:
    """El perfil del tipo con lo guardado la última vez encima (lo guardado manda)."""
    pasos = copy.deepcopy(PERFILES.get(tipo or "", PERFILES[PERFIL_POR_DEFECTO]))
    pasos["transcribir"]["idioma"] = idioma_de_voz(con)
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
