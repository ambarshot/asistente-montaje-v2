"""Visionado (Fase 8): los clips con su nota y la del parte, la hoja Excel de ida y vuelta, y el flujo
«revisar el parte → usarlo». Lógica sin interfaz; el servidor solo la llama."""

import io
import shutil
import zipfile
from pathlib import Path

from asistente.idiomas import idioma_actual, idiomas_disponibles, t, t_en
from asistente.cruce_parte import cruzar
from asistente.derivados import clave
from asistente.notas import NOTAS_VALIDAS, clips_con_parte, guardar_parte, info_parte, poner_nota, texto_nota
from asistente.parte import TablaIlegible, leer_tabla, normalizar_valoracion, validar
from asistente.proyecto import carpeta_del_proyecto, idioma_carpetas
from asistente.trabajos import ErrorParaUsuario
from asistente.salida import guardar_seguro, ruta_libre

COLUMNAS_HOJA = ["visionado.clip", "visionado.duracion", "visionado.camara", "visionado.escena", "visionado.plano", "visionado.toma", "visionado.nota-parte", "visionado.notas-parte",
                 "visionado.mi-nota", "visionado.comentario"]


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
                      "toma": i.toma if i else "", "nota_parte": (t("visionado.solo-imagen") if i.solo_imagen else i.nota_parte) if i else "",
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
    hoja.title = t("visionado.hoja")
    hoja.append([t(columna) for columna in COLUMNAS_HOJA])
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    repetidos = {f["nombre"].lower() for f in filas if sum(g["nombre"].lower() == f["nombre"].lower() for g in filas) > 1}
    for f in filas:
        nombre = f["clip"] if f["nombre"].lower() in repetidos else f["nombre"]   # C0001 de dos cámaras
        hoja.append([nombre, f["duracion"], f["camara"], f["escena"], f["plano"], f["toma"],
                     texto_nota(f["nota_parte"]), f["notas_parte"], texto_nota(f["nota_manual"]), f["comentario"]])
    opciones = ",".join(texto_nota(nota) for nota in NOTAS_VALIDAS if nota)
    lista = DataValidation(type="list", formula1=f'"{opciones}"', allow_blank=True)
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

    videos = [f for f in fichas if f.tipo == "video"]
    por_nombre = {clave(f.ruta, proyecto).lower(): f for f in videos}
    for f in videos:
        if sum(g.ruta.name.lower() == f.ruta.name.lower() for g in videos) == 1:
            por_nombre[f.ruta.name.lower()] = f
    actuales = info_parte(con, proyecto)
    try:
        libro = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
        try:
            filas = list(libro.worksheets[0].iter_rows(values_only=True))
        finally:
            libro.close()
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as error:
        raise ErrorParaUsuario(t("visionado.excel-invalido", name=Path(ruta).name), str(ruta)) from error
    if not filas:
        return {"cambiadas": 0, "desconocidos": [], "avisos": [t("visionado.hoja-vacia")]}
    cabecera = [str(c or "").strip().casefold() for c in filas[0]]

    def indice(clave_columna):
        variantes = {t_en(idioma, clave_columna).casefold() for idioma in idiomas_disponibles()}
        return next(i for i, texto in enumerate(cabecera) if texto in variantes)

    try:
        i_clip = indice("visionado.clip")
        i_nota = indice("visionado.mi-nota")
        i_coment = indice("visionado.comentario")
    except StopIteration:
        return {"cambiadas": 0, "desconocidos": [], "avisos": [t("visionado.sin-columnas")]}
    cambiadas, desconocidos, avisos, quitadas = 0, [], [], 0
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
            avisos.append(t("visionado.nota-no-valida", numero=numero, nombre=nombre, texto=texto))
            continue
        antes = actuales.get(f.ruta)
        comentario = celda(i_coment)
        ahora = (antes.nota_manual, antes.comentario) if antes else ("", "")
        if ahora != (nota, comentario):
            poner_nota(con, proyecto, f.ruta, nota, comentario)
            cambiadas += 1
            quitadas += bool(ahora[0] and not nota)
    if quitadas:
        avisos.append(t("visionado.notas-quitadas", quitadas=quitadas))
    return {"cambiadas": cambiadas, "desconocidos": desconocidos, "avisos": avisos}


