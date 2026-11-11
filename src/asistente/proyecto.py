"""Crear y abrir proyectos, y la lista de recientes."""

import ctypes
import json
import logging
import os
from datetime import datetime
from pathlib import Path

from asistente import bd
from asistente.nombres import nombre_seguro
from asistente.plantillas import Plantilla, plantilla_desde_dict
from asistente.rutas import carpeta_datos
from asistente.trabajos import ErrorParaUsuario

registro = logging.getLogger(__name__)

TIPOS_TRABAJO = ("reel", "videoclip", "evento", "entrevista", "cortometraje")
CARPETAS_FIJAS = ("XML", "Informes", "_asistente")
MAX_RECIENTES = 10
PENDIENTES = ("en_marcha", "cancelada", "interrumpida")


def es_proyecto(ruta: Path) -> bool:
    return bd.ruta_bd(ruta).is_file()


def _ocultar(ruta: Path) -> None:
    if os.name == "nt":
        ctypes.windll.kernel32.SetFileAttributesW(str(ruta), 0x2)  # FILE_ATTRIBUTE_HIDDEN


def crear_proyecto(padre: Path, nombre: str, tipo: str, plantilla: Plantilla) -> Path:
    if tipo not in TIPOS_TRABAJO:
        raise ErrorParaUsuario("Elige un tipo de trabajo de la lista.", f"Tipo: {tipo}")
    nombre = nombre_seguro(nombre)
    ruta = Path(padre) / nombre
    if es_proyecto(ruta):
        return ruta
    if ruta.exists():
        raise ErrorParaUsuario(
            "Ya existe una carpeta con ese nombre y no es un proyecto del asistente. "
            "Elige otro nombre u otro sitio.", str(ruta))
    try:
        for carpeta in (*CARPETAS_FIJAS, *plantilla.carpetas_a_crear()):
            (ruta / carpeta).mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise ErrorParaUsuario("No he podido crear la carpeta del proyecto. "
                               "Comprueba que el disco está conectado y tienes permiso.", str(error)) from error
    _ocultar(ruta / "_asistente")
    con = bd.abrir_bd(ruta)
    try:
        for clave, valor in (("nombre", nombre), ("tipo_trabajo", tipo),
                             ("creado", datetime.now().isoformat(timespec="seconds")),
                             ("plantilla", json.dumps(plantilla.a_dict(), ensure_ascii=False))):
            bd.poner_dato(con, clave, valor)
    finally:
        con.close()
    return ruta


def plantilla_del_proyecto(con) -> Plantilla:
    """La copia guardada al crear el proyecto: editar la plantilla después no cambia nada aquí."""
    return plantilla_desde_dict(json.loads(bd.leer_dato(con, "plantilla")), de_serie=False)


def abrir_proyecto(ruta: Path) -> dict:
    ruta = Path(ruta)
    if not es_proyecto(ruta):
        raise ErrorParaUsuario("Esta carpeta no es un proyecto del asistente. "
                               "Elige la carpeta del proyecto (la que tiene dentro XML e Informes).", str(ruta))
    con = bd.abrir_bd(ruta)
    try:
        importaciones = [dict(f) for f in con.execute(
            "SELECT id, creada, modo, estado FROM importaciones ORDER BY id")]
        pendiente = next((i["id"] for i in reversed(importaciones) if i["estado"] in PENDIENTES), None)
        return {"ruta": str(ruta), "nombre": bd.leer_dato(con, "nombre"),
                "tipo": bd.leer_dato(con, "tipo_trabajo"), "plantilla": plantilla_del_proyecto(con).nombre,
                "importaciones": importaciones, "pendiente": pendiente}
    finally:
        con.close()


def _archivo_recientes() -> Path:
    return carpeta_datos() / "recientes.json"


def recientes() -> list[dict]:
    try:
        lista = json.loads(_archivo_recientes().read_text(encoding="utf-8"))
        return [r for r in lista if isinstance(r, dict) and es_proyecto(Path(r.get("ruta", "")))]
    except (OSError, ValueError):
        return []


def anotar_reciente(ruta: Path) -> None:
    ruta = Path(ruta)
    try:
        nombre = abrir_proyecto(ruta)["nombre"]
    except ErrorParaUsuario:
        return
    lista = [r for r in recientes() if os.path.normcase(r["ruta"]) != os.path.normcase(str(ruta))]
    lista.insert(0, {"ruta": str(ruta), "nombre": nombre, "abierto": datetime.now().isoformat(timespec="seconds")})
    try:
        _archivo_recientes().write_text(json.dumps(lista[:MAX_RECIENTES], ensure_ascii=False, indent=2),
                                        encoding="utf-8")
    except OSError as error:
        registro.warning("No he podido guardar los recientes: %s", error)
