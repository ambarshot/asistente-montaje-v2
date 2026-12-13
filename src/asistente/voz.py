"""Transcripción con faster-whisper, en local (portado de la v1, que funcionaba).

- Con NVIDIA: modelo large-v3 en la tarjeta. Las DLL de CUDA que faltan (cuBLAS y cuDNN) se descargan
  la primera vez (no van en el instalador).
- Sin NVIDIA (o si CUDA falla): un modelo más pequeño en el procesador, según el equipo.
- Modelos y CUDA en la carpeta de datos del usuario (`modelos`, `cuda`), nunca en el proyecto.
- Filtro de voz (VAD) y fuera las frases que Whisper suele inventarse en silencios o con música.
- Siempre lo mismo para el mismo audio (temperatura 0): transcribir de nuevo no deshace correcciones.
"""

import ctypes
import difflib
import gc
import os
import re
import unicodedata
import uuid
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Callable

import numpy as np

from asistente.idiomas import t
from asistente import descargas
from asistente.descargas import Archivo
from asistente.procesos import FfmpegFallido, ejecutar_ffmpeg
from asistente.rutas import carpeta_datos

FRECUENCIA = 16000
VAD = {"min_silence_duration_ms": 500, "speech_pad_ms": 200}
AJUSTES = dict(task="transcribe", beam_size=5, word_timestamps=True, condition_on_previous_text=False,
               vad_filter=True, vad_parameters=VAD, temperature=0.0, no_speech_threshold=0.6,
               log_prob_threshold=-1.0, compression_ratio_threshold=2.4)
BUCLE = 2.4            # compresión del texto a partir de la que Whisper se ha quedado repitiendo
ANTIREPETICION = 1.1   # penalización suave a repetir, solo al repetir un trozo en bucle
DURACION_MINIMA = 2.0  # s: con menos no se transcribe

# nombre: (repositorio en Hugging Face, texto, tamaño aproximado en bytes)
MODELOS = {
    "large-v3": ("Systran/faster-whisper-large-v3", "Large v3 (el más preciso, con NVIDIA)", 3_090_000_000),
    "medium": ("Systran/faster-whisper-medium", "Medium (procesador potente)", 1_530_000_000),
    "small": ("Systran/faster-whisper-small", "Small (equipos modestos)", 485_000_000),
    "tiny": ("Systran/faster-whisper-tiny", "Tiny (solo pruebas)", 76_000_000),
}
ARCHIVOS_MODELO = ("config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.json",
                   "vocabulary.txt")
PAQUETES_CUDA = [("nvidia-cublas-cu12", "12.8.4.1", 567_000_000), ("nvidia-cudnn-cu12", "9.6.0.74", 502_000_000)]
DLLS_CUDA = ("cublas64_12.dll", "cublasLt64_12.dll", "cudnn64_9.dll", "cudnn_ops64_9.dll", "cudnn_cnn64_9.dll",
             "cudnn_graph64_9.dll")
MARCA_COMPLETO = "listo.json"     # se escribe solo cuando la descarga ha terminado entera
IDIOMAS = {"es": "Español", "ca": "Valenciano / catalán", "en": "Inglés", "auto": "Automático"}


class ErrorVoz(RuntimeError):
    """Fallo de la transcripción, con un mensaje en lenguaje sencillo."""


class SinVoz(Exception):
    """El clip no tiene sonido que transcribir (sin pista o demasiado corto). Es para siempre."""


class LecturaFallida(Exception):
    """ffmpeg no ha podido sacar el sonido esta vez (disco lleno, tiempo…): no se guarda, se reintenta."""


# ---------------------------------------------------------------- dónde y con qué

def carpeta_modelos() -> Path:
    return carpeta_datos() / "modelos"


def carpeta_cuda() -> Path:
    return carpeta_datos() / "cuda"


def memoria_total() -> int:
    """Bytes de RAM del equipo (0 si no se sabe)."""
    if os.name != "nt":
        return 0

    class Estado(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]

    estado = Estado()
    estado.dwLength = ctypes.sizeof(Estado)
    return estado.ullTotalPhys if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(estado)) else 0


@lru_cache(maxsize=None)
def hay_nvidia() -> bool:
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def modelo_recomendado(gpu: bool, memoria: int | None = None, nucleos: int | None = None) -> str:
    """large-v3 con NVIDIA. Por procesador: medium si el equipo va sobrado, si no small."""
    if gpu:
        return "large-v3"
    memoria = memoria_total() if memoria is None else memoria
    nucleos = (os.cpu_count() or 4) if nucleos is None else nucleos
    return "medium" if memoria >= 15 * 2**30 and nucleos >= 8 else "small"


