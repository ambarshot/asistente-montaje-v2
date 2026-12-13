"""El sonido de un clip para compararlo con otros: mono pequeño sacado con ffmpeg y su «huella».

La huella resume cómo cambia la energía del sonido en 8 bandas, 100 veces por segundo. No depende
del volumen ni del micrófono, así que dos aparatos que grabaron lo mismo dan huellas parecidas.
El original solo se lee; el temporal va a la carpeta que se indique y se borra siempre.
"""

import uuid
from pathlib import Path

import numpy as np

from asistente.idiomas import t
from asistente.fichas import Ficha
from asistente.procesos import FfmpegFallido, ejecutar_ffmpeg

HZ = 8000            # muestras por segundo del mono que se compara
HZ_HUELLA = 100      # valores por segundo de la huella
BANDAS = 8
DURACION_MINIMA = 3.0    # s: con menos no hay con qué comparar
SILENCIO = 30            # nivel (de 32767) por debajo del cual el clip se da por mudo
_VENTANA = 256           # 32 ms
_SALTO = HZ // HZ_HUELLA
_TROZO = 60 * HZ_HUELLA  # la huella se calcula de minuto en minuto para no llenar la memoria
_PISTAS_A_PROBAR = 3     # si la primera pista no se puede leer (p. ej. `apac` del iPhone), la siguiente


class SinSonido(Exception):
    """El clip no tiene sonido que sirva para comparar (sin pista, mudo o demasiado corto). `pasajero`: no se ha
    podido leer esta vez (ffmpeg parado, disco lento): no se apunta, la próxima vez se vuelve a intentar."""

    def __init__(self, mensaje: str, pasajero: bool = False):
        super().__init__(mensaje)
        self.pasajero = pasajero


def sacar_mono(ctx, ffmpeg: Path, ficha: Ficha, tmp: Path) -> np.ndarray:
    """El sonido del clip a 8 kHz, mono (todos los canales de la pista mezclados), como int16."""
    if not ficha.canales_audio:
        raise SinSonido(t("voz.sin-sonido"))
    if float(ficha.duracion) < DURACION_MINIMA:
        raise SinSonido(t("voz.audio-corto", DURACION_MINIMA=DURACION_MINIMA))
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    parte = tmp / f"sonido-{uuid.uuid4().hex}.parte"
    try:
        fallo = None
        for pista in range(_PISTAS_A_PROBAR):
            try:
                ejecutar_ffmpeg(ctx, [str(ffmpeg), "-y", "-v", "error", "-i", str(ficha.ruta), "-map", f"0:a:{pista}",
                                      "-vn", "-sn", "-dn", "-ac", "1", "-ar", str(HZ), "-f", "s16le", str(parte)],
                                float(ficha.duracion))
            except FfmpegFallido as error:
                fallo = fallo or error
                continue
            mono = np.fromfile(parte, dtype="<i2")
            break
        else:
            raise SinSonido(t("sonido.no-leido"), pasajero=True) from fallo
    finally:
        parte.unlink(missing_ok=True)
    if len(mono) < DURACION_MINIMA * HZ:
        raise SinSonido(t("sonido.audio-corto", DURACION_MINIMA=DURACION_MINIMA))
    if int(np.abs(mono[::7]).max()) < SILENCIO:
        raise SinSonido(t("sonido.silencio"))
    return mono


def _filtros() -> np.ndarray:
    """8 bandas repartidas en escala logarítmica entre 100 y 3800 Hz, sobre el espectro de la ventana."""
    frecuencias = np.fft.rfftfreq(_VENTANA, 1 / HZ)
    bordes = np.geomspace(100, 3800, BANDAS + 1)
    return np.stack([((frecuencias >= bordes[k]) & (frecuencias < bordes[k + 1])).astype(np.float32)
                     for k in range(BANDAS)])


_FILTROS = _filtros()
_HANN = np.hanning(_VENTANA).astype(np.float32)


def huella(muestras: np.ndarray) -> np.ndarray:
    """Forma [n, 8], float32: cambio de la energía (en logaritmo) de cada banda, normalizado."""
    cuantas = (len(muestras) - _VENTANA) // _SALTO + 1
    if cuantas < 2:
        return np.zeros((0, BANDAS), dtype=np.float32)
    energia = np.empty((cuantas, BANDAS), dtype=np.float32)
    for desde in range(0, cuantas, _TROZO):
        hasta = min(desde + _TROZO, cuantas)
        trozo = muestras[desde * _SALTO:(hasta - 1) * _SALTO + _VENTANA].astype(np.float32)
        ventanas = np.lib.stride_tricks.sliding_window_view(trozo, _VENTANA)[::_SALTO]
        espectro = np.abs(np.fft.rfft(ventanas * _HANN, axis=1)).astype(np.float32) ** 2
        energia[desde:hasta] = espectro @ _FILTROS.T
    # Un suelo por banda (su nivel habitual): así los vaivenes del ruido de fondo en los silencios
    # pesan poco y lo que cuenta es lo que suena por encima.
    energia += np.median(energia, axis=0) + 1.0
    np.log(energia, out=energia)
    cambio = np.diff(energia, axis=0, prepend=energia[:1])
    cambio -= cambio.mean(axis=0)
    cambio /= cambio.std(axis=0) + 1e-6
    return cambio
