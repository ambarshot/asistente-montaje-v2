"""Informe de cada importación: HTML para leer y CSV para abrir en Excel, en `Proyecto\\Informes`."""

import csv
import io
import json
from datetime import datetime
from html import escape
from pathlib import Path

from asistente import bd
from asistente.proyecto import plantilla_del_proyecto
from asistente.rutas import ruta_recurso
from asistente.salida import guardar_seguro, ruta_libre

CLASES = {"video": "Vídeo", "audio": "Sonido", "foto": "Foto", "documento": "Documento",
          "auxiliar": "Acompaña a un clip", "sistema": "Archivo de la tarjeta", "revisar": "Revisar"}
ESTADOS = {"verificado": "Copiado y verificado", "repetido": "Repetido (no se copia)",
           "pendiente": "Pendiente", "error": "Error"}

_CSS = """
body { margin: 0; background: var(--color-paper); color: var(--color-ink); font-family: var(--font-body);
       font-size: var(--text-md); line-height: 1.5; }
main { max-width: var(--ancho-contenido); margin: 0 auto; padding: var(--space-xl) var(--space-lg); }
h1 { font-size: var(--text-display-s); font-weight: var(--display-weight); margin: 0 0 var(--space-xs); }
h2 { font-size: var(--text-section); margin: var(--space-xl) 0 var(--space-sm); }
p, li { color: var(--color-ink-2); }
.ok { color: var(--color-success); } .mal { color: var(--color-error); }
.dato { color: var(--color-muted); font-size: var(--text-sm); }
table { border-collapse: collapse; width: 100%; font-size: var(--text-sm); }
th, td { text-align: left; padding: var(--space-2xs) var(--space-xs); border-bottom: var(--rule-hair) solid var(--color-rule);
         vertical-align: top; word-break: break-all; }
th { color: var(--color-muted); font-weight: 600; }
"""


def tamano_legible(n: int) -> str:
    for unidad, tope in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if n >= tope:
            return f"{n / tope:.1f} {unidad}".replace(".", ",")
    return f"{n} bytes"


def _plural(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


def _lista(elementos: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{escape(e)}</li>" for e in elementos) + "</ul>"


def _tabla(cabecera: list[str], filas: list[list[str]]) -> str:
    th = "".join(f"<th scope=\"col\">{escape(c)}</th>" for c in cabecera)
    cuerpo = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in fila) + "</tr>" for fila in filas)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{cuerpo}</tbody></table>"


