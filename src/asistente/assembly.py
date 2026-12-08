"""Secuencia «Assembly» del corto (Fase 8): las tomas buenas del parte ordenadas por escena y plano, con su
sonido de la grabadora debajo (si se sincronizó) y el de cámara silenciado."""

import re
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from asistente.montaje import Clip, Formato, Item, Marcador, Pista, Secuencia
from asistente.tiempo import fotogramas_completos, segundos_a_fotogramas

ID_ASSEMBLY = "assembly"


@dataclass
class InfoToma:
    escena: str
    plano: str
    toma: str
    nota: str
    sonido: Path | None = None


def _natural(texto: str):
    """«3» < «10» y «24» < «24A» < «25»."""
    return [(0, int(p), "") if p.isdigit() else (1, 0, p.lower()) for p in re.findall(r"\d+|\D+", texto or "")]


def _largo(ficha, fps: Fraction) -> int:
    if ficha.tipo == "video" and ficha.fps == fps:
        return ficha.fotogramas
    return fotogramas_completos(ficha.duracion, fps)


def _desfases(sincronia) -> dict[Path, tuple[int, float]]:
    if sincronia is None:
        return {}
    return {c.ficha.ruta: (c.grupo, c.inicio) for c in sincronia.colocadas}


def secuencia_assembly(clips: dict[Path, Clip], tomas: dict[Path, InfoToma], formato: Formato,
                       sincronia=None) -> tuple[Secuencia | None, list[str]]:
    """(secuencia o None, avisos). Por plano: las buenas; si no hay, la última que no sea mala, en rojo."""
    fps = formato.fps
    por_plano: dict[tuple, list] = {}
    for ruta, t in tomas.items():
        if ruta in clips and clips[ruta].ficha.tipo == "video" and (t.escena or t.plano):
            por_plano.setdefault((t.escena, t.plano), []).append((ruta, t))
    avisos, elegidas = [], []
    for (escena, plano), lista in sorted(por_plano.items(), key=lambda x: (_natural(x[0][0]), _natural(x[0][1]))):
        lista.sort(key=lambda x: _natural(x[1].toma))
        buenas = [x for x in lista if x[1].nota == "buena"]
        if buenas:
            elegidas += [(r, t, False) for r, t in buenas]
            continue
        usables = [x for x in lista if x[1].nota != "mala"]
        if usables:
            elegidas.append((*usables[-1], True))
        else:
            avisos.append(f"Escena {escena}, plano {plano}: todas las tomas son malas según el parte; no está en el "
                          "Assembly.")
    if not elegidas:
        return None, avisos
    colocadas = _desfases(sincronia)
    hay_sonido = any(t.sonido in clips and t.sonido in colocadas and r in colocadas for r, t, _ in elegidas)
    imagen, sonido = Pista("Cámara", [], audio_activo=not hay_sonido), Pista("Sonido", [])
    inicio = 0
    for ruta, t, sin_buena in elegidas:
        clip = clips[ruta]
        largo = _largo(clip.ficha, fps)
        marcadores = [Marcador(f"Esc {t.escena} · Pl {t.plano} · T {t.toma}")]
        if sin_buena:
            marcadores.append(Marcador("Sin toma buena en el parte", "Es la última toma que no está marcada como "
                                       "mala.", color="rojo"))
        imagen.items.append(Item(clip, inicio, 0, largo, marcadores))
        if t.sonido in clips and t.sonido in colocadas and ruta in colocadas:
            (grupo_v, en_v), (grupo_s, en_s) = colocadas[ruta], colocadas[t.sonido]
            if grupo_v == grupo_s:
                desfase = segundos_a_fotogramas(Fraction(en_v - en_s).limit_denominator(1000), fps)
                audio = clips[t.sonido]
                largo_audio = _largo(audio.ficha, fps)
                entrada = max(0, desfase)
                desde = inicio + max(0, -desfase)
                salida = min(largo_audio, entrada + largo - max(0, -desfase))
                if salida > entrada:
                    sonido.items.append(Item(audio, desde, entrada, salida))
        inicio += largo
    pistas = [imagen] + ([sonido] if sonido.items else [])
    s = Secuencia(ID_ASSEMBLY, "Assembly", fps, formato.ancho, formato.alto, pistas=pistas)
    return s, avisos


__all__ = ["ID_ASSEMBLY", "InfoToma", "secuencia_assembly"]
