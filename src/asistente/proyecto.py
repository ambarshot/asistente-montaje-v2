"""Crear y abrir proyectos, y la lista de recientes."""

import ctypes
import json
import logging
import os
from datetime import datetime
from pathlib import Path

from asistente import bd
from asistente.idiomas import idioma_actual, idiomas_disponibles, t, t_en
from asistente.nombres import nombre_seguro
from asistente.plantillas import Plantilla, plantilla_desde_dict
from asistente.rutas import carpeta_datos
from asistente.trabajos import ErrorParaUsuario

registro = logging.getLogger(__name__)

TIPOS_TRABAJO = ("reel", "videoclip", "evento", "entrevista", "cortometraje")
CARPETAS_FIJAS = ("XML", "_asistente")
MAX_RECIENTES = 10
PENDIENTES = ("en_marcha", "cancelada", "interrumpida")


def es_proyecto(ruta: Path) -> bool:
    return bd.ruta_bd(ruta).is_file()


def _ocultar(ruta: Path) -> None:
    if os.name == "nt":
        ctypes.windll.kernel32.SetFileAttributesW(str(ruta), 0x2)  # FILE_ATTRIBUTE_HIDDEN


def crear_proyecto(padre: Path, nombre: str, tipo: str, plantilla: Plantilla) -> Path:
    if tipo not in TIPOS_TRABAJO:
        raise ErrorParaUsuario(t("proyecto.tipo-no-valido"), t("servidor.tipo", tipo=tipo))
    nombre = nombre_seguro(nombre)
    ruta = Path(padre) / nombre
    if es_proyecto(ruta):
        return ruta
    if ruta.exists():
        raise ErrorParaUsuario(
            t("proyecto.carpeta-existe"), str(ruta))
    idioma = idioma_actual()
    try:
        for carpeta in (*CARPETAS_FIJAS, t_en(idioma, "carpetas.informes"), *plantilla.carpetas_a_crear()):
            (ruta / carpeta).mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise ErrorParaUsuario(t("proyecto.no-creado"), str(error)) from error
    _ocultar(ruta / "_asistente")
    con = bd.abrir_bd(ruta)
    try:
        for clave, valor in (("nombre", nombre), ("tipo_trabajo", tipo),
                             ("idioma_carpetas", idioma),
                             ("creado", datetime.now().isoformat(timespec="seconds")),
                             ("plantilla", json.dumps(plantilla.a_dict(), ensure_ascii=False))):
            bd.poner_dato(con, clave, valor)
    finally:
        con.close()
    return ruta


def plantilla_del_proyecto(con) -> Plantilla:
    """La copia guardada al crear el proyecto: editar la plantilla después no cambia nada aquí."""
    return plantilla_desde_dict(json.loads(bd.leer_dato(con, "plantilla")), de_serie=False,
                                idioma=idioma_carpetas(con))


def idioma_carpetas(con) -> str:
    """Los proyectos anteriores a la elección de idioma usan sus nombres originales en español."""
    guardado = bd.leer_dato(con, "idioma_carpetas")
    return guardado if guardado in idiomas_disponibles() else "es"


def idioma_del_proyecto(ruta: Path) -> str:
    if not es_proyecto(ruta):
        return idioma_actual()
    con = bd.abrir_bd_lectura(ruta)
    try:
        return idioma_carpetas(con)
    finally:
        con.close()


def carpeta_del_proyecto(ruta: Path, clase: str, con=None) -> Path:
    idioma = idioma_carpetas(con) if con is not None else idioma_del_proyecto(ruta)
    return Path(ruta) / t_en(idioma, f"carpetas.{clase}")


def abrir_proyecto(ruta: Path) -> dict:
    ruta = Path(ruta)
    if not es_proyecto(ruta):
        raise ErrorParaUsuario(t("proyecto.no-es-proyecto"), str(ruta))
    con = bd.abrir_bd_lectura(ruta)
    try:
        importaciones = [dict(f) for f in con.execute(
            "SELECT id, creada, modo, estado FROM importaciones ORDER BY id")]
        pendiente = next((i["id"] for i in reversed(importaciones) if i["estado"] in PENDIENTES), None)
        return {"ruta": str(ruta), "nombre": bd.leer_dato(con, "nombre"),
                "tipo": bd.leer_dato(con, "tipo_trabajo"), "plantilla": plantilla_del_proyecto(con).nombre,
                "importaciones": importaciones, "pendiente": pendiente, "idioma_carpetas": idioma_carpetas(con)}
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
