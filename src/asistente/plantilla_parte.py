"""Plantilla del parte de script (CSV y Excel) y el prompt para la IA del montador (Fase 8).

La app no usa ninguna IA: el montador copia `PROMPT`, lo pega en ChatGPT, Claude u otra, junto con las
fotos o el PDF del parte, y la tabla que le devuelve la importa aquí.
"""

import csv
import io
from pathlib import Path

from asistente.parte import COLUMNAS
from asistente.salida import guardar_seguro

EJEMPLO = [
    ["1", "22/04/2026", "3", "24", "1", "A", "C0341", "080101-002", "", "mala", "buena", "mala",
     "Ruido de avión", ""],
    ["1", "22/04/2026", "3", "24", "2", "A", "C0342", "080101-003", "", "buena", "buena", "buena", "", ""],
    ["1", "22/04/2026", "3", "25", "1", "A", "C0343", "", "", "mala", "", "", "Se equivoca de frase",
     "La toma puede ser 1 o 7"],
]

PROMPT = f"""Te paso fotos o un PDF de un parte de script de rodaje (está escrito a mano). Quiero que me devuelvas un ARCHIVO de Excel (.xlsx) descargable, no texto en el chat. Sin código y sin explicaciones: solo el archivo.

El archivo .xlsx tiene una sola hoja llamada «Parte». En la fila 1, EXACTAMENTE estas columnas, una por celda y en este orden (escritas así, en minúsculas):

{";".join(COLUMNAS)}

Debajo, una fila por toma.

Qué va en cada columna:
- jornada: número o nombre de la jornada de rodaje (el parte puede tener varias jornadas, cada una \
rellenada por una persona distinta: inclúyelas todas).
- fecha: la de esa jornada, como DD/MM/AAAA.
- escena, plano, toma: tal como estén escritos (por ejemplo 3, 24A, 2).
- camara: la cámara (A, B…), si consta.
- clip: el nombre del archivo de vídeo (por ejemplo C0341), si consta.
- sonido: el nombre del archivo de sonido tal como esté escrito (por ejemplo MONO-080101-002, Mono 07). \
Si no hay, déjalo vacío.
- tc: el timecode de entrada, si consta.
- valoracion: buena, mala o dudosa (solo una de esas tres palabras, o vacío si no se valora).
- imagen y audio: buena, mala o dudosa por separado, si el parte las distingue (por ejemplo, \
«vídeo ✓ audio ✗» → imagen buena, audio mala, y valoracion mala).
- notas: las observaciones de esa toma, copiadas.
- dudoso: qué no has podido leer bien en esa fila. Vacío si todo se lee bien.

Reglas:
1. No inventes nada. Si algo no se lee o no está, deja la celda vacía y explica en «dudoso» qué falta \
o qué no se lee. Es mejor una celda vacía que un dato inventado.
2. Una fila por toma. Incluye todas las tomas de todas las páginas y jornadas, también las que \
parezcan de otros clips.
3. «Lo mismo que arriba» (flechas ↓, comillas '' o 〃, rayas, «id.»): escribe el valor que se repite.
4. Tachones y números corregidos encima: pon el valor corregido. Si dudas cuál es, ponlo en «dudoso».
5. Valoraciones: BUENA, OK, ✓, un círculo, subrayado o resaltado en amarillo → buena (salvo que el parte \
diga otra cosa). MALA, ✗, NG → mala. «?» → dudosa.
6. Si una columna no existe en el parte (por ejemplo no hay sonido o no hay escena), déjala vacía en \
todas las filas, pero mantenla.
7. Devuélveme el archivo .xlsx para descargar. No escribas código (ni Python ni otro) ni me expliques cómo hacerlo: crea el archivo tú.
8. Si no puedes crear archivos, devuélveme la misma tabla como texto CSV separado por punto y coma (;), con la fila de nombres de columna primero, dentro de un único bloque de código. Nada más: ni texto antes ni después.
"""


def _filas() -> list[list[str]]:
    return [COLUMNAS] + EJEMPLO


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
    hoja.title = "Parte"
    for fila in _filas():
        hoja.append(fila)
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    hoja.freeze_panes = "A2"
    for columna, ancho in zip("ABCDEFGHIJKLMN", (8, 11, 7, 6, 6, 7, 10, 18, 12, 10, 8, 8, 28, 28)):
        hoja.column_dimensions[columna].width = ancho
    ayuda = libro.create_sheet("Cómo rellenarlo")
    for linea in PROMPT.splitlines():
        ayuda.append([linea])
    ayuda.column_dimensions["A"].width = 120
    datos = io.BytesIO()
    libro.save(datos)
    guardar_seguro(Path(ruta), datos.getvalue())
    return Path(ruta)


__all__ = ["PROMPT", "EJEMPLO", "plantilla_csv", "plantilla_xlsx"]
