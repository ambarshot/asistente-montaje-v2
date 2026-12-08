"""Quién se compara con quién y qué grupos salen (sin tocar sonido: la comparación viene de fuera).

Modo canción: cada vídeo contra la canción. Modo directo: los audios sueltos (grabadora) hacen de
referencia; si no hay, la cámara que más grabó. Cada clip se compara con las referencias empezando
por la de hora más cercana y se para en el primer encaje seguro; lo que no encaja se intenta después
contra los clips de las otras cámaras. Los clips unidos por encajes seguros forman un grupo (un
momento del rodaje). Lo dudoso y lo que no encaja quedan fuera, con su mejor candidato apuntado.
"""

from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from asistente.fichas import Ficha
from asistente.sincronia import Encaje

MOTIVO_MUDO = "No tiene sonido para comparar."
MOTIVO_REPETIDO = "Suena igual en más de un sitio y no sé cuál es el bueno."
MOTIVO_FLOJO = "Creo que sé dónde va, pero no estoy seguro."
MOTIVO_NADA = "No coincide con ningún otro clip."
MOTIVO_NADA_CANCION = "No coincide con la canción."
MOTIVO_AUDIO_SOLO = "Ninguna cámara coincide con este audio."
MOTIVO_SIN_CANCION = "No he podido escuchar la canción."
MOTIVO_CORTO = "Dura menos de 3 s: es muy poco para saber dónde va por el sonido."
DURACION_MINIMA = 3.0


def _motivo_mudo(f: Ficha) -> str:
    return MOTIVO_CORTO if float(f.duracion) < DURACION_MINIMA else MOTIVO_MUDO


class Mudo(Exception):
    """Lo lanza `comparar` cuando uno de los dos clips no tiene sonido que sirva."""

    def __init__(self, ficha: Ficha):
        super().__init__(str(ficha.ruta))
        self.ficha = ficha


@dataclass
class Colocacion:
    ficha: Ficha
    grupo: int
    inicio: float                 # s desde el principio del grupo (en modo canción, desde el de la canción)
    encaje: Encaje | None = None  # None: es la referencia o va a su hora sin comparar
    referencia: Ficha | None = None   # contra qué clip se colocó


@dataclass
class Fuera:
    ficha: Ficha
    motivo: str
    candidato: Colocacion | None = None   # dónde iría, aunque no sea seguro
    referencia: Ficha | None = None       # contra qué clip salió ese candidato
    encaje: Encaje | None = None
    sin_sonido: bool = False


@dataclass
class Resultado:
    modo: str                     # "cancion" | "directo"
    colocadas: list[Colocacion]
    fuera: list[Fuera]
    grupos: int


Comparar = Callable[[Ficha, Ficha, float | None], Encaje]


def hay_algo_que_sincronizar(fichas: list[Ficha], cancion: Path | None) -> bool:
    videos = [f for f in fichas if f.tipo == "video"]
    if cancion is not None:
        return bool(videos) and any(f.ruta == cancion for f in fichas)
    audios = [f for f in fichas if f.tipo == "audio"]
    return bool(videos) and (bool(audios) or len({f.camara for f in videos}) > 1)


def _motivo(e: Encaje | None, nada: str) -> str:
    if e is None or e.estado != "dudoso":
        return nada
    return MOTIVO_REPETIDO if e.alternativa is not None else MOTIVO_FLOJO


def _por_rodaje(f: Ficha):
    return (f.fecha, f.ruta.name.lower(), str(f.ruta))


