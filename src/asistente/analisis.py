"""Análisis técnico de un clip, sin ffmpeg: de las medidas a avisos, tramos y una nota explicada.

Las medidas (imagen a 5 muestras/s, sonido a 50 ms) se guardan aparte; cambiar umbrales o pesos solo
recalcula esto. Umbrales de la v1 (`deteccion.py`), que se probaron con material real. Lo nuevo: el
aviso «Borroso o barrido» (la v1 se lo tragaba) y «Barrido intencionado», que informa y no resta.
"""
from asistente.idiomas import t

import io
import os
from dataclasses import dataclass, field, fields
from pathlib import Path

import numpy as np

VERSION = 2
NOMBRES = {"desenfoque": "analisis.desenfoque", "borroso_barrido": "analisis.borroso-barrido", "movida": "analisis.movida",
           "sobreexpuesto": "analisis.sobreexpuesto", "subexpuesto": "analisis.subexpuesto", "saturado": "analisis.saturado",
           "silencio": "analisis.silencio", "barrido": "analisis.barrido", "corte": "analisis.corte"}
PESOS = {"desenfoque": 40, "borroso_barrido": 25, "movida": 30, "sobreexpuesto": 25, "subexpuesto": 25,
         "saturado": 20, "silencio": 0, "barrido": 0}
BONUS_NITIDEZ = 10
TRAMO_MINIMO, TRAMO_MAXIMO = 2.0, 8.0
VETAN = {"desenfoque", "borroso_barrido", "movida", "sobreexpuesto", "subexpuesto"}   # si cubren el tramo
NOTA_VETADA = 40


@dataclass
class Umbrales:
    desenfoque: float = 0.30          # fracción de la nitidez de referencia del clip
    desenfoque_todo: float = 0.60     # si afecta a más de esto del clip, se supone intencionado
    sobreexposicion: float = 0.35     # fracción de píxeles quemados
    subexposicion: float = 25.0       # brillo medio (0–255)
    movida: float = 0.05              # tirón (fracción del ancho) por muestra
    barrido: float = 0.02             # desplazamiento sostenido por muestra (fracción del ancho); menos es
                                      # el vaivén de la cámara en mano (visto con material real)
    barrido_s: float = 1.5            # duración mínima de un barrido
    confianza: float = 0.12           # de la correlación de fase, para fiarse del movimiento
    saturacion_db: float = -0.1
    silencio_db: float = -50.0
    silencio_s: float = 4.0


@dataclass
class Medidas:
    paso: float = 0.2                                     # s entre muestras de imagen
    ancho: int = 320
    medias: np.ndarray = field(default_factory=lambda: np.zeros(0, np.float32))
    quemados: np.ndarray = field(default_factory=lambda: np.zeros(0, np.float32))
    nitidez: np.ndarray = field(default_factory=lambda: np.zeros(0, np.float32))
    movimiento: np.ndarray = field(default_factory=lambda: np.zeros((0, 3), np.float32))   # dx, dy, confianza
    cambio: np.ndarray = field(default_factory=lambda: np.zeros(0, np.float32))           # cambio de histograma
    paso_audio: float = 0.05
    rms_db: np.ndarray = field(default_factory=lambda: np.zeros(0, np.float32))
    sostenido_db: np.ndarray = field(default_factory=lambda: np.zeros(0, np.float32))

    def guardar(self, ruta: Path) -> None:
        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        buffer = io.BytesIO()
        np.savez_compressed(buffer, version=VERSION, **{f.name: np.asarray(getattr(self, f.name))
                                                        for f in fields(self)})
        temporal = ruta.with_name(ruta.name + ".tmp")
        temporal.write_bytes(buffer.getvalue())
        os.replace(temporal, ruta)

    @classmethod
    def cargar(cls, ruta: Path) -> "Medidas | None":
        try:
            with np.load(ruta, allow_pickle=False) as datos:
                if int(datos["version"]) != VERSION:
                    return None
                valores = {f.name: datos[f.name] for f in fields(cls)}
        except Exception:      # truncado, vacío o de otra versión: se vuelve a medir
            return None
        valores["paso"], valores["paso_audio"] = float(valores["paso"]), float(valores["paso_audio"])
        valores["ancho"] = int(valores["ancho"])
        return cls(**valores)


@dataclass(frozen=True)
class Evento:
    tipo: str
    inicio: float
    fin: float


@dataclass
class Tramo:
    inicio: float
    fin: float
    nota: int
    razones: list[str] = field(default_factory=list)


