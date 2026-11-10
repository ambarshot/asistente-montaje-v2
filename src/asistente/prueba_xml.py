"""Añade al proyecto todo lo que hay que comprobar a mano en Premiere y DaVinci.

Lista de 9 comprobaciones de la skill premiere-xml: colores de marcador (rojo, azul y verde por defecto), subclip de 3 s desde el segundo 2, secuencia vertical 2160×3840 a 30 fps,
marcadores de secuencia y marcador en un clip de la línea de tiempo.
"""

from fractions import Fraction

from asistente.montaje import Bin, Clip, Item, Marcador, Proyecto, Secuencia
from asistente.tiempo import fotogramas_completos, segundos_a_fotogramas

FPS_VERTICAL = Fraction(30)


def _bin_de(bins: list[Bin], clip: Clip) -> Bin | None:
    for b in bins:
        if any(hijo is clip for hijo in b.hijos):
            return b
        encontrado = _bin_de([h for h in b.hijos if isinstance(h, Bin)], clip)
        if encontrado:
            return encontrado
    return None


def anadir_marcas_de_prueba(p: Proyecto) -> None:
    """Las marcas van en el PRIMER clip de «Todo el material» (el primero rodado): es el que
    se ve nada más abrir la secuencia, y no depende del orden alfabético de los bins."""
    if not p.secuencias or not p.secuencias[0].items:
        raise ValueError("El XML de prueba necesita al menos un vídeo")
    clip = p.secuencias[0].items[0].clip
    bin_ = _bin_de(p.bins, clip)
    fps = clip.ficha.fps
    s = lambda segundos: segundos_a_fotogramas(Fraction(segundos), fps)  # noqa: E731

    clip.marcadores += [
        Marcador("1 · Verde (sin color: el de por defecto)", "Comprobación 2: marcador de clip", s(1)),
        Marcador("2 · Rojo", "Comprobación 3: color rojo de Premiere", s(2), color="rojo"),
        Marcador("3 · Azul (dura 1 s)", "Comprobación 3: color azul de Premiere", s(3), s(4),
                 color="azul"),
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
