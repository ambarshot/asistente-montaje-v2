"""Parte de script (Fase 8): la tabla que devuelve la IA del montador, leída con tolerancia y validada.

La app no usa ninguna IA: solo lee una tabla (CSV o Excel) con el formato de `COLUMNAS`. Acepta
cabeceras parecidas, «;» o «,», BOM, y «lo mismo que arriba» si la IA no lo resolvió.
"""

import csv
import re
import unicodedata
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
    "imagen": ["imagen", "valoracion imagen", "video ok"],
    "audio": ["audio", "valoracion audio", "audio ok", "valoracion sonido"],
    "notas": ["notas", "observaciones", "comentario", "comentarios", "notes"],
    "dudoso": ["dudoso", "dudas", "duda", "revisar", "ilegible"],
}
_IGUAL_QUE_ARRIBA = {"↓", "⬇", "''", "\"", "〃", "”", "-", "—", "–", "id.", "id", "idem", "ídem", "ditto"}
_SE_COPIAN = ("jornada", "fecha", "escena", "plano", "camara")
_BUENA = {"buena", "bueno", "ok", "✓", "✔", "☑", "v", "si", "sí", "b", "good", "print", "circle", "vale", "bien"}
_MALA = {"mala", "malo", "✗", "✘", "x", "no", "m", "ng", "bad", "mal", "nogood", "no good"}
_DUDOSA = {"?", "¿?", "dudosa", "duda", "dudoso", "regular"}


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
    for columna, nombres in _SINONIMOS.items():
        if limpio in nombres:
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
    return ""


def _marca_tras(texto: str, palabra: str) -> str:
    """«vídeo ✓ audio ✗» → la marca que va justo detrás de la palabra."""
    m = re.search(rf"(?:{palabra})\w*\s*[:=]?\s*(\S+)", texto, re.IGNORECASE)
    return normalizar_valoracion(m.group(1)) if m else ""


def _texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return str(valor).strip()


def _filas_crudas(ruta: Path) -> list[list[str]]:
    if ruta.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl
        libro = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
        try:
            return [[_texto(c) for c in fila] for fila in libro.worksheets[0].iter_rows(values_only=True)]
        finally:
            libro.close()
    texto = ruta.read_bytes().decode("utf-8-sig", errors="replace")
    primera = texto.splitlines()[0] if texto.strip() else ""
    separador = max(";,\t", key=primera.count)
    return [[_texto(c) for c in fila] for fila in csv.reader(texto.splitlines(), delimiter=separador)]


def leer_tabla(ruta: Path) -> list[Fila]:
    """Las filas con datos (las vacías no cuentan). Sin columnas reconocibles → lista con filas vacías
    de datos, que `validar` explica."""
    crudas = _filas_crudas(Path(ruta))
    if not crudas:
        return []
    columnas = [_columna_de(c) for c in crudas[0]]
    filas, anterior = [], None
    for numero, cruda in enumerate(crudas[1:], start=2):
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
        f.valoracion = normalizar_valoracion(f.valoracion)
        f.imagen = normalizar_valoracion(f.imagen) or _marca_tras(f.notas, "v[ií]deo|imagen")
        f.audio = normalizar_valoracion(f.audio) or _marca_tras(f.notas, "audio|sonido")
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
        return [Aviso(0, "La tabla está vacía.", True)]
    if len(filas) == 1 and filas[0].numero == 0:
        return [Aviso(0, "No reconozco ninguna columna. La primera fila debe tener los nombres de columna de "
                         "la plantilla (escena, plano, toma, clip…).", True)]
    avisos, vistas = [], {}
    for f in filas:
        if f.dudoso:
            avisos.append(Aviso(f.numero, f"Dudoso: {f.dudoso}"))
        if not f.clip and not f.tc:
            avisos.append(Aviso(f.numero, "No tiene ni clip ni timecode: no sé a qué clip corresponde.", True))
        clave = (f.jornada, f.escena, f.plano, f.toma)
        if f.toma and clave in vistas:
            avisos.append(Aviso(f.numero, f"Escena {f.escena or '?'}, plano {f.plano or '?'}, toma {f.toma} "
                                          f"repetida (también en la fila {vistas[clave]})."))
        vistas.setdefault(clave, f.numero)
        if not f.valoracion:
            avisos.append(Aviso(f.numero, "Sin valoración (buena, mala o dudosa)."))
    return avisos


__all__ = ["COLUMNAS", "Fila", "Aviso", "leer_tabla", "normalizar_valoracion", "validar"]
