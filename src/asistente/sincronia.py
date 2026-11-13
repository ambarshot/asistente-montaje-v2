"""Encajar dos sonidos: en qué segundo de la referencia empieza el clip y lo seguro que es.

Dos pasos. `encajar` compara las huellas (100 valores por segundo) en todos los desfases posibles
y se queda con el mejor; apunta también los otros sitios casi igual de buenos, porque en música
que se repite puede haber varios. `afinar` lo repasa escuchando el sonido (8 kHz): confirma el
encaje, descarta los sitios que solo se parecían en el ritmo, da el desfase fino y mide cuánto
se van separando los dos relojes.

Regla de la fase: ante la duda, «dudoso» o «sin_encaje». Nunca un encaje falso dado por bueno.
"""

from dataclasses import dataclass, replace

import numpy as np

from asistente.sonido import HZ, HZ_HUELLA

SOLAPE_MINIMO = 3.0     # s de sonido común para fiarse
PICO_MINIMO = 8.0       # el mejor encaje, medido en veces el ruido de fondo de la comparación
VENTAJA_MINIMA = 1.3    # cuánto tiene que ganar al segundo mejor
_SEPARACION = HZ_HUELLA // 2   # dos picos a menos de 0,5 s son el mismo encaje
_CANDIDATOS = 12
_VENTANA_FINA = 20.0    # s de sonido que se repasan en fino
_MARGEN_FINO = 0.1      # s que se busca a cada lado del desfase grueso
_PICO_FINO = 6.0        # el encaje, escuchado, tiene que ser 6 veces mayor que cualquier coincidencia casual
                        # de alrededor (medido: las casuales no pasan de 4; las de verdad van de 20 a 200)
_VENTAJA_FINA = 1.5     # para elegir entre dos sitios escuchando el sonido


@dataclass(frozen=True)
class Encaje:
    desfase: float                    # s: dónde empieza el clip contando desde el inicio de la referencia
    confianza: float                  # 0–1; «seguro» desde 0,5
    solape: float                     # s de sonido común
    deriva: float | None              # s por hora que se separan los relojes (None: no se pudo medir)
    estado: str                       # "seguro" | "dudoso" | "sin_encaje"
    alternativa: float | None = None  # otro desfase casi igual de probable
    candidatos: tuple[float, ...] = ()   # sitios casi igual de buenos según las huellas (el primero, el mejor)


NADA = Encaje(0.0, 0.0, 0.0, None, "sin_encaje")


def _correlacion(ref: np.ndarray, clip: np.ndarray) -> np.ndarray:
    """Suma, banda a banda, del producto de las dos huellas en cada desfase (de −(len(clip)−1) a len(ref)−1)."""
    largo = 1 << int(np.ceil(np.log2(len(ref) + len(clip))))
    total = np.zeros(largo, dtype=np.float64)
    for banda in range(ref.shape[1]):
        total += np.fft.irfft(np.fft.rfft(ref[:, banda], largo) * np.conj(np.fft.rfft(clip[:, banda], largo)), largo)
    return np.concatenate([total[largo - (len(clip) - 1):], total[:len(ref)]])


