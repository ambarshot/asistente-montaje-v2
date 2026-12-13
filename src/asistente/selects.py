"""Secuencia «02_Selects» (Fase 7): los mejores tramos de cada clip, recortados y en orden de rodaje. Si el clip
se sincronizó con la grabadora, su WAV va debajo y el sonido de cámara se silencia.

También pone los avisos del análisis como marcadores en el clip (rojo = aviso, azul = barrido).
Las notas manuales (Fase 8) mandan: «buena» entra siempre (el clip entero), «mala» nunca.
"""

from fractions import Fraction
from pathlib import Path

from asistente.analisis import NOMBRES, TRAMO_MINIMO, Evento, Tramo
from asistente.idiomas import t
from asistente.montaje import NOMBRE_SELECTS, Clip, Formato, Item, Marcador, Pista, Secuencia, _clave_rodaje
from asistente.sonido_debajo import SonidoDebajo, pistas_de_sonido
from asistente.tiempo import fotogramas_completos, segundos_a_fotogramas

ID_SELECTS = "selects"
NOTA_MINIMA, MAX_POR_CLIP = 70, 3


def _fotogramas(segundos: float, fps: Fraction) -> int:
    return segundos_a_fotogramas(Fraction(segundos).limit_denominator(1000), fps)


def marcar_avisos(clip: Clip, eventos: list[Evento], fps_sin_video: Fraction = Fraction(25)) -> None:
    """Un marcador por aviso, en fotogramas del propio clip (los de solo sonido, al ritmo de la secuencia, que
    es como los escriben los XML). Recortados a la duración del clip. Los cortes de plano no se marcan."""
    fps = clip.ficha.fps or fps_sin_video
    largo = clip.ficha.fotogramas if clip.ficha.fps else fotogramas_completos(clip.ficha.duracion, fps)
    for e in eventos:
        if e.tipo == "corte":
            continue
        entrada = min(_fotogramas(e.inicio, fps), max(0, largo - 1))
        salida = min(_fotogramas(e.fin, fps), largo)
        clip.marcadores.append(Marcador(t(NOMBRES[e.tipo]), t("selects.aviso"), entrada, max(entrada, salida),
                                        "azul" if e.tipo == "barrido" else "rojo"))


def elegidos(tramos: list[Tramo], nota_minima: int, max_por_clip: int) -> list[tuple[float, float, int, list[str]]]:
    """Los mejores tramos (como mucho `max_por_clip`), en el orden del clip; los seguidos se juntan."""
    buenos = sorted((t for t in tramos if t.nota >= nota_minima and t.fin - t.inicio >= TRAMO_MINIMO - 1e-6), key=lambda t: (-t.nota, t.inicio))[:max_por_clip]
    juntos: list[list] = []
    for t in sorted(buenos, key=lambda t: t.inicio):
        if juntos and abs(juntos[-1][1] - t.inicio) < 1e-6:
            juntos[-1][1] = t.fin
            juntos[-1][2] = min(juntos[-1][2], t.nota)
            juntos[-1][3] = juntos[-1][3] + t.razones
        else:
            juntos.append([t.inicio, t.fin, t.nota, list(t.razones)])
    return [tuple(j) for j in juntos]


def secuencia_selects(clips: list[Clip], analisis: dict[Path, list[Tramo]], formato: Formato,
                      nota_minima: int = NOTA_MINIMA, max_por_clip: int = MAX_POR_CLIP,
                      notas_manuales: dict[Path, str] | None = None,
                      del_parte: set[Path] | None = None, sincronia=None) -> Secuencia | None:
    """None si ningún tramo llega a la nota (el informe explica por qué)."""
    notas_manuales = notas_manuales or {}
    fps = formato.fps
    s = Secuencia(ID_SELECTS, NOMBRE_SELECTS, fps, formato.ancho, formato.alto)
    debajo = SonidoDebajo(sincronia, {c.ficha.ruta: c for c in clips}, fps)
    sonidos: list[Item] = []
    inicio = 0
    for clip in sorted(clips, key=lambda c: _clave_rodaje(c.ficha)):
        f = clip.ficha
        if f.tipo != "video" or not f.fps:
            continue
        manual = notas_manuales.get(f.ruta)
        if manual == "mala":
            continue
        largo = f.fotogramas if f.fps == fps else fotogramas_completos(f.duracion, fps)
        if manual == "buena":
            de = t("notas.parte") if f.ruta in (del_parte or set()) else t("selects.nota-manual")
            trozos = [(0, largo, Marcador(t("selects.nota-buena", de=de)))]
        else:
            trozos = []
            for desde, hasta, nota, razones in elegidos(analisis.get(f.ruta) or [], nota_minima, max_por_clip):
                entrada, salida = _fotogramas(desde, fps), min(largo, _fotogramas(hasta, fps))
                comentario = "; ".join(razones) or t("selects.sin-avisos")
                trozos.append((entrada, salida, Marcador(t("selects.nota", nota=nota), comentario)))
        for entrada, salida, marcador in trozos:
            if salida - entrada <= 0:
                continue
            item = Item(clip, inicio, entrada, salida, [marcador])
            suyos = debajo.items(f.ruta, inicio, entrada, salida)
            if suyos:
                sonidos += suyos
                item.audio_activo = False          # con su WAV debajo, la cámara no suena
            s.items.append(item)
            inicio += salida - entrada
    if not s.items:
        return None
    if sonidos:
        s.pistas = [Pista(t("selects.camara"), s.items)] + pistas_de_sonido(sonidos)
        s.items = []
    return s


__all__ = ["ID_SELECTS", "NOTA_MINIMA", "MAX_POR_CLIP", "elegidos", "marcar_avisos", "secuencia_selects"]