def cuda_lista() -> bool:
    return all((carpeta_cuda() / dll).is_file() for dll in DLLS_CUDA)


def _marcar_completo(carpeta: Path) -> None:
    (Path(carpeta) / MARCA_COMPLETO).write_text("{}", encoding="utf-8")


def activar_cuda() -> None:
    """Para que ctranslate2 encuentre las DLL descargadas."""
    carpeta = carpeta_cuda()
    if carpeta.is_dir() and str(carpeta) not in os.environ.get("PATH", ""):
        os.environ["PATH"] = str(carpeta) + os.pathsep + os.environ.get("PATH", "")
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(str(carpeta))


def descargar_cuda(ctx, avance=None) -> None:
    """Baja de PyPI los paquetes oficiales de NVIDIA y saca solo sus .dll (el resto se borra)."""
    if cuda_lista():
        return
    archivos = []
    for paquete, version, _tamano in PAQUETES_CUDA:
        datos = descargas.leer_json(f"https://pypi.org/pypi/{paquete}/{version}/json")
        rueda = next((f for f in datos.get("urls", []) if f["filename"].endswith("win_amd64.whl")), None)
        if not rueda:
            raise ErrorVoz(t("voz.falta-paquete", paquete=paquete, version=version))
        archivos.append(Archivo(rueda["url"], carpeta_cuda() / "descargas" / rueda["filename"], rueda["size"],
                                rueda["digests"]["sha256"]))
    descargas.descargar_varios(ctx, archivos, avance)
    for a in archivos:
        descargas.extraer(a.destino, carpeta_cuda(), lambda n: n.lower().endswith(".dll") and "/bin/" in n)
    if not cuda_lista():
        raise ErrorVoz(t("voz.cuda-incompleta"))
    _marcar_completo(carpeta_cuda())
    for a in archivos:
        a.destino.unlink(missing_ok=True)


def tamano_descarga_cuda() -> int:
    return 0 if cuda_lista() else sum(t for *_x, t in PAQUETES_CUDA)


def ruta_modelo(nombre: str) -> Path:
    return carpeta_modelos() / nombre


def carpeta_lista(ruta: Path) -> bool:
    """Descarga terminada (marca) o, en las descargas de antes de la marca, todos los archivos, vocabulario
    incluido (es lo último que se baja: si se cortó, falta)."""
    ruta = Path(ruta)
    if (ruta / MARCA_COMPLETO).is_file():
        return True
    return (all((ruta / a).is_file() for a in ("model.bin", "config.json", "tokenizer.json"))
            and any((ruta / a).is_file() for a in ("vocabulary.json", "vocabulary.txt")))


def modelo_listo(nombre: str) -> bool:
    return carpeta_lista(ruta_modelo(nombre))


def tamano_descarga_modelo(nombre: str) -> int:
    return 0 if modelo_listo(nombre) else MODELOS[nombre][2]


def descargar_modelo(ctx, nombre: str, avance=None) -> Path:
    if modelo_listo(nombre):
        return ruta_modelo(nombre)
    repo = MODELOS[nombre][0]
    lista = descargas.leer_json(f"https://huggingface.co/api/models/{repo}/tree/main")
    archivos = [Archivo(f"https://huggingface.co/{repo}/resolve/main/{f['path']}", ruta_modelo(nombre) / f["path"],
                        f.get("size", 0), (f.get("lfs") or {}).get("oid", ""))
                for f in lista if f.get("type") == "file" and f["path"] in ARCHIVOS_MODELO]
    if not any(a.destino.name == "model.bin" for a in archivos):
        raise ErrorVoz(t("voz.falta-modelo", nombre=nombre))
    descargas.descargar_varios(ctx, archivos, avance)
    _marcar_completo(ruta_modelo(nombre))
    return ruta_modelo(nombre)


# ---------------------------------------------------------------- audio

