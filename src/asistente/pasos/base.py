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
    tipo: str | None = None             # tipo de trabajo del proyecto (videoclip, evento…)
    cancion: Path | None = None         # la canción elegida (Fase 5); None = no hay
    resultado_sincronia: object = None  # plan_sincronia.Resultado, lo deja el paso «sincronizar»
    compactar: bool = False             # ajuste de «sincronizar» que usa el XML
    ritmo: object = None                # ritmo.Ritmo, lo deja el paso «beats»
    beats: list = field(default_factory=list)   # (segundo, ¿primer tiempo?) ya con los ajustes del usuario
    analisis: dict = field(default_factory=dict)  # ruta → (tramos, eventos), lo deja el paso «analizar»
    nota_minima: int = 70                         # para «Selects»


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
