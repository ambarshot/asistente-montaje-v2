"""Piezas comunes de los pasos de Preparar."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


@dataclass
class Entorno:
    proyecto: Path
    con: object
    ffmpeg: Path | None
    ffprobe: Path | None
    fichas: list
    carpetas: dict                      # ruta → partes de su carpeta en el proyecto (bin)
    nombre: str = ""
    bins_vacios: tuple = ()
    destino_xml: Path | None = None
    disponibles: dict = field(default_factory=dict)     # codificadores detectados
    sustituciones: dict = field(default_factory=dict)   # ruta original → ficha que la sustituye
    avance: Callable[[int, int], None] = lambda hecho, total: None


@dataclass
class ResultadoPaso:
    hechos: int = 0
    saltados: int = 0
    errores: list[str] = field(default_factory=list)
    sustituciones: dict = field(default_factory=dict)
    datos: dict = field(default_factory=dict)


@dataclass
class Paso:
    id: str
    nombre: str
    descripcion: str
    depende_de: tuple[str, ...]
    ejecutar: Callable[..., ResultadoPaso]   # (ctx, entorno, ajustes) -> ResultadoPaso