def encajar(ref: np.ndarray, clip: np.ndarray) -> Encaje:
    """Compara dos huellas. «seguro» aquí es provisional: `afinar` lo confirma con el sonido."""
    minimo = int(SOLAPE_MINIMO * HZ_HUELLA)
    if len(ref) < minimo or len(clip) < minimo:
        return NADA
    desfases = np.arange(-(len(clip) - 1), len(ref))
    desde_ref, hasta_ref = np.maximum(desfases, 0), np.minimum(desfases + len(clip), len(ref))
    comunes = hasta_ref - desde_ref
    validos = comunes >= minimo
    if not validos.any():
        return NADA
    suma_ref = np.concatenate([[0.0], np.cumsum((ref.astype(np.float64) ** 2).sum(axis=1))])
    suma_clip = np.concatenate([[0.0], np.cumsum((clip.astype(np.float64) ** 2).sum(axis=1))])
    energia_ref = suma_ref[hasta_ref] - suma_ref[desde_ref]
    energia_clip = suma_clip[hasta_ref - desfases] - suma_clip[desde_ref - desfases]
    parecido = _correlacion(ref, clip) / np.sqrt(energia_ref * energia_clip + 1e-9) * np.sqrt(np.maximum(comunes, 1))
    parecido[~validos] = -np.inf

    fondo = parecido[validos]
    centro = float(np.median(fondo))
    ruido = float(np.median(np.abs(fondo - centro))) * 1.4826 + 1e-9
    altura = (parecido - centro) / ruido          # cada desfase, en veces el ruido de fondo

    candidatos, quedan = [], altura.copy()
    while len(candidatos) < _CANDIDATOS:
        indice = int(np.argmax(quedan))
        if candidatos and quedan[indice] * VENTAJA_MINIMA < altura[candidatos[0]]:
            break
        candidatos.append(indice)
        quedan[max(indice - _SEPARACION, 0):indice + _SEPARACION + 1] = -np.inf
    mejor = candidatos[0]
    pico = float(altura[mejor])
    segundos = lambda indice: float(desfases[indice]) / HZ_HUELLA  # noqa: E731
    confianza = round(min(max(pico / (2 * PICO_MINIMO), 0.0), 1.0), 3)
    solape = float(comunes[mejor]) / HZ_HUELLA
    if pico < PICO_MINIMO:
        return Encaje(segundos(mejor), confianza, solape, None, "sin_encaje")
    if len(candidatos) == 1:
        return Encaje(segundos(mejor), confianza, solape, None, "seguro")
    return Encaje(segundos(mejor), min(confianza, 0.45), solape, None, "dudoso", segundos(candidatos[1]),
                  tuple(segundos(i) for i in candidatos))


