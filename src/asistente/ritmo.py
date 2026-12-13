"""Los beats de una canción: tempo (BPM) y el segundo de cada golpe, para cortar a ritmo.

Tres pasos: fuerza de los ataques (cuánto sube de golpe el sonido, 100 veces por segundo), tempo
(cada cuánto se repiten, con preferencia por los tempos normales) y beats (el camino de golpes que
mejor casa con ese tempo y con los ataques, aunque el tempo se mueva un poco).
`ajustar` aplica lo que elige el usuario (mitad/doble, desplazar, cada cuántos, dónde empieza el
compás) y `marcadores` los pasa a fotogramas.
"""

from dataclasses import dataclass
from fractions import Fraction

import numpy as np

from asistente.idiomas import t
from asistente.montaje import Marcador

HZ_ATAQUES = 100
BPM_MINIMO, BPM_MAXIMO = 50, 220
BPM_PREFERIDO = 112          # centro de la preferencia (70–180 quedan casi igual de bien)
COMPAS = 4                   # beats por compás
_VENTANA_S = 0.032
_GRAVES_HZ = 160
_RIGIDEZ = 100.0             # cuánto cuesta salirse del tempo al encadenar beats
_TROZO = 60 * HZ_ATAQUES


@dataclass(frozen=True)
class Ritmo:
    bpm: float
    beats: tuple[float, ...]     # segundo de cada beat desde el principio de la canción
    confianza: float             # 0–1: lo claro que es el ritmo


SIN_RITMO = Ritmo(0.0, (), 0.0)


def _ataques(muestras: np.ndarray, hz: int) -> np.ndarray:
    """Cuánto sube la energía del espectro de una ventana a la siguiente (solo las subidas). Los graves
    (bombo, bajo) cuentan aparte y pesan lo mismo que todo lo demás junto: son los que marcan el beat; sin
    eso, los platillos a contratiempo, que ocupan muchas más frecuencias, se llevarían los beats."""
    ventana, salto = int(_VENTANA_S * hz), hz // HZ_ATAQUES
    cuantas = (len(muestras) - ventana) // salto + 1
    if cuantas < 2:
        return np.zeros(0, dtype=np.float32)
    escala = 32768.0 if np.issubdtype(muestras.dtype, np.integer) else 1.0
    hann = np.hanning(ventana).astype(np.float32)
    subida = np.zeros((cuantas, 2), dtype=np.float32)
    graves = int(np.searchsorted(np.fft.rfftfreq(ventana, 1 / hz), _GRAVES_HZ))
    anterior = None
    for desde in range(0, cuantas, _TROZO):
        hasta = min(desde + _TROZO, cuantas)
        trozo = muestras[desde * salto:(hasta - 1) * salto + ventana].astype(np.float32) / escala
        ventanas = np.lib.stride_tricks.sliding_window_view(trozo, ventana)[::salto]
        nivel = np.log1p(1000 * np.abs(np.fft.rfft(ventanas * hann, axis=1)).astype(np.float32) / ventana)
        junto = nivel if anterior is None else np.vstack([anterior, nivel])
        sube = np.maximum(np.diff(junto, axis=0), 0)
        cambio = np.stack([sube[:, :graves].sum(axis=1), sube[:, graves:].sum(axis=1)], axis=1)
        subida[desde + (1 if anterior is None else 0):hasta] = cambio
        anterior = nivel[-1:]
    return subida[:, 0] / (subida[:, 0].std() + 1e-9) + subida[:, 1] / (subida[:, 1].std() + 1e-9)


def _tempo(ataques: np.ndarray) -> tuple[float, float]:
    """Cada cuántas ventanas se repiten los ataques (con decimales) y lo claro que es (0–1)."""
    x = ataques - ataques.mean()
    largo = 1 << int(np.ceil(np.log2(2 * len(x))))
    espectro = np.fft.rfft(x, largo)
    auto = np.fft.irfft(espectro * np.conj(espectro), largo)[:len(x)]
    if auto[0] <= 0:
        return 0.0, 0.0
    auto = auto / auto[0] * len(x) / (len(x) - np.arange(len(x)))     # sin el sesgo de tener menos solape
    corto = int(60 * HZ_ATAQUES / BPM_MAXIMO)
    lento = min(int(60 * HZ_ATAQUES / BPM_MINIMO), len(x) // 3)
    if lento <= corto + 2:
        return 0.0, 0.0
    pasos = np.arange(corto, lento + 1)
    gusto = np.exp(-0.5 * (np.log2(60 * HZ_ATAQUES / pasos / BPM_PREFERIDO) / 0.9) ** 2)
    mejor = int(pasos[np.argmax(auto[pasos] * gusto)])
    claridad = float(min(max(auto[mejor], 0.0), 1.0))

    def pico(cerca: float) -> float:
        """El máximo de alrededor, con decimales."""
        centro = int(round(cerca))
        centro = centro - 2 + int(np.argmax(auto[centro - 2:centro + 3]))
        a, b, c = auto[centro - 1], auto[centro], auto[centro + 1]
        return centro + (0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) < 0 else 0.0)

    fino = pico(mejor)
    for veces in (2, 4, 8, 16):     # el mismo pico varios beats más allá da el tempo con más decimales
        if veces * fino + 4 >= len(x) // 2:
            break
        fino = pico(veces * fino) / veces
    return float(fino), claridad


