"""Medir un clip con ffmpeg (como en la v1): imagen en gris a pocas muestras por segundo y sonido a 50 ms.

ffmpeg escribe a un temporal crudo del proyecto, que se lee por trozos (memoria acotada) y se borra
siempre. ffmpeg gira la imagen según la marca del móvil: se mide como se ve. El original solo se lee.
"""

import uuid
from pathlib import Path

import numpy as np

from asistente.analisis import Medidas
from asistente.procesos import FfmpegFallido, ejecutar_ffmpeg

HZ_AUDIO = 8000
VENTANA_AUDIO = 400        # 50 ms a 8 kHz
_TROZO = 600               # fotogramas por lectura


class NoMedible(Exception):
    """El clip no se puede medir (sin vídeo legible); se anota y se sigue."""


def muestras_por_segundo(duracion: float) -> float:
    """5 por segundo como la v1; menos en clips largos para que el temporal no pase de ~0,5 GB."""
    if duracion <= 20 * 60:
        return 5.0
    return 1.0 if duracion <= 2.5 * 3600 else 0.5


def _medidas_de_imagen(f: np.ndarray, anterior: np.ndarray | None, hann: np.ndarray):
    f32 = f.astype(np.float32)
    media = float(f32.mean())
    quemados = float((f >= 250).mean())
    lap = (-4 * f32[1:-1, 1:-1] + f32[:-2, 1:-1] + f32[2:, 1:-1] + f32[1:-1, :-2] + f32[1:-1, 2:])
    nitidez = float(lap.var())
    hist = np.histogram(f, bins=32, range=(0, 256))[0].astype(np.float32) / f.size
    if anterior is None:
        return media, quemados, nitidez, (0.0, 0.0, 0.0), 0.0, hist
    a = f32[::2, ::2] * hann
    b = anterior[0][::2, ::2] * hann
    cruzado = np.fft.rfft2(a) * np.conj(np.fft.rfft2(b))
    cruzado /= np.abs(cruzado) + 1e-6
    correlacion = np.fft.irfft2(cruzado, s=a.shape)
    pico = np.unravel_index(int(np.argmax(correlacion)), correlacion.shape)
    dy, dx = [p if p <= s // 2 else p - s for p, s in zip(pico, correlacion.shape)]
    confianza = float(correlacion[pico])
    cambio = float(0.5 * np.abs(hist - anterior[1]).sum())
    return media, quemados, nitidez, (2.0 * dx, 2.0 * dy, confianza), cambio, hist


def medir_imagen(ctx, ffmpeg: Path, ficha, tmp: Path, m: Medidas, al_avanzar=None) -> None:
    ancho_visto, alto_visto = max(1, ficha.ancho), max(1, ficha.alto)
    ancho = 320 if ancho_visto >= alto_visto else 180
    alto = max(2, int(round(ancho * alto_visto / ancho_visto / 2)) * 2)
    por_segundo = muestras_por_segundo(float(ficha.duracion))
    parte = Path(tmp) / f"imagen-{uuid.uuid4().hex}.parte"
    Path(tmp).mkdir(parents=True, exist_ok=True)
    try:
        try:
            ejecutar_ffmpeg(ctx, [str(ffmpeg), "-y", "-v", "error", "-i", str(ficha.ruta), "-map", "0:v:0", "-an",
                                  "-sn", "-dn", "-vf", f"fps={por_segundo:g},scale={ancho}:{alto},format=gray",
                                  "-f", "rawvideo", "-pix_fmt", "gray", str(parte)], float(ficha.duracion),
                            al_avanzar=al_avanzar)
        except FfmpegFallido as error:
            raise NoMedible("No he podido leer su imagen.") from error
        tamano = ancho * alto
        cuantos = parte.stat().st_size // tamano if parte.exists() else 0
        if cuantos == 0:
            raise NoMedible("No tiene imagen que medir.")
        datos = np.memmap(parte, dtype=np.uint8, mode="r", shape=(cuantos, alto, ancho))
        filas = []
        anterior = None
        hann = np.outer(np.hanning(len(range(0, alto, 2))), np.hanning(len(range(0, ancho, 2)))).astype(np.float32)
        try:
            for desde in range(0, cuantos, _TROZO):
                ctx.comprobar_cancelado()
                for f in np.array(datos[desde:desde + _TROZO]):
                    media, quemados, nitidez, mov, cambio, hist = _medidas_de_imagen(f, anterior, hann)
                    filas.append((media, quemados, nitidez, *mov, cambio))
                    anterior = (f.astype(np.float32), hist)
        finally:
            del datos
        tabla = np.array(filas, dtype=np.float32)
        m.paso, m.ancho = 1.0 / por_segundo, ancho
        m.medias, m.quemados, m.nitidez = tabla[:, 0], tabla[:, 1], tabla[:, 2]
        m.movimiento, m.cambio = tabla[:, 3:6].copy(), tabla[:, 6]
    finally:
        parte.unlink(missing_ok=True)


def _formas_de_leer(canales: int) -> list[list[str]]:
    """Cada canal por separado (como mucho los dos primeros): mezclar a mono suma los canales y se equivoca."""
    formas = [["-af", "pan=stereo|c0=c0|c1=c1"]] if canales >= 2 else []
    return formas + [["-ac", "1"]]


def medir_sonido(ctx, ffmpeg: Path, ficha, tmp: Path, m: Medidas, al_avanzar=None) -> None:
    """Nivel cada 50 ms por canal: RMS (potencia media de los canales) y «sostenido» (lo que alcanzan 3 muestras
    seguidas en el canal más alto, para no contar picos sueltos)."""
    if not ficha.canales_audio:
        return
    parte = Path(tmp) / f"nivel-{uuid.uuid4().hex}.parte"
    Path(tmp).mkdir(parents=True, exist_ok=True)
    try:
        canales = 0
        for pista in range(3):
            for forma in _formas_de_leer(ficha.canales_audio):
                try:
                    ejecutar_ffmpeg(ctx, [str(ffmpeg), "-y", "-v", "error", "-i", str(ficha.ruta), "-map",
                                          f"0:a:{pista}", "-vn", "-sn", "-dn", *forma, "-ar", str(HZ_AUDIO),
                                          "-f", "s16le", "-acodec", "pcm_s16le", str(parte)], float(ficha.duracion),
                                    al_avanzar=al_avanzar)
                    canales = 2 if forma[0] == "-af" else 1
                    break
                except FfmpegFallido:
                    continue
            if canales:
                break
        else:
            return
        cuantas = parte.stat().st_size // (2 * canales)
        sonido = (np.memmap(parte, dtype="<i2", mode="r", shape=(cuantas, canales)) if cuantas
                  else np.zeros((0, canales), np.int16))
        ventanas = cuantas // VENTANA_AUDIO
        rms, sostenido = np.empty(ventanas, np.float32), np.empty(ventanas, np.float32)
        for desde in range(0, ventanas, 20000):
            ctx.comprobar_cancelado()
            hasta = min(ventanas, desde + 20000)
            bloque = np.array(sonido[desde * VENTANA_AUDIO:hasta * VENTANA_AUDIO], dtype=np.float32) / 32768.0
            bloque = np.abs(bloque).reshape(hasta - desde, VENTANA_AUDIO, canales)
            rms[desde:hasta] = 20 * np.log10(np.sqrt((bloque ** 2).mean(axis=(1, 2))) + 1e-10)
            tres = np.minimum(np.minimum(bloque[:, :-2], bloque[:, 1:-1]), bloque[:, 2:]).max(axis=(1, 2))
            sostenido[desde:hasta] = 20 * np.log10(tres + 1e-10)
        del sonido
        m.paso_audio, m.rms_db, m.sostenido_db = VENTANA_AUDIO / HZ_AUDIO, rms, sostenido
    finally:
        parte.unlink(missing_ok=True)


def medir(ctx, ffmpeg: Path, ficha, tmp: Path, al_avanzar=None) -> Medidas:
    """Imagen (si es vídeo) y sonido. Lanza `NoMedible` si un vídeo no tiene imagen legible.
    `al_avanzar(fraccion)`: cuánto del clip va medido (0–1), para la barra de progreso."""
    m = Medidas()
    duracion = max(float(ficha.duracion or 0), 1e-6)
    partes = 2 if ficha.tipo == "video" else 1

    def avance(desde):
        return (lambda s: al_avanzar(min(1.0, (desde + s / duracion) / partes))) if al_avanzar else None

    if ficha.tipo == "video":
        medir_imagen(ctx, ffmpeg, ficha, tmp, m, avance(0))
    medir_sonido(ctx, ffmpeg, ficha, tmp, m, avance(partes - 1))
    return m
