"""Parte de script (Fase 8): la tabla que devuelve la IA del montador, leída con tolerancia y validada.

La app no usa ninguna IA: solo lee una tabla (CSV o Excel) con el formato de `COLUMNAS`. Acepta
cabeceras parecidas, «;» o «,», BOM, y «lo mismo que arriba» si la IA no lo resolvió.
"""
from asistente.idiomas import idiomas_disponibles, t, t_en

import csv
import io
import datetime
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path

COLUMNAS = ["jornada", "fecha", "escena", "plano", "toma", "camara", "clip", "sonido", "tc",
            "valoracion", "imagen", "audio", "notas", "dudoso"]

_SINONIMOS = {
    "jornada": ["jornada", "dia", "dia de rodaje", "day"],
    "fecha": ["fecha", "date"],
    "escena": ["escena", "esc", "sec", "secuencia", "scene", "sc"],
    "plano": ["plano", "pl", "shot", "plano n", "n plano"],
    "toma": ["toma", "t", "take", "tk"],
    "camara": ["camara", "cam", "camera"],
    "clip": ["clip", "archivo", "archivo de video", "video", "file", "clip video", "n clip", "clip n"],
    "sonido": ["sonido", "audio file", "archivo de sonido", "wav", "son", "sound", "pista de sonido"],
    "tc": ["tc", "timecode", "tc entrada", "tc in", "codigo de tiempo"],
    "valoracion": ["valoracion", "nota", "buena mala", "estado", "ok", "resultado", "rating"],
    "imagen": ["imagen", "valoracion imagen", "video ok", "image", "picture"],
    "audio": ["audio", "valoracion audio", "audio ok", "valoracion sonido"],
    "notas": ["notas", "observaciones", "comentario", "comentarios", "notes"],
    "dudoso": ["dudoso", "dudas", "duda", "revisar", "ilegible", "uncertain", "unclear"],
}
_IGUAL_QUE_ARRIBA = {"↓", "⬇", "''", "\"", "〃", "”", "-", "—", "–", "id.", "id", "idem", "ídem", "ditto"}
_SE_COPIAN = ("jornada", "fecha", "escena", "plano", "camara")
_BUENA = {"buena", "bueno", "ok", "✓", "✔", "☑", "v", "si", "sí", "b", "good", "print", "circle", "vale", "bien"}
_MALA = {"mala", "malo", "✗", "✘", "x", "no", "m", "ng", "bad", "mal", "nogood", "no good"}
_DUDOSA = {"?", "¿?", "dudosa", "duda", "dudoso", "regular", "uncertain", "unsure", "maybe"}


@dataclass
class Fila:
    numero: int = 0             # fila en el archivo (la cabecera es la 1)
    jornada: str = ""
    fecha: str = ""
    escena: str = ""
    plano: str = ""
    toma: str = ""
    camara: str = ""
    clip: str = ""
    sonido: str = ""
    tc: str = ""
    valoracion: str = ""
    imagen: str = ""
    audio: str = ""
    notas: str = ""
    dudoso: str = ""


@dataclass
class Aviso:
    fila: int                   # 0 = toda la tabla
    texto: str
    grave: bool = False         # grave: esa fila no se podrá usar


def _plano(texto: str) -> str:
    sin = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", sin).strip()


def _columna_de(cabecera: str) -> str | None:
    limpio = _plano(cabecera)
    limpio = re.sub(r"^(?:n|no|num|numero)\s+|\s+(?:n|no|num)$", "", limpio)    # «Nº clip», «Plano n.º»
    for columna, nombres in _SINONIMOS.items():
        if limpio in nombres or any(limpio == _plano(t_en(idioma, f"parte.columna.{columna}"))
                                    for idioma in idiomas_disponibles()):
            return columna
    return None


def normalizar_valoracion(texto) -> str:
    t = str(texto or "").strip().lower().strip(".!")
    if not t:
        return ""
    if t in _BUENA or _plano(t) in _BUENA:
        return "buena"
    if t in _MALA or _plano(t) in _MALA:
        return "mala"
    if t in _DUDOSA or _plano(t) in _DUDOSA:
        return "dudosa"
    limpio = _plano(t)
    if limpio:
        for idioma in idiomas_disponibles():
            for nota in ("buena", "mala", "dudosa"):
                if limpio == _plano(t_en(idioma, f"web.partes.{nota}")):
                    return nota
    return ""


def _marca_tras(texto: str, palabra: str) -> str:
    """«vídeo ✓ audio ✗» → la marca que va justo detrás de la palabra."""
    m = re.search(rf"(?:{palabra})\w*\s*[:=]?\s*(\S+)", texto, re.IGNORECASE)
    return normalizar_valoracion(m.group(1)) if m else ""