def _mmss(segundos: float) -> str:
    segundos = int(segundos)
    return f"{segundos // 60}:{segundos % 60:02d}"


def texto_evento(e: Evento) -> str:
    if e.tipo == "corte" or _mmss(e.inicio) == _mmss(e.fin):
        return t("analisis.evento-en", valor=t(NOMBRES[e.tipo]), valor2=_mmss(e.inicio))
    return t("analisis.evento-entre", valor=t(NOMBRES[e.tipo]), valor2=_mmss(e.inicio), valor3=_mmss(e.fin))


def _rachas(mascara: np.ndarray, paso: float, minimo: float, hueco: float) -> list[tuple[float, float]]:
    """Tramos donde la máscara es cierta, uniendo huecos cortos y descartando los cortos."""
    salida: list[list[float]] = []
    indices = np.flatnonzero(mascara)
    for i in indices:
        inicio, fin = i * paso, (i + 1) * paso
        if salida and inicio - salida[-1][1] <= hueco + 1e-9:
            salida[-1][1] = fin
        else:
            salida.append([inicio, fin])
    return [(round(a, 3), round(b, 3)) for a, b in salida if b - a >= minimo - 1e-9]


def _mediana_movil(x: np.ndarray, ancho: int) -> np.ndarray:
    if len(x) == 0:
        return x
    mitad = ancho // 2
    relleno = np.pad(x, mitad, mode="edge")
    return np.median(np.lib.stride_tricks.sliding_window_view(relleno, 2 * mitad + 1), axis=1)[:len(x)]


def _cortes(m: Medidas) -> list[float]:
    cortes, ultimo = [], -1e9
    for i, c in enumerate(m.cambio):
        confianza = m.movimiento[i, 2] if len(m.movimiento) > i else 1.0
        t = i * m.paso
        if c >= 0.5 and confianza < 0.15 and t - ultimo > 0.6:
            cortes.append(round(t, 3))
            ultimo = t
    return cortes


def eventos(m: Medidas, u: Umbrales | None = None) -> list[Evento]:
    u = u or Umbrales()
    salida: list[Evento] = []
    n = len(m.nitidez)
    if n:
        sub = m.medias <= u.subexposicion
        sobre = (m.quemados >= u.sobreexposicion) & (m.medias > 150)
        salida += [Evento("subexpuesto", a, b) for a, b in _rachas(sub, m.paso, 1.0, 0.6)]
        salida += [Evento("sobreexpuesto", a, b) for a, b in _rachas(sobre, m.paso, 1.0, 0.6)]
        cortes = _cortes(m)
        salida += [Evento("corte", t, t) for t in cortes]
        cerca_de_corte = np.zeros(n, bool)
        for t in cortes:
            i = int(round(t / m.paso))
            cerca_de_corte[max(0, i - 2):i + 3] = True
        # Movimiento: tirón (cambio del desplazamiento) y desplazamiento sostenido.
        # Con menos de 2 muestras por segundo (clips muy largos) pasa demasiado entre una y otra: no se juzga.
        medible = len(m.movimiento) == n and m.paso <= 0.5
        fiable = m.movimiento[:, 2] >= u.confianza if medible else np.zeros(n, bool)
        dx, dy = (m.movimiento[:, 0], m.movimiento[:, 1]) if medible else (np.zeros(n), np.zeros(n))
        tiron = np.zeros(n, np.float32)
        tiron[1:] = np.hypot(np.diff(dx), np.diff(dy)) / max(1, m.ancho)
        tiron[1:] *= fiable[1:] & fiable[:-1]
        ventana = max(3, round(1 / m.paso))
        movida = (_mediana_movil(tiron, ventana) > u.movida) & ~cerca_de_corte
        salida += [Evento("movida", a, b) for a, b in _rachas(movida, m.paso, 1.0, 0.6)]
        velocidad = np.hypot(dx, dy) / max(1, m.ancho)
        sostenido = _mediana_movil(np.where(fiable, velocidad, 0), ventana) >= u.barrido
        direccion = np.sign(_mediana_movil(np.where(fiable, dx, 0), ventana)) + 2 * np.sign(
            _mediana_movil(np.where(fiable, dy, 0), ventana))
        constante = np.zeros(n, bool)
        constante[1:] = direccion[1:] == direccion[:-1]
        barrido = sostenido & constante & ~movida
        barridos = _rachas(barrido, m.paso, u.barrido_s, 1.0)
        salida += [Evento("barrido", a, b) for a, b in barridos]
        # Desenfoque, juzgado frente a lo más nítido del propio clip.
        valido = ~sub & ~sobre & ~cerca_de_corte
        if valido.sum() >= 5:
            referencia = float(np.percentile(m.nitidez[valido], 80))
            if referencia > 20:
                borroso = valido & (m.nitidez < u.desenfoque * referencia)
                if borroso.sum() <= u.desenfoque_todo * valido.sum():
                    for a, b in _rachas(borroso, m.paso, 1.0, 0.6):
                        i, j = int(a / m.paso), int(b / m.paso)
                        en_marcha = float(np.median(velocidad[i:j])) >= u.barrido or any(
                            x < b and a < y for x, y in barridos)
                        salida.append(Evento("borroso_barrido" if en_marcha else "desenfoque", a, b))
    if len(m.sostenido_db):
        saturado = m.sostenido_db >= u.saturacion_db
        salida += [Evento("saturado", a, b) for a, b in _rachas(saturado, m.paso_audio, 0.05, 2.0)]
        silencio = m.rms_db < u.silencio_db
        salida += [Evento("silencio", a, b) for a, b in _rachas(silencio, m.paso_audio, u.silencio_s, 1.0)]
    return sorted(salida, key=lambda e: (e.inicio, e.tipo))