def leer_audio(ctx, ffmpeg: Path, ficha, tmp: Path) -> np.ndarray:
    """El sonido del clip en mono a 16 kHz (float32), como lo quiere Whisper. Prueba las primeras pistas
    (la `apac` del iPhone no se deja leer y se pasa a la siguiente). El temporal se borra siempre."""
    if not ficha.canales_audio:
        raise SinVoz(t("voz.sin-sonido"))
    if float(ficha.duracion) < DURACION_MINIMA:
        raise SinVoz(t("voz.audio-corto", DURACION_MINIMA=DURACION_MINIMA))
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    parte = tmp / f"voz-{uuid.uuid4().hex}.parte"
    try:
        for pista in range(3):
            try:
                ejecutar_ffmpeg(ctx, [str(ffmpeg), "-y", "-v", "error", "-i", str(ficha.ruta), "-map", f"0:a:{pista}",
                                      "-vn", "-sn", "-dn", "-ac", "1", "-ar", str(FRECUENCIA), "-f", "f32le",
                                      str(parte)], float(ficha.duracion))
            except FfmpegFallido:
                continue
            return np.fromfile(parte, dtype="<f4")
        raise LecturaFallida(t("voz.audio-ffmpeg"))
    finally:
        parte.unlink(missing_ok=True)


# ---------------------------------------------------------------- resultado

@dataclass
class Palabra:
    inicio: float
    fin: float
    texto: str   # con su espacio y su puntuación, como lo da Whisper (" José,")
    prob: float = 1.0


@dataclass
class Frase:
    inicio: float
    fin: float
    texto: str
    palabras: list[Palabra] = field(default_factory=list)

    @classmethod
    def desde_dict(cls, d: dict) -> "Frase":
        return cls(d["inicio"], d["fin"], d["texto"], [Palabra(**p) for p in d.get("palabras", [])])


@dataclass
class Resultado:
    idioma: str
    probabilidad_idioma: float
    duracion: float
    voz: float   # segundos con voz según el filtro
    frases: list[Frase] = field(default_factory=list)

    @property
    def sin_voz(self) -> bool:
        return not self.frases

    def a_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def desde_dict(cls, d: dict) -> "Resultado":
        return cls(d.get("idioma", ""), d.get("probabilidad_idioma", 0), d.get("duracion", 0), d.get("voz", 0),
                   [Frase.desde_dict(f) for f in d.get("frases", [])])


# ---------------------------------------------------------------- frases inventadas