def escribir_informe(proyecto: Path, importacion: int, incidencias: list[str]) -> tuple[Path, Path]:
    proyecto = Path(proyecto)
    con = bd.abrir_bd(proyecto)
    try:
        imp = dict(con.execute("SELECT * FROM importaciones WHERE id = ?", (importacion,)).fetchone())
        archivos = [dict(f) for f in con.execute(
            "SELECT * FROM archivos WHERE importacion_id = ? ORDER BY id", (importacion,))]
        nombre = bd.leer_dato(con, "nombre")
        plantilla = plantilla_del_proyecto(con).nombre
    finally:
        con.close()
    resumen = json.loads(imp["resumen"] or "{}")
    por_id = {a["id"]: a for a in archivos}
    verificados = [a for a in archivos if a["estado"] == "verificado"]
    repetidos = [a for a in archivos if a["estado"] == "repetido"]
    errores = [a for a in archivos if a["estado"] == "error"]
    pendientes = [a for a in archivos if a["estado"] == "pendiente"]
    donde_esta = imp["modo"] == "donde_esta"

    partes = [f"<h1>Informe de importación {importacion}</h1>",
              f"<p class=\"dato\">{escape(nombre or '')} · {escape(imp['creada'])} · Plantilla: {escape(plantilla)}</p>",
              "<h2>Resumen</h2><ul>"]
    if donde_esta:
        partes.append("<li>Material usado donde está: no se ha copiado nada.</li>")
    else:
        bytes_ = sum(a["tamano"] for a in verificados)
        partes.append(f"<li class=\"ok\">{_plural(len(verificados), 'archivo copiado y verificado', 'archivos copiados y verificados')} "
                      f"({tamano_legible(bytes_)}).</li>")
    partes.append(f"<li>{_plural(len(repetidos), 'repetido', 'repetidos')} (mismo contenido que otro: no se copia dos veces).</li>")
    partes.append(f"<li class=\"{'mal' if errores else 'ok'}\">{len(errores)} con errores.</li>")
    if pendientes:
        partes.append(f"<li>{_plural(len(pendientes), 'archivo pendiente', 'archivos pendientes')}: "
                      "pulsa Continuar para terminar la importación.</li>")
    if resumen.get("segundos") is not None:
        minutos, segundos = divmod(int(resumen["segundos"]), 60)
        partes.append(f"<li>Tiempo: {minutos} min {segundos} s.</li>")
    for clave, texto in (("camaras", "Cámaras"), ("dias", "Días de rodaje")):
        if resumen.get(clave):
            partes.append(f"<li>{texto}: {escape(', '.join(resumen[clave]))}.</li>")
    partes.append(f"<li>Carpetas de origen: {escape(', '.join(json.loads(imp['origenes'])))}.</li></ul>")
    partes.append("<p class=\"ok\"><strong>El material original no se ha modificado</strong>: "
                  "solo se ha abierto para leerlo.</p>")

    avisos = list(resumen.get("avisos") or [])
    if avisos:
        partes.append("<h2>Avisos</h2>" + _lista(avisos))
    revisar = list(resumen.get("incidencias") or []) + list(incidencias)
    if revisar:
        partes.append("<h2>Cosas a revisar</h2>" + _lista(revisar))
    if errores:
        partes.append("<h2>Errores</h2>"
                      f"<p class=\"mal\">⚠ {len(errores)} {'archivo no se ha' if len(errores) == 1 else 'archivos no se han'}"
                      " podido copiar. No formatees la tarjeta: solo están en el original. Cópialos a mano o vuelve"
                      " a importar esa tarjeta (solo se copiará lo que falta).</p>"
                      + _tabla(["Original", "Qué ha pasado"],
                                                  [[a["origen"], a["incidencia"] or ""] for a in errores]))
    if repetidos:
        filas = []
        for a in repetidos:
            bueno = por_id.get(a["repetido_de"])
            filas.append([a["origen"], bueno["origen"] if bueno else "(de una importación anterior)", a["destino"]])
        partes.append("<h2>Repetidos</h2>" + _tabla(["Archivo repetido", "Igual que", "Copia en el proyecto"], filas))
    partes.append("<h2>Todos los archivos</h2>" + _tabla(
        ["Original", "Copia", "Clase", "Tamaño", "Estado"],
        [[a["origen"], a["destino"], CLASES.get(a["clase"], a["clase"]), tamano_legible(a["tamano"]),
          ESTADOS.get(a["estado"], a["estado"])] for a in archivos]))

    tokens = ruta_recurso("web", "tokens.css").read_text(encoding="utf-8")
    html = (f"<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">"
            f"<title>Informe de importación {importacion} — {escape(nombre or '')}</title>"
            f"<style>{tokens}{_CSS}</style></head><body><main>{''.join(partes)}</main></body></html>")

    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    escritor.writerow(["Original", "Copia", "Clase", "Tamaño (bytes)", "Huella xxh64", "Estado", "Incidencia"])
    for a in archivos:
        escritor.writerow([a["origen"], a["destino"], CLASES.get(a["clase"], a["clase"]), a["tamano"],
                           a["huella"] or "", ESTADOS.get(a["estado"], a["estado"]), a["incidencia"] or ""])

    carpeta = proyecto / "Informes"
    carpeta.mkdir(parents=True, exist_ok=True)
    base = f"Importación {importacion} — {datetime.now():%Y-%m-%d %H-%M}"
    ruta_html = ruta_libre(carpeta, base + ".html")
    ruta_csv = ruta_libre(carpeta, ruta_html.stem + ".csv")
    guardar_seguro(ruta_html, html.encode("utf-8"))
    guardar_seguro(ruta_csv, salida.getvalue().encode("utf-8-sig"))
    return ruta_html, ruta_csv
