"""Cruce del parte de script con el material (Fase 8): cada fila con su clip de vídeo y su sonido.

Puro (sin archivos). Clip por nombre («C0341», «c0341.mp4», «C341»…) y, si no hay, por timecode.
Sonido por los números de su nombre: «MONO-080101-002», «Mono 07» y «MONO 08» casan con 080101-002.wav,
…-007.wav y …-008.wav. Lo que el parte cita y no está en el material se avisa; nunca se inventa.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from asistente.idiomas import t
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


def _letras(nombre: str) -> str:
    return re.sub(r"[^a-z]", "", Path(nombre).stem.lower() if "." in nombre else nombre.lower())


def _fecha(texto: str):
    iso = re.search(r"\b\d{4}-\d{2}-\d{2}\b", texto or "")
    if iso:
        try:
            return date.fromisoformat(iso[0])
        except ValueError:
            return None
    m = re.search(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})", texto or "")
    if not m:
        return None
    dia, mes, ano = (int(x) for x in m.groups())
    try:
        return date(ano + 2000 if ano < 100 else ano, mes, dia)
    except ValueError:
        return None


def _de_su_camara(f: Fila, candidatos: list) -> list:
    """Con varios clips del mismo nombre (C0001 en dos cámaras), los de la cámara que dice el parte."""
    if len(candidatos) <= 1 or not f.camara:
        return candidatos
    cam = f.camara.strip().lower()
    return [v for v in candidatos
            if (v.camara or "").strip().lower() in (cam, f"cam {cam}", f"camara {cam}", f"cámara {cam}", f"camera {cam}")
            or cam in [p.lower() for p in v.ruta.parts] or f"cam{cam}" in [p.lower() for p in v.ruta.parts]]


def _buscar_video(f: Fila, videos: list) -> tuple[object | None, str]:
    """(clip, motivo si no se puede decidir)."""
    if f.clip:
        exacto = _de_su_camara(f, [v for v in videos if _clave(v.ruta.name) == _clave(f.clip)])
        if not exacto:
            numeros = _numeros(f.clip)
            # «C341» casa con C0341, pero «C0012» no con IMG_0012 (otra cámara)
            exacto = _de_su_camara(f, [v for v in videos if numeros and _numeros(v.ruta.stem)[-1:] == numeros[-1:]
                                       and _letras(v.ruta.name) == _letras(f.clip)])
        if len(exacto) > 1:
            return None, (t("cruce_parte.clip-ambiguo", valor=len(exacto), name=exacto[0].ruta.name))
        return (exacto[0] if exacto else None), ""
    if f.tc:
        dia = _fecha(f.fecha)
        for v in videos:
            if not v.tc_inicio or not v.fps or (dia and v.fecha and v.fecha.date() != dia):
                continue
            try:
                inicio, buscado = tc_a_fotogramas(v.tc_inicio, v.fps), tc_a_fotogramas(f.tc, v.fps)
            except ValueError:
                continue
            if inicio <= buscado < inicio + max(1, v.fotogramas):
                return v, ""
    return None, ""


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
        if suyos and suyos[-1] == numeros[-1] and (len(numeros) == 1 or len(suyos) == 1):
            candidatos.append(s)     # «Mono 07» → …-007; pero «080102-002» no es «080101-002» (otro día)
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
        video, motivo = _buscar_video(f, videos)
        if motivo:
            c.avisos.append(Aviso(f.numero, motivo))
            continue
        if video is None:
            c.ignoradas += 1
            continue
        sonido = None
        if f.sonido:
            sonido, candidatos = _buscar_sonido(f.sonido, sonidos, sincronizados.get(video.ruta, set()))
            if sonido is None and len(candidatos) > 1:
                nombres = ", ".join(s.ruta.name for s in candidatos)
                c.avisos.append(Aviso(f.numero, t("cruce_parte.sonido-ambiguo", sonido=f.sonido, stem=video.ruta.stem, nombres=nombres)))
            elif sonido is None:
                c.avisos.append(Aviso(f.numero, t("cruce_parte.sonido-ausente", stem=video.ruta.stem, sonido=f.sonido)))
        anterior = next((e for e in c.emparejadas if e.video.ruta == video.ruta), None)
        if anterior is not None:
            distinta = t("cruce_parte.filas-distintas") if anterior.fila.valoracion != f.valoracion else ""
            c.avisos.append(Aviso(f.numero, t("cruce_parte.mismo-clip", numero=anterior.fila.numero, numero2=f.numero, stem=video.ruta.stem, distinta=distinta)))
            c.emparejadas.remove(anterior)
        c.emparejadas.append(Emparejada(f, video, sonido))
    if filas and not c.emparejadas:
        c.avisos.insert(0, Aviso(0, t("cruce_parte.sin-coincidencias"), True))
    elif c.ignoradas:
        c.avisos.append(Aviso(0, t("cruce_parte.otras-jornadas", ignoradas=c.ignoradas)))
    vistos = {e.video.ruta for e in c.emparejadas}
    sin_parte = [v for v in videos if v.ruta not in vistos] if c.emparejadas else []
    repetidos = {v.ruta.name for v in sin_parte if sum(o.ruta.name == v.ruta.name for o in sin_parte) > 1}
    # Si dos clips sin parte se llaman igual (dos tarjetas), se dice la cámara para distinguirlos.
    fuera = [t("cruce_parte.nombre-camara", name=v.ruta.name, camara=v.camara) if v.ruta.name in repetidos else v.ruta.name for v in sin_parte]
    if 0 < len(fuera) <= 5:
        c.avisos += [Aviso(0, t("cruce_parte.clip-ausente", nombre=nombre)) for nombre in fuera]
    elif fuera:
        c.avisos.append(Aviso(0, t("cruce_parte.clips-ausentes", valor=len(fuera), valor2=', '.join(fuera[:3]))))
    return c


__all__ = ["Cruce", "Emparejada", "cruzar"]
