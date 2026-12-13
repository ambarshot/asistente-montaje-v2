"""El sonido de la grabadora que va debajo de un trozo de clip (Selects, Assembly), según la sincronía.

La sincronía dice en qué grupo y en qué segundo del grupo empieza cada archivo. Un WAV del mismo grupo que
el vídeo se coloca debajo, recortado al mismo trozo; así la toma suena con su sonido bueno y la cámara se
silencia (como en «01_Sincronizado»). Solo en el modo directo: en un videoclip la canción no es el sonido
de cada toma.
"""

from fractions import Fraction
from pathlib import Path

from asistente.idiomas import t
from asistente.montaje import Clip, Item, Pista
from asistente.tiempo import fotogramas_completos, segundos_a_fotogramas


def _largo(ficha, fps: Fraction) -> int:
    if ficha.tipo == "video" and ficha.fps == fps:
        return ficha.fotogramas
    return fotogramas_completos(ficha.duracion, fps)


class SonidoDebajo:
    """Para una sincronía y unos clips: qué WAV va debajo de cada vídeo y con qué desfase."""

    def __init__(self, sincronia, clips: dict[Path, Clip], fps: Fraction):
        self.fps, self.clips = fps, clips
        self._donde: dict[Path, tuple[int, float]] = {}
        self._audios: dict[int, list[tuple[Path, float]]] = {}
        if sincronia is None or getattr(sincronia, "modo", "directo") != "directo":
            return
        for c in sincronia.colocadas:
            self._donde[c.ficha.ruta] = (c.grupo, c.inicio)
            if c.ficha.tipo == "audio" and c.ficha.ruta in clips:
                self._audios.setdefault(c.grupo, []).append((c.ficha.ruta, c.inicio))

    def items(self, video: Path, inicio: int, entrada: int, salida: int,
              preferido: Path | None = None) -> list[Item]:
        """Los trozos de WAV que suenan con los fotogramas [entrada, salida) de `video`, colocados en la
        secuencia a partir de `inicio`. Si el parte nombra un WAV del mismo grupo (`preferido`), solo ese."""
        if video not in self._donde:
            return []
        grupo, en_video = self._donde[video]
        candidatos = self._audios.get(grupo, [])
        if preferido is not None and any(r == preferido for r, _ in candidatos):
            candidatos = [(r, s) for r, s in candidatos if r == preferido]
        trozos = []
        for ruta, en_audio in candidatos:
            # fotograma del WAV que suena con el fotograma 0 del vídeo
            desfase = segundos_a_fotogramas(Fraction(en_video - en_audio).limit_denominator(1000), self.fps)
            clip = self.clips[ruta]
            desde = max(entrada + desfase, 0)
            hasta = min(salida + desfase, _largo(clip.ficha, self.fps))
            if hasta > desde:
                trozos.append(Item(clip, inicio + desde - (entrada + desfase), desde, hasta))
        return trozos


def pistas_de_sonido(items: list[Item]) -> list[Pista]:
    """Por grabadora («Sonido», o «Sonido — Zoom H4n» si hay más de una), en las pistas que hagan falta para
    que nada se pise: la H4n en 4CH, o las Zoom H5/H6/F, graban varios WAV a la vez («Sonido (2)»…)."""
    from asistente.sincronizado import _repartir
    por_equipo: dict[str, list[Item]] = {}
    for item in items:
        por_equipo.setdefault(item.clip.ficha.camara, []).append(item)
    pistas = []
    for equipo, lista in sorted(por_equipo.items()):
        nombre = t("sonido_debajo.pista") if len(por_equipo) == 1 else t("sonido_debajo.pista-equipo", equipo=equipo)
        pistas += _repartir(lista, nombre, True, 0)
    return pistas


__all__ = ["SonidoDebajo", "pistas_de_sonido"]