def _texto(valor) -> str:
    """Celda → texto: 24.0 → «24», fechas de Excel → «22/04/2026», horas → «10:03:00»."""
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    if isinstance(valor, datetime.datetime):
        if (valor.hour, valor.minute, valor.second) == (0, 0, 0):
            return valor.strftime("%d/%m/%Y")
        return valor.strftime("%d/%m/%Y %H:%M:%S")
    if isinstance(valor, datetime.date):
        return valor.strftime("%d/%m/%Y")
    if isinstance(valor, datetime.time):
        return valor.strftime("%H:%M:%S")
    texto = str(valor).strip()
    return texto[:-2] if re.fullmatch(r"\d+\.0", texto) else texto


class TablaIlegible(Exception):
    """El archivo no es un Excel o un CSV que se pueda leer; el texto es para el usuario."""


def _hojas_xlsx(ruta: Path) -> list[list[list[str]]]:
    """Cada hoja, con las celdas combinadas rellenas con su valor (escena o plano combinados en vertical)."""
    import openpyxl
    try:
        libro = openpyxl.load_workbook(ruta, data_only=True)
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as error:
        raise TablaIlegible(t("parte.excel-invalido", name=ruta.name)) \
            from error
    hojas = []
    try:
        for hoja in libro.worksheets:
            for rango in list(hoja.merged_cells.ranges):
                valor = hoja.cell(rango.min_row, rango.min_col).value
                hoja.unmerge_cells(str(rango))
                for fila in range(rango.min_row, rango.max_row + 1):
                    for col in range(rango.min_col, rango.max_col + 1):
                        hoja.cell(fila, col).value = valor
            hojas.append([[_texto(c) for c in fila] for fila in hoja.iter_rows(values_only=True)])
    finally:
        libro.close()
    return hojas