def _modo_cancion(fichas, cancion: Path, comparar: Comparar, avisar) -> Resultado:
    tema = next(f for f in fichas if f.ruta == cancion)
    videos = sorted((f for f in fichas if f.tipo == "video"), key=_por_rodaje)
    colocadas, fuera = [Colocacion(tema, 0, 0.0)], []
    sin_tema = False
    for hechos, f in enumerate(videos):
        avisar(hechos, len(videos))
        if sin_tema:
            fuera.append(Fuera(f, MOTIVO_SIN_CANCION))
            continue
        try:
            e = comparar(tema, f, None)
        except Mudo as mudo:
            if mudo.ficha.ruta == tema.ruta:
                sin_tema = True
                fuera.append(Fuera(f, MOTIVO_SIN_CANCION))
            else:
                fuera.append(Fuera(f, _motivo_mudo(f), sin_sonido=True))
            continue
        if e.estado == "seguro":
            colocadas.append(Colocacion(f, 0, e.desfase, e, tema))
        elif e.estado == "dudoso":
            fuera.append(Fuera(f, _motivo(e, MOTIVO_NADA_CANCION), Colocacion(f, 0, e.desfase, e), tema, e))
        else:   # no coincide, pero se apunta a qué sitio se parecía más, para colocarlo a mano
            candidato = Colocacion(f, 0, e.desfase, e) if e.solape > 0 else None
            fuera.append(Fuera(f, MOTIVO_NADA_CANCION, candidato, tema if candidato else None, e))
    avisar(len(videos), len(videos))
    if sin_tema:
        return Resultado("cancion", [], fuera, 0)
    return Resultado("cancion", colocadas, fuera, 1)


def _misma_toma(a: Ficha, b: Ficha) -> bool:
    """Grabadora que escribe un archivo por micro: mismo aparato, misma hora y misma duración."""
    return (a.camara == b.camara and abs(float(a.duracion) - float(b.duracion)) <= 0.05
            and abs((a.fecha - b.fecha).total_seconds()) <= 2)


