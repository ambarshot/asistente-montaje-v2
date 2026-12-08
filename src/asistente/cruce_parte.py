"""Cruce del parte de script con el material (Fase 8): cada fila con su clip de vídeo y su sonido.

Puro (sin archivos). Clip por nombre («C0341», «c0341.mp4», «C341»…) y, si no hay, por timecode.
Sonido por los números de su nombre: «MONO-080101-002», «Mono 07» y «MONO 08» casan con 080101-002.wav,
…-007.wav y …-008.wav. Lo que el parte cita y no está en el material se avisa; nunca se inventa.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from asistente.parte import Aviso, Fila
from asistente.tiempo import tc_a_fotogramas


@dataclass
class Emparejada:
    fila: Fila
    video: object                 # Ficha
    sonido: object | None = None  # Ficha


@dataclass
class Cruce:
    emparejadas: list[Emparejada] = field(default_factory=list)
    ignoradas: int = 0            # filas de clips que no están en el material (otras jornadas)
    avisos: list[Aviso] = field(default_factory=list)


def _clave(nombre: str) -> str:
    return re.sub(r"[^a-z0-9]", "", Path(nombre.strip()).stem.lower() if "." in nombre else nombre.lower())


def _numeros(texto: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", texto or "")]


def _buscar_video(f: Fila, videos: list) -> object | None:
    if f.clip:
        exacto = [v for v in videos if _clave(v.ruta.name) == _clave(f.clip)]
        if exacto:
            return exacto[0]
        numeros = _numeros(f.clip)
        if numeros:
            por_numero = [v for v in videos if _numeros(v.ruta.stem)[-1:] == numeros[-1:]]
            if len(por_numero) == 1:
                return por_numero[0]
        return None
    if f.tc:
        for v in videos:
            if not v.tc_inicio or not v.fps:
                continue
            try:
                inicio, buscado = tc_a_fotogramas(v.tc_inicio, v.fps), tc_a_fotogramas(f.tc, v.fps)
            except ValueError:
                return None
            if inicio <= buscado < inicio + max(1, v.fotogramas):
                return v
    return None


def _buscar_sonido(texto: str, sonidos: list, preferidos: set) -> tuple[object | None, list]:
    """(el sonido, los candidatos). Con varios candidatos, gana el que ya sincronizó con el clip."""
    numeros = _numeros(texto)
    if not numeros:
        return None, []
    candidatos = []
    for s in sonidos:
        suyos = _numeros(s.ruta.stem)
        if len(numeros) > 1 and suyos[-len(numeros):] == numeros:
            return s, [s]                                    # el nombre entero («080101-002»)
        if suyos and suyos[-1] == numeros[-1]:
            candidatos.append(s)
    if len(candidatos) == 1:
        return candidatos[0], candidatos
    elegidos = [s for s in candidatos if s.ruta in preferidos]
    return (elegidos[0] if len(elegidos) == 1 else None), candidatos


def cruzar(filas: list[Fila], fichas: list, sincronizados: dict | None = None) -> Cruce:
    """`sincronizados`: ruta del vídeo → rutas de los sonidos con los que ya sincronizó (desempata)."""
    sincronizados = sincronizados or {}
    videos = [f for f in fichas if f.tipo == "video"]
    sonidos = [f for f in fichas if f.tipo == "audio"]
    c = Cruce()
    for f in filas:
        video = _buscar_video(f, videos)
        if video is None:
            c.ignoradas += 1
            continue
        sonido = None
        if f.sonido:
            sonido, candidatos = _buscar_sonido(f.sonido, sonidos, sincronizados.get(video.ruta, set()))
            if sonido is None and len(candidatos) > 1:
                nombres = ", ".join(s.ruta.name for s in candidatos)
                c.avisos.append(Aviso(f.numero, f"El sonido «{f.sonido}» de {video.ruta.stem} puede ser varios "
                                                f"archivos ({nombres}): no sé cuál."))
            elif sonido is None:
                c.avisos.append(Aviso(f.numero, f"El parte dice que {video.ruta.stem} tiene el sonido "
                                                f"«{f.sonido}» y no está en el material."))
        c.emparejadas.append(Emparejada(f, video, sonido))
    if filas and not c.emparejadas:
        c.avisos.insert(0, Aviso(0, "Ninguna fila del parte corresponde a clips de este proyecto. Mira que la "
                                    "columna «clip» tenga los nombres de los archivos de vídeo.", True))
    elif c.ignoradas:
        c.avisos.append(Aviso(0, f"{c.ignoradas} filas son de clips que no están en este proyecto: no pasa nada si "
                                 "el parte tiene más jornadas."))
    vistos = {e.video.ruta for e in c.emparejadas}
    for v in videos:
        if c.emparejadas and v.ruta not in vistos:
            c.avisos.append(Aviso(0, f"{v.ruta.name} no aparece en el parte."))
    return c


__all__ = ["Cruce", "Emparejada", "cruzar"]
