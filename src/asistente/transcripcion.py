"""Lo que se hace con una transcripción ya hecha, sin Whisper: glosario, correcciones, buscar y timecodes.

Whisper no es determinista entre versiones: la transcripción se hace una vez y después solo se corrige
encima, guardando cada corrección para poder deshacerla (p. ej. al quitar un término del glosario).
"""

import difflib
import re
from dataclasses import asdict, dataclass, field
from fractions import Fraction

from asistente.tiempo import fotogramas_a_tc, segundos_a_fotogramas, tc_a_fotogramas
from asistente.voz import Frase, Palabra, Resultado, normalizar

PARECIDO_MINIMO = 0.9
_BORDE = re.compile(r"^(\W*)(.*?)(\W*)$", re.DOTALL)


@dataclass
class Correccion:
    original: str
    corregida: str
    inicio: float
    origen: str = "glosario"   # "glosario" | "a mano"


@dataclass
class Transcripcion:
    resultado: Resultado
    glosario: list[str] = field(default_factory=list)          # términos ya aplicados
    correcciones: list[Correccion] = field(default_factory=list)
    repasados: list[str] = field(default_factory=list)          # términos ya repasados con Whisper

    def a_dict(self) -> dict:
        return {"resultado": self.resultado.a_dict(), "glosario": list(self.glosario),
                "correcciones": [asdict(c) for c in self.correcciones], "repasados": list(self.repasados)}

    @classmethod
    def desde_dict(cls, d: dict) -> "Transcripcion":
        return cls(Resultado.desde_dict(d["resultado"]), list(d.get("glosario", [])),
                   [Correccion(**c) for c in d.get("correcciones", [])], list(d.get("repasados", [])))


MAX_TERMINOS, MAX_LARGO = 500, 80


def leer_glosario(texto: str) -> list[str]:
    """Una palabra o nombre por línea (se ignoran las vacías y lo repetido). Como mucho 500 de 80 letras:
    un glosario enorme pegado por error haría que corregir tardara minutos."""
    vistos, lista = set(), []
    for linea in (texto or "").splitlines():
        if len(lista) >= MAX_TERMINOS:
            break
        termino = linea.strip()[:MAX_LARGO].strip()
        if termino and normalizar(termino) and normalizar(termino) not in vistos:
            vistos.add(normalizar(termino))
            lista.append(termino)
    return lista


def _letras_distintas(a: str, b: str) -> int:
    anterior = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        actual = [i]
        for j, y in enumerate(b, 1):
            actual.append(min(anterior[j] + 1, actual[j - 1] + 1, anterior[j - 1] + (x != y)))
        anterior = actual
    return anterior[-1]


def decidir(escrito: str, termino: str) -> bool:
    """¿Se cambia lo que ha escrito Whisper por el término del glosario?"""
    if escrito == termino or escrito.lower() == termino.lower():
        return False
    a, b = normalizar(escrito), normalizar(termino)
    if not a or not b:
        return False
    if a == b:
        return True              # solo cambian las tildes
    if len(b) < 5:
        return False             # palabras cortas: demasiado fácil confundirlas
    if a.startswith(b) or b.startswith(a):
        return False             # «Agustina» no es «Agustín»
    return (_letras_distintas(a, b) <= (2 if len(b) >= 12 else 1)
            and difflib.SequenceMatcher(None, a, b).ratio() >= PARECIDO_MINIMO)


def _piezas(frase: Frase) -> list[Palabra]:
    if frase.palabras:
        return list(frase.palabras)
    return [Palabra(frase.inicio, frase.fin, (" " if i else "") + t) for i, t in enumerate(frase.texto.split())]


def _nucleo(palabras: list[Palabra]) -> str:
    return _BORDE.match("".join(p.texto for p in palabras).strip()).group(2)


def sustituir(frase: Frase, desde: int, hasta: int, nuevo: str, mayuscula: bool = True) -> Correccion:
    """Cambia las palabras [desde, hasta) por `nuevo`, conservando la puntuación de los bordes."""
    piezas = _piezas(frase)
    trozo = piezas[desde:hasta]
    texto = "".join(p.texto for p in trozo)
    espacio = texto[:len(texto) - len(texto.lstrip())]
    antes, viejo, despues = _BORDE.match(texto.strip()).groups()
    if mayuscula and viejo[:1].isupper() and nuevo[:1].islower():
        nuevo = nuevo[:1].upper() + nuevo[1:]
    piezas[desde:hasta] = [Palabra(trozo[0].inicio, trozo[-1].fin, f"{espacio}{antes}{nuevo}{despues}",
                                   min(p.prob for p in trozo))]
    frase.palabras = piezas
    frase.texto = "".join(p.texto for p in piezas).strip()
    return Correccion(viejo, nuevo, trozo[0].inicio)