def referencia_nitidez(m: Medidas) -> float:
    return float(np.median(m.nitidez)) if len(m.nitidez) else 0.0


def _trozos(inicio: float, fin: float) -> list[tuple[float, float]]:
    largo = fin - inicio
    if largo <= TRAMO_MAXIMO:
        return [(inicio, fin)]
    partes = int(np.ceil(largo / TRAMO_MAXIMO))
    paso = largo / partes
    return [(round(inicio + k * paso, 3), round(inicio + (k + 1) * paso, 3)) for k in range(partes)]


def tramos(m: Medidas, evs: list[Evento], duracion: float, pesos: dict | None = None,
           nitidez_proyecto: float | None = None) -> list[Tramo]:
    """Parte el clip por cambios de plano en tramos de 2–8 s y da a cada uno una nota 0–100 con su porqué.
    `nitidez_proyecto`: la mediana de nitidez de todo el proyecto (para premiar lo más nítido)."""
    pesos = {**PESOS, **(pesos or {})}
    if duracion <= 0:
        return []
    bordes = [0.0] + [e.inicio for e in evs if e.tipo == "corte" and 0 < e.inicio < duracion] + [duracion]
    piezas: list[tuple[float, float]] = []
    for a, b in zip(bordes, bordes[1:]):
        if piezas and b - a < TRAMO_MINIMO:
            piezas[-1] = (piezas[-1][0], b)     # un plano muy corto se une al anterior
        else:
            piezas.append((a, b))
    if len(piezas) > 1 and piezas[0][1] - piezas[0][0] < TRAMO_MINIMO:
        piezas[1] = (piezas[0][0], piezas[1][1])
        piezas.pop(0)
    salida = []
    for a, b in [t for pieza in piezas for t in _trozos(*pieza)]:
        nota, razones, vetado = 100, [], False
        for e in evs:
            if e.tipo in ("corte",) or pesos.get(e.tipo, 0) <= 0:
                if e.tipo == "barrido" and e.inicio < b and a < e.fin:
                    razones.append(t("analisis.transicion", valor=texto_evento(e)))
                continue
            comun = min(b, e.fin) - max(a, e.inicio)
            if comun >= min(0.5, 0.3 * (b - a)):
                nota -= pesos[e.tipo]
                razones.append(f"−{pesos[e.tipo]}: {texto_evento(e)}")
                vetado = vetado or (e.tipo in VETAN and comun >= 0.5 * (b - a))
        if nitidez_proyecto and len(m.nitidez):
            i, j = int(a / m.paso), max(int(a / m.paso) + 1, int(b / m.paso))
            propia = float(np.median(m.nitidez[i:j])) if len(m.nitidez[i:j]) else 0.0
            extra = int(round(BONUS_NITIDEZ * min(1.0, max(0.0, propia / nitidez_proyecto - 1))))
            if extra:
                nota += extra
                razones.append(t("analisis.nitidez", extra=extra))
        if vetado and nota > NOTA_VETADA:
            nota = NOTA_VETADA
            razones.append(t("analisis.nota-limitada", NOTA_VETADA=NOTA_VETADA))
        salida.append(Tramo(round(a, 3), round(b, 3), max(0, min(100, nota)), razones))
    return salida