def exportar_hoja(con, proyecto: Path, fichas: list) -> Path:
    """La hoja de visionado en Documentos. Si la de la última vez se ha tocado en Excel (puede tener notas sin
    traer), no se pisa: se crea otra al lado."""
    import json
    from asistente import bd
    nombre = bd.leer_dato(con, "nombre") or Path(proyecto).name
    carpeta = carpeta_del_proyecto(proyecto, "documentos", con)
    ruta = carpeta / t("visionado.ruta-hoja", nombre=nombre)
    try:
        anterior = json.loads(bd.leer_dato(con, "hoja_visionado") or "{}")
    except ValueError:
        anterior = {}
    ultima = Path(anterior.get("ruta", ""))
    if (anterior.get("ruta") and ultima.parent == carpeta and ultima.exists()
            and anterior.get("idioma", "es") == idioma_actual() and anterior.get("mtime") == ultima.stat().st_mtime_ns):
        ruta = ultima                                 # la de la última vez, sin tocar: se rehace esa
    elif ruta.exists() and (anterior.get("ruta") != str(ruta) or anterior.get("mtime") != ruta.stat().st_mtime_ns):
        ruta = ruta_libre(carpeta, ruta.name)
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        escribir_hoja(ruta, filas_visionado(con, proyecto, fichas))
    except PermissionError as error:
        raise ErrorParaUsuario(t("visionado.hoja-abierta")) from error
    bd.poner_dato(con, "hoja_visionado", json.dumps({"ruta": str(ruta), "mtime": ruta.stat().st_mtime_ns,
                                                  "idioma": idioma_actual()}))
    return ruta


def sincronizados(con, proyecto: Path) -> dict:
    """vídeo → sonidos con los que encajó de forma segura (para desempatar «Mono 03» si hay varios 003)."""
    salida: dict = {}
    for fila in con.execute("SELECT clip, referencia FROM sincronia WHERE estado = 'seguro'"):
        a, b = (Path(x) if Path(x).is_absolute() else Path(proyecto) / x for x in (fila["clip"], fila["referencia"]))
        salida.setdefault(a, set()).add(b)
        salida.setdefault(b, set()).add(a)
    return salida


def revisar_parte(ruta: Path, fichas: list, sincronizados: dict | None = None,
                  con_parte: set | None = None) -> dict:
    """Lee, valida y cruza el parte, sin guardar nada: lo que la pantalla enseña antes de «Usar este parte».
    `con_parte`: clips que ya tienen datos de otro parte (para decir cuántos se quedan o se perderían).
    Lanza `ErrorParaUsuario` si el archivo no se puede leer."""
    try:
        filas = leer_tabla(Path(ruta))
    except TablaIlegible as error:
        raise ErrorParaUsuario(str(error), str(ruta)) from error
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
            "graves": any(a.grave and a.fila == 0 for a in avisos), "_cruce": cruce,
            "de_otro_parte": len((con_parte or set()) - {e.video.ruta for e in (cruce.emparejadas if cruce else [])})}


def usar_parte(con, proyecto: Path, ruta: Path, fichas: list, sincronizados: dict | None = None,
               sustituir: bool = False) -> dict:
    """Guarda las notas del parte (sin tocar las tuyas; sin `sustituir`, lo de otras jornadas se queda) y
    deja una copia de la tabla en Documentos\\Partes."""
    revision = revisar_parte(ruta, fichas, sincronizados, clips_con_parte(con, proyecto))
    cruce = revision.pop("_cruce")
    if revision["graves"] or cruce is None:
        return {**revision, "guardadas": 0}
    guardadas = guardar_parte(con, proyecto, cruce, sustituir)
    carpeta = carpeta_del_proyecto(proyecto, "documentos", con) / t_en(idioma_carpetas(con), "carpetas.partes")
    destino = carpeta / Path(ruta).name
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        datos = Path(ruta).read_bytes()
        iguales = [x for x in carpeta.glob(f"{Path(ruta).stem}*{Path(ruta).suffix}") if x.read_bytes() == datos]
        if iguales:
            destino = iguales[0]                       # el mismo parte otra vez: no se copia de nuevo
        elif Path(ruta).resolve() != destino.resolve():
            destino = ruta_libre(carpeta, Path(ruta).name) if destino.exists() else destino
            shutil.copy2(ruta, destino)
    except OSError:
        destino = None                                 # las notas ya están guardadas; la copia es un extra
    return {**revision, "guardadas": guardadas, "copia": str(destino) if destino else ""}


__all__ = ["COLUMNAS_HOJA", "NOTAS_VALIDAS", "filas_visionado", "escribir_hoja", "importar_hoja", "revisar_parte",
           "usar_parte", "sincronizados", "exportar_hoja"]