def _encadenar(ataques: np.ndarray, paso: float) -> np.ndarray:
    """Los beats (en ventanas) que mejor casan con los ataques yendo más o menos de `paso` en `paso`."""
    fuerza = ataques / (ataques.std() + 1e-9)
    atras = np.arange(-int(round(2 * paso)), -int(round(paso / 2)) + 1)
    coste = -_RIGIDEZ * np.log(-atras / paso) ** 2
    puntos = fuerza.astype(np.float64)
    previo = np.full(len(fuerza), -1, dtype=np.int64)
    for t in range(-int(atras[0]), len(fuerza)):
        opciones = puntos[t + atras] + coste
        elegido = int(np.argmax(opciones))
        puntos[t] = fuerza[t] + opciones[elegido]
        previo[t] = t + atras[elegido]
    cola = int(round(paso))
    ultimo = len(fuerza) - cola + int(np.argmax(puntos[-cola:]))
    beats = []
    while ultimo >= 0:
        beats.append(ultimo)
        ultimo = int(previo[ultimo])
    return np.array(beats[::-1])


def detectar(muestras: np.ndarray, hz: int) -> Ritmo:
    """BPM y beats de una canción (mono; enteros de 16 bits o coma flotante)."""
    ataques = _ataques(np.asarray(muestras), hz)
    if len(ataques) < 4 * HZ_ATAQUES or float(ataques.max()) <= 0:
        return SIN_RITMO
    paso, claridad = _tempo(ataques)
    if paso <= 0:
        return SIN_RITMO
    beats = _encadenar(ataques, paso)
    # Fuera lo de antes del primer ataque y lo de después del último (silencios de entrada y de salida).
    suena = np.flatnonzero(ataques > 0.1 * float(ataques.max()))
    margen = paso / 4
    beats = beats[(beats >= suena[0] - margen) & (beats <= suena[-1] + margen)]
    if len(beats) < 4:
        return SIN_RITMO
    centro = _VENTANA_S / 2
    segundos = tuple(round(float(b) / HZ_ATAQUES + centro, 3) for b in beats)
    return Ritmo(round(60 * HZ_ATAQUES / paso, 2), segundos, round(claridad, 3))


def ajustar(r: Ritmo, tempo: str = "normal", desplazar_ms: int = 0, cada: int = 1,
            primer_tiempo: int = 1) -> list[tuple[float, bool]]:
    """Los beats como los quiere el usuario: (segundo, ¿primer tiempo del compás?).
    `tempo`: "normal" | "mitad" | "doble". `cada`: 1 (todos), 2 o 4 (solo el primero de cada compás).
    `primer_tiempo`: cuál de los cuatro primeros beats es el uno del compás (1–4)."""
    beats = list(r.beats)
    if tempo == "mitad":
        beats = beats[::2]
    elif tempo == "doble" and len(beats) > 1:
        dobles = []
        for a, b in zip(beats, beats[1:]):
            dobles += [a, (a + b) / 2]
        beats = dobles + [beats[-1], beats[-1] + (beats[-1] - beats[-2]) / 2]
    uno = (primer_tiempo - 1) % COMPAS
    salida = []
    for k, t in enumerate(beats):
        en_compas = (k - uno) % COMPAS
        if en_compas % cada:
            continue
        t = round(t + desplazar_ms / 1000, 3)
        if t >= 0:
            salida.append((t, en_compas == 0))
    return salida


def marcadores(beats: list[tuple[float, bool]], fps: Fraction) -> list[Marcador]:
    """Verde «Beat» y azul «Compás N». Nunca dos en el mismo fotograma (manda el del compás)."""
    por_fotograma: dict[int, bool] = {}
    for segundo, primero in beats:
        fotograma = int(Fraction(segundo).limit_denominator(1000) * fps + Fraction(1, 2))
        por_fotograma[fotograma] = por_fotograma.get(fotograma, False) or primero
    salida, compas = [], 0
    for fotograma in sorted(por_fotograma):
        if por_fotograma[fotograma]:
            compas += 1
            salida.append(Marcador(t("ritmo.compas", compas=compas), entrada=fotograma, color="azul"))
        else:
            salida.append(Marcador("Beat", entrada=fotograma))
    return salida