def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes ni puntuación: para comparar y buscar."""
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", texto)).strip()


INVENTADAS_SIEMPRE = ("amara org", "subtitulos realizados por", "subtitulado por", "subtitulos por la comunidad",
                      "transcripcion realizada por", "www ", "http")
INVENTADAS_DUDOSAS = ("gracias por ver", "suscribete", "dale like", "nos vemos en el proximo", "gracias por su atencion",
                      "musica", "aplausos", "risas", "thank you for watching", "thanks for watching", "you")


def es_inventada(texto: str, prob_no_voz: float, logprob: float) -> bool:
    n = normalizar(texto)
    if not n:
        return True
    if any(x in n for x in INVENTADAS_SIEMPRE):
        return True
    dudosa = any(n == x or n.startswith(x) for x in INVENTADAS_DUDOSAS)
    return dudosa and (prob_no_voz > 0.3 or logprob < -0.7)


def repetitiva(texto: str) -> bool:
    """«sí sí sí sí sí sí sí…»: típico bucle de Whisper con ruido."""
    palabras = normalizar(texto).split()
    return len(palabras) >= 8 and len(set(palabras)) <= max(2, len(palabras) // 6)


# ---------------------------------------------------------------- motor

class Motor:
    """Un modelo cargado. Se carga una vez por preparación y se suelta al terminar."""

    def __init__(self, nombre: str, gpu: bool):
        from faster_whisper import WhisperModel
        if gpu:
            activar_cuda()
        self.nombre, self.gpu = nombre, gpu
        hilos = max(1, (os.cpu_count() or 4) - 1)
        self.modelo = WhisperModel(str(ruta_modelo(nombre)), device="cuda" if gpu else "cpu",
                                   compute_type="float16" if gpu else "int8", cpu_threads=0 if gpu else hilos)

    def cerrar(self) -> None:
        self.modelo = None
        gc.collect()

    idioma_por_defecto = "es"   # el paso pone el del proyecto

    def idioma_de(self, audio: np.ndarray, defecto: str = "es") -> tuple[str, float]:
        """Detección automática. Si no está clara (clips cortos), `defecto` (el idioma del proyecto)."""
        try:
            idioma, prob, _todos = self.modelo.detect_language(audio, vad_filter=True)
        except Exception:
            return defecto, 0.0
        return (idioma, prob) if prob >= 0.6 else (defecto, prob)

    def _segmentos(self, ctx, audio, idioma, pistas, avance, desplazamiento=0.0, **extra):
        duracion = len(audio) / FRECUENCIA
        generador, info = self.modelo.transcribe(audio, language=idioma, hotwords=pistas, **{**AJUSTES, **extra})
        segmentos = []
        for s in generador:   # se van generando: se puede cancelar entre frase y frase
            ctx.comprobar_cancelado()
            if avance and duracion:
                avance(min(1.0, s.end / duracion))
            segmentos.append((s, desplazamiento))
        return segmentos, getattr(info, "duration_after_vad", 0) or 0

    def _pasada(self, ctx, audio, idioma, pistas, avance, desplazamiento=0.0) -> tuple[list[Frase], float]:
        """Una pasada. Los trozos en bucle se repiten con una penalización suave a repetir."""
        segmentos, voz_s = self._segmentos(ctx, audio, idioma, pistas, avance)
        i = len(segmentos) - 1
        while i >= 0:   # de atrás adelante, para no descolocar lo que queda por mirar
            if segmentos[i][0].compression_ratio <= BUCLE:
                i -= 1
                continue
            fin = i
            while i > 0 and segmentos[i - 1][0].compression_ratio > BUCLE:
                i -= 1
            a = max(0.0, segmentos[i][0].start - 0.2)
            b = segmentos[fin + 1][0].start if fin + 1 < len(segmentos) else len(audio) / FRECUENCIA
            otra, _v = self._segmentos(ctx, audio[int(a * FRECUENCIA):int(b * FRECUENCIA)], idioma, pistas, None, a,
                                       repetition_penalty=ANTIREPETICION)
            if otra and max(s.compression_ratio for s, _d in otra) < max(s.compression_ratio
                                                                        for s, _d in segmentos[i:fin + 1]):
                segmentos[i:fin + 1] = otra
            i -= 1
        frases = []
        for s, d in segmentos:
            if es_inventada(s.text, s.no_speech_prob, s.avg_logprob) or repetitiva(s.text):
                continue
            d += desplazamiento
            palabras = [Palabra(round(w.start + d, 3), round(w.end + d, 3), w.word, round(w.probability, 3))
                        for w in (s.words or [])]
            frases.append(Frase(round(s.start + d, 3), round(s.end + d, 3), s.text.strip(), palabras))
        return frases, voz_s

    def transcribir(self, ctx, audio: np.ndarray, idioma: str = "es",
                    avance: Callable[[float], None] | None = None) -> Resultado:
        """Sin glosario: es lo más fiel (con el glosario como pista, Whisper a veces se come frases)."""
        duracion = len(audio) / FRECUENCIA
        prob_idioma = 1.0
        if idioma == "auto":
            idioma, prob_idioma = self.idioma_de(audio, self.idioma_por_defecto)
        frases, voz_s = self._pasada(ctx, audio, idioma, None, avance)
        return Resultado(idioma, round(prob_idioma, 3), round(duracion, 3), round(voz_s, 3), frases)

    def repasar(self, ctx, audio: np.ndarray, frases: list[Frase], idioma: str, glosario: list[str],
                terminos: list[str] | None = None) -> list["Injerto"]:
        """Las frases donde parece haber un término mal escrito se vuelven a pasar con el glosario como
        pista; del repaso solo se toma el término (ver `injertar`). Cambia `frases` en el sitio."""
        terminos = glosario if terminos is None else terminos
        duracion, pistas, hechos = len(audio) / FRECUENCIA, ", ".join(glosario), []
        for i, f in enumerate(frases):
            if not puede_tener(f.texto, terminos):
                continue
            a, b = max(0.0, f.inicio - 0.2), min(duracion, f.fin + 0.2)
            nuevas, _v = self._pasada(ctx, audio[int(a * FRECUENCIA):int(b * FRECUENCIA)], idioma, pistas, None,
                                      desplazamiento=a)
            repaso = unir(nuevas)
            injerto = injertar(f, repaso, terminos) if repaso else None
            if injerto:
                frases[i], cambios = injerto
                hechos += cambios
        return hechos


def necesita_repaso(frases: list[Frase], terminos: list[str]) -> bool:
    return bool(terminos) and any(puede_tener(f.texto, terminos) for f in frases)


def unir(frases: list[Frase]) -> Frase | None:
    if not frases:
        return None
    return Frase(frases[0].inicio, frases[-1].fin, " ".join(f.texto for f in frases),
                 [p for f in frases for p in f.palabras])


def _sin_espacios(texto: str) -> str:
    return normalizar(texto).replace(" ", "")


def puede_tener(texto: str, glosario: list[str], parecido: float = 0.6) -> bool:
    """¿Hay en la frase algo que se parece a un término del glosario, pero no está bien escrito?"""
    palabras = normalizar(texto).split()
    for termino in glosario:
        t = normalizar(termino)
        if not t or f" {t} " in f" {' '.join(palabras)} ":
            continue
        n = len(t.split())
        objetivo = t.replace(" ", "")
        if len(objetivo) < 5:
            continue
        for largo in {max(1, n - 1), n, n + 1}:
            for i in range(len(palabras) - largo + 1):
                trozo = "".join(palabras[i:i + largo])
                if (abs(len(trozo) - len(objetivo)) <= max(2, len(objetivo) // 3)
                        and difflib.SequenceMatcher(None, trozo, objetivo).ratio() >= parecido):
                    return True
    return False


def repaso_aceptable(vieja: Frase, nueva: Frase, glosario: list[str]) -> bool:
    v, n = normalizar(vieja.texto), normalizar(nueva.texto)
    trae = any(f" {normalizar(t)} " in f" {n} " and f" {normalizar(t)} " not in f" {v} " for t in glosario)
    return trae and difflib.SequenceMatcher(None, _sin_espacios(v), _sin_espacios(n)).ratio() >= 0.8


_BORDE = re.compile(r"^(\W*)(.*?)(\W*)$", re.DOTALL)


def _fichas(palabras: list[Palabra]) -> tuple[list[str], list[int]]:
    fichas, duenas = [], []
    for i, p in enumerate(palabras):
        for w in normalizar(p.texto).split():
            fichas.append(w)
            duenas.append(i)
    return fichas, duenas


def _enteras(duenas: list[int], i1: int, i2: int) -> bool:
    return (i1 == 0 or duenas[i1 - 1] != duenas[i1]) and (i2 == len(duenas) or duenas[i2] != duenas[i2 - 1])


@dataclass
class Injerto:
    original: str
    nuevo: str
    inicio: float


def injertar(vieja: Frase, nueva: Frase, glosario: list[str]) -> tuple[Frase, list[Injerto]] | None:
    """La frase de la primera pasada con los términos del glosario que ha traído el repaso. Todo lo demás
    (palabras, puntuación, mayúsculas, tiempos) se queda como estaba."""
    if not vieja.palabras or not nueva.palabras or not repaso_aceptable(vieja, nueva, glosario):
        return None
    v, n = normalizar(vieja.texto), normalizar(nueva.texto)
    nuevos = [normalizar(t) for t in glosario if f" {normalizar(t)} " in f" {n} " and f" {normalizar(t)} " not in f" {v} "]
    del_termino = {w for t in nuevos for w in t.split()}
    fv, dv = _fichas(vieja.palabras)
    fn, dn = _fichas(nueva.palabras)
    cambios = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, fv, fn, autojunk=False).get_opcodes():
        if op != "replace":
            continue
        traido = fn[j1:j2]
        if not all(w in del_termino for w in traido) or not any(len(w) >= 4 for w in traido):
            continue
        if difflib.SequenceMatcher(None, "".join(fv[i1:i2]), "".join(traido)).ratio() < 0.5:
            continue
        if _enteras(dv, i1, i2) and _enteras(dn, j1, j2):
            cambios.append((dv[i1], dv[i2 - 1] + 1, nueva.palabras[dn[j1]:dn[j2 - 1] + 1]))
    if not cambios:
        return None
    palabras, hechos = list(vieja.palabras), []
    for desde, hasta, nuevas in reversed(cambios):
        texto = "".join(p.texto for p in palabras[desde:hasta])
        espacio = texto[:len(texto) - len(texto.lstrip())]
        antes, viejo, despues = _BORDE.match(texto.strip()).groups()
        termino = _BORDE.match("".join(p.texto for p in nuevas).strip()).group(2)
        if viejo[:1].isupper() and termino[:1].islower():
            termino = termino[:1].upper() + termino[1:]
        hechos.insert(0, Injerto(viejo, termino, palabras[desde].inicio))
        palabras[desde:hasta] = [Palabra(palabras[desde].inicio, palabras[hasta - 1].fin,
                                         f"{espacio}{antes}{termino}{despues}", min(p.prob for p in nuevas))]
    return Frase(vieja.inicio, vieja.fin, "".join(p.texto for p in palabras).strip(), palabras), hechos
