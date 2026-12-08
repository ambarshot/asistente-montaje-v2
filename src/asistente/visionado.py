"""Visionado (Fase 8): los clips con su nota y la del parte, la hoja Excel de ida y vuelta, y el flujo
«revisar el parte → usarlo». Lógica sin interfaz; el servidor solo la llama."""

import io
import shutil
from pathlib import Path

from asistente.cruce_parte import cruzar
from asistente.derivados import clave
from asistente.notas import NOTAS_VALIDAS, guardar_parte, info_parte, poner_nota
from asistente.parte import leer_tabla, normalizar_valoracion, validar
from asistente.salida import guardar_seguro, ruta_libre

COLUMNAS_HOJA = ["Clip", "Duración", "Cámara", "Escena", "Plano", "Toma", "Nota del parte", "Notas del parte",
                 "Mi nota", "Comentario"]


def _duracion(segundos: float) -> str:
    s = int(round(segundos))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def filas_visionado(con, proyecto: Path, fichas: list) -> list[dict]:
    """Un vídeo por fila, en orden de rodaje."""
    info = info_parte(con, proyecto)
    filas = []
    for f in sorted((f for f in fichas if f.tipo == "video"), key=lambda f: (f.fecha, f.ruta.name.lower())):
        i = info.get(f.ruta)
        filas.append({"clip": clave(f.ruta, proyecto), "nombre": f.ruta.name, "duracion": _duracion(float(f.duracion)),
                      "camara": f.camara or "", "escena": i.escena if i else "", "plano": i.plano if i else "",
                      "toma": i.toma if i else "", "nota_parte": i.nota_parte if i else "",
                      "notas_parte": i.notas_parte if i else "", "nota": i.nota if i else "",
                      "de": ("tuya" if i.nota_manual else "parte") if i and i.nota else "",
                      "nota_manual": i.nota_manual if i else "", "comentario": i.comentario if i else ""})
    return filas


def escribir_hoja(ruta: Path, filas: list[dict]) -> Path:
    import openpyxl
    from openpyxl.styles import Font
    from openpyxl.worksheet.datavalidation import DataValidation

    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.title = "Visionado"
    hoja.append(COLUMNAS_HOJA)
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    for f in filas:
        hoja.append([f["nombre"], f["duracion"], f["camara"], f["escena"], f["plano"], f["toma"], f["nota_parte"],
                     f["notas_parte"], f["nota_manual"], f["comentario"]])
    lista = DataValidation(type="list", formula1='"buena,mala,dudosa"', allow_blank=True)
    hoja.add_data_validation(lista)
    lista.add(f"I2:I{max(2, len(filas) + 1)}")
    hoja.freeze_panes = "B2"
    for columna, ancho in zip("ABCDEFGHIJ", (18, 9, 12, 7, 7, 6, 12, 30, 10, 40)):
        hoja.column_dimensions[columna].width = ancho
    datos = io.BytesIO()
    libro.save(datos)
    guardar_seguro(Path(ruta), datos.getvalue())
    return Path(ruta)


def importar_hoja(con, proyecto: Path, fichas: list, ruta: Path) -> dict:
    """Solo lee «Mi nota» y «Comentario», por nombre de clip; lo demás de la hoja se ignora."""
    import openpyxl

    por_nombre = {f.ruta.name.lower(): f for f in fichas if f.tipo == "video"}
    actuales = info_parte(con, proyecto)
    libro = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
    try:
        filas = list(libro.worksheets[0].iter_rows(values_only=True))
    finally:
        libro.close()
    if not filas:
        return {"cambiadas": 0, "desconocidos": [], "avisos": ["La hoja está vacía."]}
    cabecera = [str(c or "").strip().lower() for c in filas[0]]
    try:
        i_clip, i_nota, i_coment = (cabecera.index(n.lower()) for n in ("Clip", "Mi nota", "Comentario"))
    except ValueError:
        return {"cambiadas": 0, "desconocidos": [], "avisos": ["No encuentro las columnas «Clip», «Mi nota» y "
                                                                "«Comentario». Usa la hoja que exporta la app."]}
    cambiadas, desconocidos, avisos = 0, [], []
    for numero, fila in enumerate(filas[1:], start=2):
        celda = lambda i: str(fila[i]).strip() if i < len(fila) and fila[i] is not None else ""  # noqa: E731
        nombre = celda(i_clip)
        if not nombre:
            continue
        f = por_nombre.get(nombre.lower())
        if f is None:
            desconocidos.append(nombre)
            continue
        texto = celda(i_nota)
        nota = normalizar_valoracion(texto)
        if texto and not nota:
            avisos.append(f"Fila {numero} ({nombre}): «{texto}» no es una nota (buena, mala o dudosa); la dejo igual.")
            continue
        antes = actuales.get(f.ruta)
        comentario = celda(i_coment)
        ahora = (antes.nota_manual, antes.comentario) if antes else ("", "")
        if ahora != (nota, comentario):
            poner_nota(con, proyecto, f.ruta, nota, comentario)
            cambiadas += 1
    return {"cambiadas": cambiadas, "desconocidos": desconocidos, "avisos": avisos}


