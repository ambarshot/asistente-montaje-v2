"""Base de datos del proyecto (`_asistente/proyecto.db`): importaciones y estado de cada archivo.

El estado por archivo es lo que permite reanudar una importación sin repetir lo hecho.
"""

import shutil
import sqlite3
import tempfile
import threading
from pathlib import Path

VERSION_ESQUEMA = 5   # v2 (Fase 4): `derivados`; v3 (Fase 5): `sincronia` y `ritmo`; v4 (Fase 6):
                      # `transcripciones`; v5 (Fase 8): `notas`

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS datos (clave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS importaciones (
    id INTEGER PRIMARY KEY, creada TEXT NOT NULL, origenes TEXT NOT NULL, modo TEXT NOT NULL,
    copia_seguridad TEXT, estado TEXT NOT NULL, resumen TEXT);
CREATE TABLE IF NOT EXISTS archivos (
    id INTEGER PRIMARY KEY, importacion_id INTEGER NOT NULL REFERENCES importaciones(id),
    origen TEXT NOT NULL, tamano INTEGER NOT NULL, mtime_ns INTEGER NOT NULL, clase TEXT NOT NULL,
    destino TEXT NOT NULL, huella TEXT, estado TEXT NOT NULL, repetido_de INTEGER,
    ficha TEXT, incidencia TEXT, tarjeta TEXT, UNIQUE(importacion_id, origen));
CREATE INDEX IF NOT EXISTS archivos_tamano ON archivos(tamano);
CREATE TABLE IF NOT EXISTS camaras (modelo TEXT NOT NULL, serie TEXT NOT NULL, carpeta TEXT NOT NULL,
    PRIMARY KEY (modelo, serie));
CREATE TABLE IF NOT EXISTS derivados (origen TEXT NOT NULL, paso TEXT NOT NULL, ajustes TEXT NOT NULL,
    salida TEXT NOT NULL, tamano INTEGER, mtime_ns INTEGER, codificador TEXT, estado TEXT NOT NULL,
    incidencia TEXT, PRIMARY KEY (origen, paso));
CREATE TABLE IF NOT EXISTS sincronia (clip TEXT NOT NULL, referencia TEXT NOT NULL, desfase REAL, confianza REAL,
    solape REAL, deriva REAL, alternativa REAL, estado TEXT NOT NULL, huella TEXT NOT NULL,
    version INTEGER NOT NULL, PRIMARY KEY (clip, referencia));
CREATE TABLE IF NOT EXISTS ritmo (cancion TEXT PRIMARY KEY, bpm REAL, beats TEXT, confianza REAL,
    huella TEXT NOT NULL, version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS transcripciones (clip TEXT PRIMARY KEY, huella TEXT NOT NULL, firma TEXT NOT NULL,
    datos TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notas (clip TEXT PRIMARY KEY, escena TEXT NOT NULL DEFAULT '', plano TEXT NOT NULL DEFAULT '',
    toma TEXT NOT NULL DEFAULT '', sonido TEXT NOT NULL DEFAULT '', nota_parte TEXT NOT NULL DEFAULT '',
    imagen TEXT NOT NULL DEFAULT '', audio TEXT NOT NULL DEFAULT '', notas_parte TEXT NOT NULL DEFAULT '',
    dudoso TEXT NOT NULL DEFAULT '', nota_manual TEXT NOT NULL DEFAULT '', comentario TEXT NOT NULL DEFAULT '');
"""


class BD(sqlite3.Connection):
    """Conexión con un candado propio: el servidor y los trabajos pueden usarla desde hilos distintos."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.candado = threading.RLock()


def ruta_bd(proyecto: Path) -> Path:
    return Path(proyecto) / "_asistente" / "proyecto.db"


class _LecturaTemporal(sqlite3.Connection):
    temporal: tempfile.TemporaryDirectory

    def close(self) -> None:
        try:
            super().close()
        finally:
            self.temporal.cleanup()


def _leer_wal_sin_indice(ruta: Path, wal: Path) -> sqlite3.Connection:
    """Tras un cierre brusco, recupera el WAL en una copia local para no escribir en el proyecto."""
    temporal = tempfile.TemporaryDirectory(prefix="asistente-lectura-")
    try:
        copia = Path(temporal.name) / ruta.name
        shutil.copyfile(ruta, copia)
        shutil.copyfile(wal, copia.with_name(wal.name))
        con = sqlite3.connect(copia.as_uri() + "?mode=ro", uri=True, timeout=10, factory=_LecturaTemporal)
    except Exception:
        temporal.cleanup()
        raise
    con.temporal = temporal
    return con


def abrir_bd_lectura(proyecto: Path) -> sqlite3.Connection:
    ruta = ruta_bd(proyecto).absolute()
    uri = ruta.as_uri()
    if ruta.drive.startswith("\\\\"):
        uri = "file:////" + uri.removeprefix("file://")
    wal = ruta.with_name(ruta.name + "-wal")
    indice = ruta.with_name(ruta.name + "-shm")
    if wal.is_file() and not indice.is_file():
        con = _leer_wal_sin_indice(ruta, wal)
    else:
        # Una base cerrada ya contiene los cambios confirmados; no necesita archivos auxiliares.
        modo = "?mode=ro" if wal.is_file() else "?mode=ro&immutable=1"
        con = sqlite3.connect(uri + modo, uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def abrir_bd(proyecto: Path) -> BD:
    con = sqlite3.connect(ruta_bd(proyecto), factory=BD, check_same_thread=False, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    with con:
        con.executescript(_ESQUEMA)
        # Las tablas nuevas se crean arriba (IF NOT EXISTS): un proyecto antiguo solo sube de versión.
        con.execute("INSERT OR IGNORE INTO datos(clave, valor) VALUES ('version_esquema', ?)",
                    (str(VERSION_ESQUEMA),))
        con.execute("UPDATE datos SET valor = ? WHERE clave = 'version_esquema' AND CAST(valor AS INTEGER) < ?",
                    (str(VERSION_ESQUEMA), VERSION_ESQUEMA))
    return con


def leer_dato(con: sqlite3.Connection, clave: str) -> str | None:
    fila = con.execute("SELECT valor FROM datos WHERE clave = ?", (clave,)).fetchone()
    return fila[0] if fila else None


def poner_dato(con: sqlite3.Connection, clave: str, valor: str) -> None:
    with con:
        con.execute("INSERT OR REPLACE INTO datos(clave, valor) VALUES (?, ?)", (clave, valor))
