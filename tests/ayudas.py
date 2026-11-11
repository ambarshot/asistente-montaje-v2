"""Ayudas compartidas por las pruebas de la Fase 3."""

import hashlib
import os
from pathlib import Path

from asistente.trabajos import Cancelado


class Ctx:
    """Contexto de trabajo falso: guarda progreso e incidencias; puede cancelar tras N comprobaciones."""

    def __init__(self, cancelar_tras: int | None = None):
        self.incidencias: list[str] = []
        self.textos: list[str] = []
        self.cancelar_tras = cancelar_tras
        self.comprobaciones = 0

    def progreso(self, hecho, total, texto):
        self.textos.append(texto)

    def incidencia(self, texto):
        self.incidencias.append(texto)

    def detalle(self, **campos):
        self.detalles = campos

    def comprobar_cancelado(self):
        self.comprobaciones += 1
        if self.cancelar_tras is not None and self.comprobaciones > self.cancelar_tras:
            raise Cancelado()


def huella_carpeta(carpeta: Path) -> dict:
    """Tamaño + mtime_ns + md5 de cada archivo: igual antes y después = el original no se ha tocado."""
    resultado = {}
    for raiz, _, archivos in os.walk(carpeta):
        for nombre in archivos:
            ruta = Path(raiz) / nombre
            datos = ruta.stat()
            resultado[str(ruta)] = (datos.st_size, datos.st_mtime_ns, hashlib.md5(ruta.read_bytes()).hexdigest())
    return resultado