def sincronizados(con, proyecto: Path) -> dict:
    """vídeo → sonidos con los que encajó de forma segura (para desempatar «Mono 03» si hay varios 003)."""
    salida: dict = {}
    for fila in con.execute("SELECT clip, referencia FROM sincronia WHERE estado = 'seguro'"):
        a, b = (Path(x) if Path(x).is_absolute() else Path(proyecto) / x for x in (fila["clip"], fila["referencia"]))
        salida.setdefault(a, set()).add(b)
        salida.setdefault(b, set()).add(a)
    return salida


def revisar_parte(ruta: Path, fichas: list, sincronizados: dict | None = None) -> dict:
    """Lee, valida y cruza el parte, sin guardar nada: lo que la pantalla enseña antes de «Usar este parte»."""
    filas = leer_tabla(Path(ruta))
    avisos = validar(filas)
    graves = [a for a in avisos if a.grave and a.fila == 0]
    cruce = cruzar(filas, fichas, sincronizados) if not graves else None
    if cruce:
        usadas = {e.fila.numero for e in cruce.emparejadas}
        avisos = [a for a in avisos if a.fila == 0 or a.fila in usadas]   # lo de otras jornadas no importa
        avisos += cruce.avisos
    return {"filas": len(filas) if not graves else 0,
            "emparejadas": [{"fila": e.fila.numero, "clip": e.video.ruta.name,
                             "sonido": e.sonido.ruta.name if e.sonido else "", "escena": e.fila.escena,
                             "plano": e.fila.plano, "toma": e.fila.toma, "valoracion": e.fila.valoracion,
                             "dudoso": e.fila.dudoso} for e in (cruce.emparejadas if cruce else [])],
            "ignoradas": cruce.ignoradas if cruce else 0,
            "avisos": [{"fila": a.fila, "texto": a.texto, "grave": a.grave} for a in avisos],
            "graves": any(a.grave and a.fila == 0 for a in avisos), "_cruce": cruce}


def usar_parte(con, proyecto: Path, ruta: Path, fichas: list, sincronizados: dict | None = None) -> dict:
    """Guarda las notas del parte (sin tocar las tuyas) y deja una copia de la tabla en Documentos\\Partes."""
    revision = revisar_parte(ruta, fichas, sincronizados)
    cruce = revision.pop("_cruce")
    if revision["graves"] or cruce is None:
        return {**revision, "guardadas": 0}
    guardadas = guardar_parte(con, proyecto, cruce)
    carpeta = Path(proyecto) / "Documentos" / "Partes"
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / Path(ruta).name
    if Path(ruta).resolve() != destino.resolve():
        destino = ruta_libre(carpeta, Path(ruta).name) if destino.exists() else destino
        shutil.copy2(ruta, destino)
    return {**revision, "guardadas": guardadas, "copia": str(destino)}


__all__ = ["COLUMNAS_HOJA", "NOTAS_VALIDAS", "filas_visionado", "escribir_hoja", "importar_hoja", "revisar_parte",
           "usar_parte", "sincronizados"]