def _modo_directo(fichas, comparar: Comparar, avisar) -> Resultado:
    videos = sorted((f for f in fichas if f.tipo == "video"), key=_por_rodaje)
    audios = sorted((f for f in fichas if f.tipo == "audio"), key=_por_rodaje)
    if audios:
        referencias, guia = audios, None
    else:
        duracion: dict[str, float] = {}
        for f in videos:
            duracion[f.camara] = duracion.get(f.camara, 0.0) + float(f.duracion)
        guia = max(sorted(duracion), key=lambda camara: duracion[camara])
        referencias = [f for f in videos if f.camara == guia]
    por_colocar = [f for f in videos if f.camara != guia]

    mudos: set[Path] = set()
    probados: set[frozenset] = set()
    vecinos: dict[Path, list[tuple[Path, float, Encaje | None]]] = {f.ruta: [] for f in referencias + por_colocar}
    mejor_fuera: dict[Path, tuple[Encaje, Ficha]] = {}   # el mejor encaje no seguro de cada clip

    def unir(ref: Ficha, clip: Ficha, desfase: float, e: Encaje | None = None) -> None:
        vecinos[ref.ruta].append((clip.ruta, desfase, e))
        vecinos[clip.ruta].append((ref.ruta, -desfase, e))

    def probar(ref: Ficha, clip: Ficha) -> bool:
        """True si encajan con seguridad (y quedan unidos)."""
        par = frozenset((ref.ruta, clip.ruta))
        if par in probados or ref.ruta in mudos or clip.ruta in mudos:
            return False
        probados.add(par)
        try:
            e = comparar(ref, clip, (clip.fecha - ref.fecha).total_seconds())
        except Mudo as mudo:
            mudos.add(mudo.ficha.ruta)
            return False
        if e.estado == "seguro":
            unir(ref, clip, e.desfase, e)
            return True
        nota = lambda x: (x.estado == "dudoso", x.confianza)  # noqa: E731
        if e.solape > 0 and (clip.ruta not in mejor_fuera or nota(e) > nota(mejor_fuera[clip.ruta][0])):
            mejor_fuera[clip.ruta] = (e, ref)
        return False

    def otro_aparato(a: Ficha, b: Ficha) -> bool:
        """Un audio suelto y un vídeo nunca son el mismo aparato, aunque la carpeta les dé el mismo nombre."""
        return a.camara != b.camara or a.tipo != b.tipo

    def por_hora(clip: Ficha, candidatas: list[Ficha]) -> list[Ficha]:
        return sorted(candidatas, key=lambda r: (abs((clip.fecha - r.fecha).total_seconds()), _por_rodaje(r)))

    hermano_de: dict[Path, Path] = {}   # archivo por micro → el de la misma toma que va antes
    for n, a in enumerate(audios):
        for b in audios[n + 1:]:
            if _misma_toma(a, b):
                unir(a, b, 0.0)
                hermano_de[b.ruta] = a.ruta
                break

    def ya_escuchada(ref: Ficha, clip: Ficha) -> bool:
        """Los archivos por micro de una toma suenan igual: si ya se comparó con su hermano (con sonido), basta."""
        otro = hermano_de.get(ref.ruta)
        while otro is not None:
            if frozenset((otro, clip.ruta)) in probados and otro not in mudos:
                return True
            otro = hermano_de.get(otro)
        return False

    sueltos = []
    for hechos, clip in enumerate(por_colocar):
        avisar(hechos, len(por_colocar))
        if not any(probar(ref, clip) for ref in por_hora(clip, referencias)
                   if otro_aparato(ref, clip) and not ya_escuchada(ref, clip)):
            sueltos.append(clip)
    avisar(len(por_colocar), len(por_colocar))
    for clip in sueltos:   # segunda vuelta: contra los clips de las otras cámaras
        any(probar(otro, clip) for otro in por_hora(clip, por_colocar) if otro_aparato(otro, clip))

    # Grupos: clips unidos por encajes seguros, cada uno en su segundo.
    ficha_de = {f.ruta: f for f in referencias + por_colocar}
    posicion: dict[Path, float] = {}
    unido_por: dict[Path, tuple[Encaje | None, Ficha]] = {}
    componentes: list[list[Path]] = []
    for ruta in ficha_de:
        if ruta in posicion:
            continue
        posicion[ruta] = 0.0
        miembros, cola = [ruta], deque([ruta])
        while cola:
            actual = cola.popleft()
            for otra, desfase, e in vecinos[actual]:
                if otra not in posicion:
                    posicion[otra] = posicion[actual] + desfase
                    unido_por[otra] = (e, ficha_de[actual])
                    miembros.append(otra)
                    cola.append(otra)
        componentes.append(miembros)

    def es_grupo(miembros: list[Path]) -> bool:
        """Un grupo necesita al menos un vídeo: una toma de grabadora que no casa con nada no es un grupo."""
        if not any(ficha_de[r].tipo == "video" for r in miembros):
            return False
        return len(miembros) > 1 or (guia is not None and ficha_de[miembros[0]].camara == guia
                                     and miembros[0] not in mudos)

    grupos = sorted((m for m in componentes if es_grupo(m)), key=lambda m: min(_por_rodaje(ficha_de[r]) for r in m))
    colocadas, grupo_de = [], {}
    for numero, miembros in enumerate(grupos):
        primero = min(posicion[r] for r in miembros)
        for ruta in sorted(miembros, key=lambda r: (posicion[r], _por_rodaje(ficha_de[r]))):
            posicion[ruta] -= primero
            grupo_de[ruta] = numero
            colocadas.append(Colocacion(ficha_de[ruta], numero, posicion[ruta], *unido_por.get(ruta, (None, None))))

    fuera = []
    for ruta, f in ficha_de.items():
        if ruta in grupo_de:
            continue
        if ruta in mudos:
            fuera.append(Fuera(f, _motivo_mudo(f), sin_sonido=True))
        elif f.tipo == "audio":
            fuera.append(Fuera(f, MOTIVO_AUDIO_SOLO))
        else:
            e, ref = mejor_fuera.get(ruta, (None, None))
            candidato = None
            if e is not None and ref.ruta in grupo_de:
                candidato = Colocacion(f, grupo_de[ref.ruta], posicion[ref.ruta] + e.desfase, e)
            fuera.append(Fuera(f, _motivo(e, MOTIVO_NADA), candidato, ref, e))
    fuera.sort(key=lambda x: _por_rodaje(x.ficha))
    return Resultado("directo", colocadas, fuera, len(grupos))


def sincronizar_fichas(fichas: list[Ficha], cancion: Path | None, comparar: Comparar,
                       avisar: Callable[[int, int], None] | None = None) -> Resultado:
    """`comparar(referencia, clip, desfase_esperado) -> Encaje` (lanza `Mudo` si uno no tiene sonido).
    `avisar(hechos, total)`: clips ya atendidos, para el progreso."""
    avisar = avisar or (lambda hechos, total: None)
    modo = "cancion" if cancion is not None else "directo"
    if not hay_algo_que_sincronizar(fichas, cancion):
        return Resultado(modo, [], [], 0)
    if cancion is not None:
        return _modo_cancion(fichas, cancion, comparar, avisar)
    return _modo_directo(fichas, comparar, avisar)