def _desfase_fino(ref: np.ndarray, clip: np.ndarray, en_clip: int, largo: int,
                  grueso: int) -> tuple[float, float] | None:
    """Desfase (en muestras, con decimales) de la ventana `clip[en_clip:en_clip+largo]` cerca de `grueso`, y
    cuántas veces supera a la mayor coincidencia casual de alrededor. Compara solo las fases (GCC-PHAT): da un pico fino aunque
    el sonido sea muy grave o los dos micrófonos suenen distinto."""
    margen = int(_MARGEN_FINO * HZ)
    desde = en_clip + grueso - margen
    if largo < HZ or desde < 0 or desde + largo + 2 * margen > len(ref) or en_clip + largo > len(clip):
        return None
    trozo = clip[en_clip:en_clip + largo].astype(np.float64)
    zona = ref[desde:desde + largo + 2 * margen].astype(np.float64)
    tamano = 1 << int(np.ceil(np.log2(len(zona) + len(trozo))))
    cruzado = np.fft.rfft(zona - zona.mean(), tamano) * np.conj(np.fft.rfft(trozo - trozo.mean(), tamano))
    cruzado /= np.abs(cruzado) + 1e-9 * float(np.abs(cruzado).max()) + 1e-30
    frecuencias = np.fft.rfftfreq(tamano, 1 / HZ)
    cruzado[(frecuencias < 100) | (frecuencias > 3500)] = 0
    cruce = np.fft.irfft(cruzado, tamano)
    # Ruido de la comparación: los desfases de justo al lado de la zona de búsqueda (medio segundo a cada
    # lado), donde los dos sonidos siguen pisándose casi enteros pero ya no pueden encajar.
    lado = min(HZ // 2, largo // 4)
    fondo = np.concatenate([cruce[2 * margen + 1 + margen:2 * margen + 1 + margen + lado], cruce[-margen - lado:-margen]])
    cruce = cruce[:2 * margen + 1]
    mejor = int(np.argmax(cruce))
    if mejor in (0, len(cruce) - 1):
        return None
    altura = float(cruce[mejor]) / (float(np.abs(fondo).max()) + 1e-12)
    a, b, c = cruce[mejor - 1], cruce[mejor], cruce[mejor + 1]
    ajuste = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0.0
    return grueso - margen + mejor + float(ajuste), altura


def _tramo(ref: np.ndarray, clip: np.ndarray, grueso: int) -> tuple[int, int, int]:
    """Parte del clip que cae dentro de la referencia (inicio, fin) y largo de la ventana fina, en muestras."""
    margen = int(_MARGEN_FINO * HZ)
    inicio = max(0, -grueso) + margen
    fin = min(len(clip), len(ref) - grueso) - margen
    return inicio, fin, max(int(min(_VENTANA_FINA, (fin - inicio) / HZ) * HZ), 0)


def _escuchar(ref: np.ndarray, clip: np.ndarray, desfase: float) -> tuple[float, float] | None:
    grueso = int(round(desfase * HZ))
    inicio, _, largo = _tramo(ref, clip, grueso)
    return _desfase_fino(ref, clip, inicio, largo, grueso)


def _elegir(ref: np.ndarray, clip: np.ndarray, e: Encaje, esperado: float | None) -> Encaje:
    """Varios sitios parecidos en las huellas (mismo ritmo): se escucha cada uno. Si el sonido deja uno
    solo, ese; si quedan varios iguales (un estribillo idéntico), decide la hora de grabación o nadie."""
    notas = []
    for candidato in e.candidatos:
        fino = _escuchar(ref, clip, candidato)
        notas.append((fino[1] if fino else 0.0, candidato))
    notas.sort(reverse=True)
    if notas[0][0] < _PICO_FINO:
        # Parecidos de ritmo que al escuchar no se confirman en ningún sitio: lo normal es que no coincida.
        return replace(e, estado="sin_encaje", confianza=min(e.confianza, 0.3), candidatos=())
    iguales = [c for nota, c in notas if nota * _VENTAJA_FINA > notas[0][0]]
    elegido = iguales[0] if len(iguales) == 1 else None
    if elegido is None and esperado is not None:
        cerca = sorted(iguales, key=lambda c: abs(c - esperado))
        if abs(cerca[0] - esperado) * 2 < abs(cerca[1] - esperado):
            elegido = cerca[0]
    otro = next((c for _, c in notas if c != (elegido if elegido is not None else notas[0][1])), None)
    if elegido is None:
        return replace(e, desfase=notas[0][1], alternativa=otro, candidatos=tuple(iguales))
    grueso = int(round(elegido * HZ))
    solape = (min(len(clip), len(ref) - grueso) - max(0, -grueso)) / HZ
    return replace(e, desfase=elegido, estado="seguro", confianza=0.5, solape=solape,
                   alternativa=otro if len(iguales) > 1 else None, candidatos=())


def afinar(ref: np.ndarray, clip: np.ndarray, e: Encaje, esperado: float | None = None) -> Encaje:
    """Repasa un encaje escuchando el sonido a 8 kHz. `esperado`: desfase según la hora de grabación; solo
    sirve para elegir entre sitios que suenan igual. Si el sonido no confirma un encaje justo, pasa a dudoso."""
    if e.estado == "dudoso" and e.candidatos:
        e = _elegir(ref, clip, e, esperado)
    if e.estado != "seguro":
        return e
    grueso = int(round(e.desfase * HZ))
    inicio, fin, largo = _tramo(ref, clip, grueso)
    primero = _desfase_fino(ref, clip, inicio, largo, grueso)
    if primero is None or primero[1] < _PICO_FINO:
        if e.confianza >= 1.0:
            return e                              # las huellas lo dejan clarísimo: vale con 10 ms de precisión
        return replace(e, estado="dudoso", confianza=min(e.confianza, 0.45))
    deriva = None
    desfase = primero[0]
    if fin - inicio >= 2.5 * largo:
        ultimo = _desfase_fino(ref, clip, fin - largo, largo, grueso)
        if ultimo is not None and ultimo[1] >= _PICO_FINO:
            pendiente = (ultimo[0] - primero[0]) / (fin - largo - inicio)   # muestras de desfase por muestra
            deriva = round(pendiente * 3600, 4)
            desfase = primero[0] - pendiente * (inicio + largo / 2)         # llevado al principio del clip
    return replace(e, desfase=desfase / HZ, deriva=deriva)
