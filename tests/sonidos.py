"""Sonido sintético con semilla fija para las pruebas de sincronía y beats (sin material real).

`escena` hace de lo que pasa delante de las cámaras (ruido que sube y baja sin repetirse, como
gente hablando); `como_camara` es lo que graba un aparato que empieza en otro momento, con otro
volumen, su propio ruido y, si se quiere, un reloj que va un poco distinto; `cancion` tiene un
tempo conocido.
"""

import subprocess
import wave
from pathlib import Path

import numpy as np

HZ = 48000


def escena(semilla: int, segundos: float, hz: int = HZ) -> np.ndarray:
    rng = np.random.default_rng(semilla)
    n = int(segundos * hz)
    envolvente = np.empty(n, dtype=np.float32)
    lleno = 0
    while lleno < n:
        largo = int(rng.uniform(0.05, 0.4) * hz)
        envolvente[lleno:lleno + largo] = rng.lognormal(-1.5, 1.0) if rng.random() > 0.25 else 0.01
        lleno += largo
    ruido = rng.standard_normal(n).astype(np.float32)
    ruido = np.convolve(ruido, np.ones(6, dtype=np.float32) / 6, mode="same")   # menos agudos, como una voz
    sonido = ruido * envolvente
    # Nivel de una voz normal: el 99 % de las muestras por debajo de 0,5 (los picos se recortan).
    return np.clip(sonido / max(float(np.percentile(np.abs(sonido), 99)), 1e-9) * 0.5, -1, 1).astype(np.float32)


def como_camara(sonido: np.ndarray, desfase_s: float = 0.0, ruido: float = 0.05, ganancia: float = 0.5,
                hz_real: float = float(HZ), segundos: float | None = None, semilla: int | None = None,
                hz: int = HZ) -> np.ndarray:
    """Lo que graba un aparato que arranca `desfase_s` segundos después de empezar la escena (negativo:
    antes, con silencio delante). `hz_real`: muestras por segundo reales de su reloj (deriva)."""
    if semilla is None:   # cada aparato, su propio ruido (si fuera el mismo, encajarían por el ruido)
        semilla = abs(hash((round(desfase_s * 1000), segundos, ruido, ganancia, hz_real))) % (2 ** 32)
    rng = np.random.default_rng(semilla)
    inicio = int(round(desfase_s * hz))
    total = len(sonido) - inicio if segundos is None else int(segundos * hz)
    trozo = np.zeros(total, dtype=np.float32)
    desde, hasta = max(inicio, 0), min(inicio + total, len(sonido))
    if hasta > desde:
        trozo[desde - inicio:hasta - inicio] = sonido[desde:hasta]
    if hz_real != hz:   # su reloj va distinto: graba `hz_real` muestras cada segundo de verdad
        instantes = np.arange(int(total * hz_real / hz)) * (hz / hz_real)
        trozo = np.interp(instantes, np.arange(total), trozo).astype(np.float32)
    trozo = trozo * ganancia + rng.standard_normal(len(trozo)).astype(np.float32) * ruido * ganancia
    return np.clip(trozo, -1, 1).astype(np.float32)


def cancion(bpm: float, segundos: float, con_estribillo: bool = False, semilla: int = 7, hz: int = HZ,
            primer_golpe: float = 0.0) -> np.ndarray:
    """Bombo en cada beat, platillo a contratiempo y una nota distinta por beat. Con estribillo, un
    bloque de 8 compases que se repite idéntico de principio a fin."""
    rng = np.random.default_rng(semilla)
    n = int(segundos * hz)
    sonido = np.zeros(n + hz, dtype=np.float32)
    paso = 60.0 / bpm
    t = np.arange(int(0.25 * hz)) / hz
    bombo = (np.sin(2 * np.pi * 60 * t) * np.exp(-t * 18)).astype(np.float32)
    beats = int((segundos - primer_golpe) / paso)
    notas = rng.integers(0, 24, size=beats)
    platos = rng.standard_normal((beats, int(0.05 * hz))).astype(np.float32)
    if con_estribillo:
        notas = np.resize(notas[:32], beats)
        platos = np.resize(platos[:32], platos.shape)
    caida = np.exp(-np.arange(platos.shape[1]) / hz * 80).astype(np.float32)
    for k in range(beats):
        en = int((primer_golpe + k * paso) * hz)
        sonido[en:en + len(bombo)] += bombo
        medio = int((primer_golpe + (k + 0.5) * paso) * hz)
        sonido[medio:medio + platos.shape[1]] += platos[k] * caida * 0.3
        nota = (np.sin(2 * np.pi * 220 * 2 ** (notas[k] / 12) * t) * np.exp(-t * 6) * 0.25).astype(np.float32)
        sonido[en:en + len(nota)] += nota
    sonido = sonido[:n]
    return (sonido / max(float(np.abs(sonido).max()), 1e-9) * 0.8).astype(np.float32)


def guardar_wav(ruta: Path, sonido: np.ndarray, canales: int = 1, hz: int = HZ, solo_canal: int | None = None) -> Path:
    """`solo_canal`: el sonido va solo en ese canal (desde 0) y los demás quedan en silencio."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    enteros = (np.clip(sonido, -1, 1) * 32767).astype("<i2")
    todos = np.repeat(enteros[:, None], canales, axis=1)
    if solo_canal is not None:
        todos[:, [c for c in range(canales) if c != solo_canal]] = 0
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(canales)
        w.setsampwidth(2)
        w.setframerate(hz)
        w.writeframes(todos.tobytes())
    return ruta


def guardar_clip(ffmpeg: Path, ruta: Path, sonido: np.ndarray | None, fps: int = 25, canales: int = 2,
                 segundos: float | None = None, hz: int = HZ) -> Path:
    """Un vídeo pequeño con ese sonido (o mudo si `sonido` es None)."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    segundos = segundos if segundos is not None else len(sonido) / hz
    orden = [str(ffmpeg), "-v", "error", "-y", "-f", "lavfi", "-i",
             f"testsrc=size=160x90:rate={fps}:duration={segundos}"]
    wav = ruta.with_suffix(".tmp.wav")
    if sonido is not None:
        guardar_wav(wav, sonido, hz=hz)
        orden += ["-i", str(wav), "-c:a", "aac", "-b:a", "128k", "-ac", str(canales), "-shortest"]
    orden += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(ruta)]
    try:
        subprocess.run(orden, check=True, stdin=subprocess.DEVNULL, timeout=120)
    finally:
        wav.unlink(missing_ok=True)
    return ruta


def a_8k(sonido: np.ndarray) -> np.ndarray:
    """De 48 kHz en coma flotante al mono de 8 kHz en int16 que usa la app."""
    n = len(sonido) // 6 * 6
    return (sonido[:n].reshape(-1, 6).mean(axis=1) * 32767).astype(np.int16)
