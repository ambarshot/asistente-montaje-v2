"""Añade al proyecto todo lo que hay que comprobar a mano en Premiere y DaVinci.

Lista de 9 comprobaciones de la skill premiere-xml: colores de marcador (tres formas de
escribirlos), subclip de 3 s desde el segundo 2, secuencia vertical 2160×3840 a 30 fps,
marcadores de secuencia y marcador en un clip de la línea de tiempo.
"""

from fractions import Fraction

from asistente.montaje import Bin, Clip, Item, Marcador, Proyecto, Secuencia
from asistente.tiempo import fotogramas_completos, segundos_a_fotogramas

FPS_VERTICAL = Fraction(30)


def _primer_video(bins: list[Bin]) -> tuple[Bin, Clip] | None:
    for b in bins:
        for hijo in b.hijos:
            if isinstance(hijo, Clip) and hijo.ficha.tipo == "video" and hijo.subclip is None:
                return b, hijo
        encontrado = _primer_video([h for h in b.hijos if isinstance(h, Bin)])
        if encontrado:
            return encontrado
    return None


def anadir_marcas_de_prueba(p: Proyecto) -> None:
    encontrado = _primer_video(p.bins)
    if encontrado is None:
        raise ValueError("El XML de prueba necesita al menos un vídeo")
    bin_, clip = encontrado
    fps = clip.ficha.fps
    s = lambda segundos: segundos_a_fotogramas(Fraction(segundos), fps)  # noqa: E731

    clip.marcadores += [
        Marcador("1 · Sin color", "Comprobación 2: marcador de clip", s(1)),
        Marcador("2 · Rojo con <color>", "Comprobación 3: color estilo FCP", s(2), color="rojo",
                 codificacion_color="fcp"),
        Marcador("3 · Verde con pproColor", "Comprobación 3: color propio de Premiere", s(3),
                 color="verde", codificacion_color="ppro"),
        Marcador("4 · Azul con los dos", "Comprobación 3: las dos formas a la vez", s(4), s(5),
                 color="azul", codificacion_color="ambas"),
    ]
    bin_.hijos.append(Clip(f"{clip.id}-subclip", clip.ficha,
                           f"{clip.nombre} (subclip: 3 s desde el segundo 2)", subclip=(s(2), s(5))))

    vertical = Secuencia(f"secuencia-{len(p.secuencias) + 1}", "Prueba vertical 2160x3840 30p",
                         FPS_VERTICAL, 2160, 3840)
    inicio = 0
    for item in p.secuencias[0].items if p.secuencias else []:
        largo = fotogramas_completos(item.clip.ficha.duracion, FPS_VERTICAL)
        vertical.items.append(Item(item.clip, inicio, 0, largo))
        inicio += largo
    vertical.items[0].marcadores.append(
        Marcador("Marcador en el clip de la línea de tiempo", "Comprobación 9", 10))
    vertical.marcadores += [
        Marcador("Marcador de secuencia 1", "Comprobación 8", 15),
        Marcador("Marcador de secuencia 2", "Comprobación 8", 60),
    ]
    p.secuencias.append(vertical)
