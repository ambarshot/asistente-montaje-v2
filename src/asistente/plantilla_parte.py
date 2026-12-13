"""Plantilla del parte de script (CSV y Excel) y el prompt para la IA del montador (Fase 8).

La app no usa ninguna IA: el montador copia `PROMPT`, lo pega en ChatGPT, Claude u otra, junto con las
fotos o el PDF del parte, y la tabla que le devuelve la importa aquí.
"""

import csv
import io
from pathlib import Path

from asistente.idiomas import idioma_actual, t, t_en
from asistente.notas import texto_nota
from asistente.parte import COLUMNAS
from asistente.salida import guardar_seguro

EJEMPLO = [
    ["1", "22/04/2026", "3", "24", "1", "A", "C0341", "080101-002", "", "mala", "buena", "mala",
     "Ruido de avión", ""],
    ["1", "22/04/2026", "3", "24", "2", "A", "C0342", "080101-003", "", "buena", "buena", "buena", "", ""],
    ["1", "22/04/2026", "3", "25", "1", "A", "C0343", "", "", "mala", "", "", "Se equivoca de frase",
     "La toma puede ser 1 o 7"],
]

COLUMNAS_EN = ["day", "date", "scene", "shot", "take", "camera", "clip", "sound", "timecode",
               "rating", "image", "audio", "notes", "uncertain"]


def _columnas() -> list[str]:
    return COLUMNAS_EN if idioma_actual() == "en" else COLUMNAS


def prompt() -> str:
    return t("plantilla_parte.prompt", columnas=";".join(_columnas()))


PROMPT = t_en("es", "plantilla_parte.prompt", columnas=";".join(COLUMNAS))


def _filas() -> list[list[str]]:
    if idioma_actual() == "es":
        return [COLUMNAS] + EJEMPLO
    filas = [fila.copy() for fila in EJEMPLO]
    for fila in filas:
        fila[1] = "2026-04-22"
        fila[9:12] = [texto_nota(nota) for nota in fila[9:12]]
    filas[0][12] = t("plantilla_parte.ejemplo-ruido")
    filas[2][12] = t("plantilla_parte.ejemplo-frase")
    filas[2][13] = t("plantilla_parte.ejemplo-toma")
    return [_columnas(), *filas]


def plantilla_csv(ruta: Path) -> Path:
    """CSV con «;» y BOM (Excel en español lo abre bien), cabecera y tres filas de ejemplo."""
    salida = io.StringIO()
    csv.writer(salida, delimiter=";", lineterminator="\r\n").writerows(_filas())
    guardar_seguro(Path(ruta), ("﻿" + salida.getvalue()).encode("utf-8"))
    return Path(ruta)


def plantilla_xlsx(ruta: Path) -> Path:
    """Excel con la tabla (hoja «Parte») y otra hoja con las instrucciones (el mismo texto del prompt)."""
    import openpyxl
    from openpyxl.styles import Font

    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.title = t("plantilla_parte.hoja")
    for fila in _filas():
        hoja.append(fila)
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    hoja.freeze_panes = "A2"
    for columna, ancho in zip("ABCDEFGHIJKLMN", (8, 11, 7, 6, 6, 7, 10, 18, 12, 10, 8, 8, 28, 28)):
        hoja.column_dimensions[columna].width = ancho
    ayuda = libro.create_sheet(t("plantilla_parte.ayuda"))
    for linea in prompt().splitlines():
        ayuda.append([linea])
    ayuda.column_dimensions["A"].width = 120
    datos = io.BytesIO()
    libro.save(datos)
    guardar_seguro(Path(ruta), datos.getvalue())
    return Path(ruta)


__all__ = ["PROMPT", "EJEMPLO", "plantilla_csv", "plantilla_xlsx"]