def corregir(frases: list[Frase], glosario: list[str]) -> list[Correccion]:
    """Corrige en el sitio las palabras muy parecidas a una del glosario. Devuelve lo corregido."""
    correcciones = []
    for termino in sorted(glosario, key=lambda t: -len(t.split())):   # primero los de varias palabras
        n = len(termino.split())
        for frase in frases:
            i = 0
            while i + n <= len(_piezas(frase)):
                if decidir(_nucleo(_piezas(frase)[i:i + n]), termino):
                    correcciones.append(sustituir(frase, i, i + n, termino))
                i += 1
    return correcciones


def patron(consulta: str) -> re.Pattern | None:
    """Para buscar sin importar tildes, mayúsculas ni puntuación, y solo palabras enteras."""
    buscado = normalizar(consulta)
    if not buscado:
        return None
    return re.compile(r"(?<!\w)" + re.escape(buscado).replace(r"\ ", r"\s+") + r"(?!\w)")


def tramos(frase: Frase, buscado: re.Pattern) -> list[tuple[int, int]]:
    """Dónde aparece en la frase: (desde, hasta) en palabras enteras."""
    texto, empieza, acaba = "", {}, {}
    for i, p in enumerate(_piezas(frase)):
        trozo = normalizar(p.texto)
        if not trozo:
            continue
        if texto:
            texto += " "
        empieza[len(texto)] = i
        texto += trozo
        acaba[len(texto)] = i
    return [(empieza[m.start()], acaba[m.end()] + 1) for m in buscado.finditer(texto)
            if m.start() in empieza and m.end() in acaba]


def _mas_cerca(frases: list[Frase], texto: str, inicio: float, cerca: float) -> tuple[int, int, int] | None:
    buscado = patron(texto)
    mejor, distancia = None, cerca
    if not buscado:
        return None
    for indice, f in enumerate(frases):
        piezas = _piezas(f)
        for desde, hasta in tramos(f, buscado):
            d = abs(piezas[desde].inicio - inicio)
            if d <= distancia:
                mejor, distancia = (indice, desde, hasta), d
    return mejor


def aplicar_glosario(t: Transcripcion, glosario: list[str]) -> tuple[int, int]:
    """Deja la transcripción al día con el glosario: deshace lo de los términos quitados y corrige con los
    nuevos. Devuelve (corregidas, deshechas). No necesita Whisper."""
    ahora = {normalizar(x) for x in glosario}
    quitados = {normalizar(x) for x in t.glosario} - ahora
    deshechas = 0
    for x in sorted(list(t.correcciones), key=lambda x: -x.inicio):
        if x.origen != "glosario" or normalizar(x.corregida) not in quitados:
            continue
        sitio = _mas_cerca(t.resultado.frases, x.corregida, x.inicio, 0.5)
        if sitio:
            sustituir(t.resultado.frases[sitio[0]], sitio[1], sitio[2], x.original, mayuscula=False)
        t.correcciones.remove(x)
        deshechas += 1
    aplicados = {normalizar(x) for x in t.glosario} & ahora
    nuevos = [x for x in glosario if normalizar(x) not in aplicados]
    hechas = corregir(t.resultado.frases, nuevos)
    t.correcciones += hechas
    t.glosario = list(glosario)
    t.repasados = [x for x in t.repasados if normalizar(x) not in quitados]
    return len(hechas), deshechas


def tc_de(segundos: float, tc_inicio: str | None, fps: Fraction | None) -> str:
    """Timecode del momento `segundos` del clip (con el timecode de origen del clip si lo tiene)."""
    fps = fps or Fraction(25)
    base = tc_a_fotogramas(tc_inicio, fps) if tc_inicio else 0
    return fotogramas_a_tc(base + segundos_a_fotogramas(Fraction(segundos).limit_denominator(1000), fps), fps)


@dataclass
class Coincidencia:
    clip: str        # clave del clip (ruta relativa al proyecto)
    nombre: str      # nombre del archivo
    inicio: float    # s desde el principio del clip
    tc: str
    frase: str


def _momento(frase: Frase, buscado: re.Pattern) -> float | None:
    encontrados = tramos(frase, buscado)
    if encontrados:
        return _piezas(frase)[encontrados[0][0]].inicio
    return None


def buscar(transcripciones: dict, consulta: str) -> list[Coincidencia]:
    """`transcripciones`: clave → (nombre, Transcripcion, tc_inicio, fps). Dónde se dice una palabra o frase,
    sin importar tildes, mayúsculas ni puntuación (palabras enteras)."""
    buscado = patron(consulta)
    if not buscado:
        return []
    salida = []
    for clave, (nombre, t, tc_inicio, fps) in transcripciones.items():
        for f in t.resultado.frases:
            inicio = _momento(f, buscado)
            if inicio is not None:
                salida.append(Coincidencia(clave, nombre, inicio, tc_de(inicio, tc_inicio, fps), f.texto))
    return salida