def _decodificar(datos: bytes) -> str:
    """UTF-8 (con o sin BOM), UTF-16 («Texto Unicode» de Excel) o, si no, el de Excel en español."""
    if datos[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return datos.decode("utf-16")
    try:
        return datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        return datos.decode("cp1252", errors="replace")


def _cabecera(crudas: list[list[str]]) -> tuple[int, list]:
    """(fila de la cabecera, columnas). Se busca en las 10 primeras: a veces hay un título encima."""
    for i, cruda in enumerate(crudas[:10]):
        columnas = [_columna_de(c) for c in cruda]
        if sum(1 for c in columnas if c) >= 2:
            return i, columnas
    return 0, ([_columna_de(c) for c in crudas[0]] if crudas else [])


def _filas_crudas(ruta: Path) -> list[list[str]]:
    if ruta.suffix.lower() in (".xlsx", ".xlsm"):
        hojas = _hojas_xlsx(ruta)
        entendidas = [h for h in hojas if any(_cabecera(h)[1])]
        return entendidas[0] if entendidas else (hojas[0] if hojas else [])
    try:
        datos = ruta.read_bytes()
    except OSError as error:
        raise TablaIlegible(t("parte.no-leido", name=ruta.name, valor=error.strerror or error)) from error
    return filas_de_texto(_decodificar(datos))


_SEPARADOR_MD = re.compile(r"^:?-{2,}:?$")


def _es_markdown(linea: str) -> bool:
    return linea.strip().startswith("|") and linea.strip().count("|") >= 3


def filas_de_texto(texto: str) -> list[list[str]]:
    """Las filas de una tabla en texto: CSV («;», «,» o tabulador) o tabla de markdown («| a | b |»).
    Las líneas «```» (al copiar la respuesta de una IA) y el texto que añade alrededor de una tabla
    markdown se ignoran."""
    todas = texto.splitlines()
    vallas = [i for i, x in enumerate(todas) if x.strip().startswith("```")]
    if len(vallas) >= 2:                  # solo lo de dentro del bloque: fuera, la IA charla («¿algo más?»)
        todas = todas[vallas[0] + 1:vallas[1]]
    lineas = [x for x in todas if not x.strip().startswith("```")]
    if sum(_es_markdown(x) for x in lineas) >= 2:
        filas = []
        for linea in (x.strip() for x in lineas if _es_markdown(x)):
            celdas = [c.strip() for c in linea.strip("|").split("|")]
            if all(_SEPARADOR_MD.match(c) or not c for c in celdas):
                continue                                     # la raya |---|---| de debajo de la cabecera
            filas.append([_texto(c) for c in celdas])
        return filas
    con_datos = [x for x in lineas if x.strip()][:10]
    primera = max(con_datos, key=lambda x: max(x.count(s) for s in ";,\t")) if con_datos else ""
    separador = max(";,\t", key=primera.count)
    if primera.count(separador):          # una frase suelta (sin separador) no es una fila de la tabla
        lineas = [x for x in lineas if separador in x or not x.strip()]
    return [[_texto(c) for c in fila] for fila in csv.reader(lineas, delimiter=separador)]


def guardar_texto_pegado(texto: str, carpeta: Path) -> Path:
    """Guarda la tabla pegada (CSV o markdown) como CSV con «;» en `carpeta`, para revisarla y usarla igual
    que un archivo. Nunca pisa otro: «Parte pegado (2).csv»…"""
    from asistente.salida import guardar_seguro, ruta_libre
    filas = [f for f in filas_de_texto(texto or "") if any(c.strip() for c in f)]
    if not filas:
        raise TablaIlegible(t("parte.sin-tabla"))
    salida = io.StringIO()
    csv.writer(salida, delimiter=";", lineterminator="\r\n").writerows(filas)
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = ruta_libre(carpeta, t("parte.pegado"))
    guardar_seguro(ruta, ("﻿" + salida.getvalue()).encode("utf-8"))
    return ruta


def leer_tabla(ruta: Path) -> list[Fila]:
    """Las filas con datos (las vacías no cuentan). Sin columnas reconocibles → lista con filas vacías
    de datos, que `validar` explica. Lanza `TablaIlegible` si el archivo no se puede leer."""
    crudas = _filas_crudas(Path(ruta))
    if not crudas:
        return []
    inicio, columnas = _cabecera(crudas)
    if "sonido" not in columnas and "audio" in columnas:
        # «Audio» con nombres de archivo («MONO-080101-002», «Mono 07») es el sonido, no su valoración
        i = columnas.index("audio")
        valores = [c[i] for c in crudas[inicio + 1:] if i < len(c) and c[i].strip()]
        if valores and sum(bool(re.search(r"\d", v)) for v in valores) * 2 > len(valores):
            columnas[i] = "sonido"
    filas, anterior = [], None
    for numero, cruda in enumerate(crudas[inicio + 1:], start=inicio + 2):
        if not any(c.strip() for c in cruda):
            continue
        f = Fila(numero=numero)
        for columna, valor in zip(columnas, cruda):
            if columna and not getattr(f, columna):
                setattr(f, columna, valor)
        for columna in COLUMNAS:
            valor = getattr(f, columna)
            if valor.strip().lower() in _IGUAL_QUE_ARRIBA:
                setattr(f, columna, getattr(anterior, columna) if anterior and columna in _SE_COPIAN else "")
        if re.fullmatch(r"\d{1,2}:\d{2}:\d{2}", f.tc):
            f.tc += ":00"                     # Excel guarda el timecode como hora, sin fotogramas
        f.valoracion = normalizar_valoracion(f.valoracion)
        f.imagen = normalizar_valoracion(f.imagen) or _marca_tras(f.notas, "v[ií]deo|imagen|image|picture")
        f.audio = normalizar_valoracion(f.audio) or _marca_tras(f.notas, "audio|sonido|sound")
        if not f.valoracion and (f.imagen or f.audio):
            f.valoracion = "mala" if "mala" in (f.imagen, f.audio) else (f.imagen or f.audio)
        filas.append(f)
        anterior = f
    if not any(columnas):
        return [Fila(numero=0)] if filas else []
    return filas


def validar(filas: list[Fila]) -> list[Aviso]:
    """Avisos para que el montador revise antes de usar el parte. Graves: la fila no se puede usar."""
    if not filas:
        return [Aviso(0, t("parte.tabla-vacia"), True)]
    if len(filas) == 1 and filas[0].numero == 0:
        return [Aviso(0, t("parte.cabecera-desconocida"), True)]
    avisos, vistas = [], {}
    for f in filas:
        if f.dudoso:
            avisos.append(Aviso(f.numero, t("parte.dudoso", dudoso=f.dudoso)))
        if not f.clip and not f.tc:
            avisos.append(Aviso(f.numero, t("parte.sin-clip-ni-tc"), True))
        clave = (f.jornada, f.escena, f.plano, f.toma)
        if f.toma and clave in vistas:
            avisos.append(Aviso(f.numero, t("parte.repetida", valor=f.escena or '?', valor2=f.plano or '?', toma=f.toma, valor3=vistas[clave])))
        vistas.setdefault(clave, f.numero)
        if not f.valoracion:
            avisos.append(Aviso(f.numero, t("parte.sin-nota")))
    return avisos


__all__ = ["COLUMNAS", "Fila", "Aviso", "TablaIlegible", "filas_de_texto", "guardar_texto_pegado", "leer_tabla", "normalizar_valoracion", "validar"]
