"""Ficha técnica de un archivo a partir de los datos de ffprobe (función pura, sin leer disco).

Reglas de la skill medios-camaras: tipo por las pistas reales, giro, timecode, VFR,
pista apac del iPhone (Premiere no la ve), fecha y cámara.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from pathlib import Path

from asistente.tiempo import fps_desde_texto, segundos_a_fotogramas

FPS_ESTANDAR = [Fraction(24000, 1001), Fraction(24), Fraction(25), Fraction(30000, 1001),
                Fraction(30), Fraction(48), Fraction(50), Fraction(60000, 1001), Fraction(60),
                Fraction(100), Fraction(120000, 1001), Fraction(120)]
CODECS_IMAGEN = {"mjpeg", "png", "bmp", "tiff", "webp", "heif", "hevc_image", "gif", "jpegxl"}
CARPETAS_DE_TARJETA = {"PRIVATE", "M4ROOT", "CLIP", "XDROOT", "DCIM", "AVCHD", "BDMV", "STREAM",
                       "CONTENTS", "VIDEO", "CLIPS001", "MP_ROOT"}
_DCIM_SUB = re.compile(r"^\d{3}[A-Z_]{5}$", re.IGNORECASE)  # 100MSDCF, 100APPLE, 101CANON…
_AÑO_MINIMO = 2000


class FichaNoValida(Exception):
    """El archivo no tiene pistas de vídeo ni de audio utilizables."""


@dataclass(frozen=True)
class Ficha:
    ruta: Path
    tipo: str                 # "video" | "audio" | "foto"
    fps: Fraction | None
    fotogramas: int
    duracion: Fraction        # segundos
    ancho: int                # ya girado (vertical si el móvil grabó en vertical)
    alto: int
    rotacion: int             # 0, 90, 180, 270
    tc_inicio: str | None
    canales_audio: int        # los que ve el editor (sin la pista apac)
    frecuencia_audio: int
    fecha: datetime           # hora local, sin zona
    camara: str
    vfr: bool
    pistas_audio: tuple[int, ...] = ()   # canales de cada pista de audio que ve el editor, en su orden


def _fraccion(texto) -> Fraction | None:
    try:
        valor = Fraction(str(texto))
    except (ValueError, ZeroDivisionError, TypeError):
        return None
    return valor if valor > 0 else None


_TC = re.compile(r"^([01]\d|2[0-3]):[0-5]\d:[0-5]\d[:;.](\d\d)$")


def _entero(valor) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return 0


def _tc_valido(tc: str | None, fps: Fraction) -> str | None:
    coincide = _TC.match((tc or "").strip())
    if coincide and int(coincide.group(2)) < round(fps):
        return coincide.group(0)
    return None


def _estandar_mas_cercano(fps: Fraction) -> Fraction:
    return min(FPS_ESTANDAR, key=lambda e: abs(e - fps))


def _es_estandar(fps: Fraction, tolerancia=Fraction(2, 1000)) -> bool:
    return abs(_estandar_mas_cercano(fps) - fps) <= tolerancia


def _fps_y_vfr(v: dict) -> tuple[Fraction | None, bool]:
    nominal = fps_desde_texto(v.get("r_frame_rate"))
    media = fps_desde_texto(v.get("avg_frame_rate"))
    entrelazado = v.get("field_order") in {"tt", "bb", "tb", "bt"}
    if nominal and media and entrelazado and nominal == 2 * media:
        return media, False  # 25i: ffprobe da 50 de nominal y 25 de media
    if nominal is None and media is None:
        return None, False
    if nominal and nominal == media and not _es_estandar(nominal):
        return nominal, False  # constante pero no estándar (time-lapse a 15 fps…)
    vfr = False
    if nominal and media and abs(nominal - media) / nominal > Fraction(5, 10000):
        vfr = True
    if media and not _es_estandar(media):
        vfr = True
    for candidato in (nominal, media):
        if candidato and _es_estandar(candidato):
            return _estandar_mas_cercano(candidato), vfr
    return _estandar_mas_cercano(nominal or media), vfr


def _rotacion(v: dict) -> int:
    grados = None
    for lado in v.get("side_data_list") or []:
        if "rotation" in lado:
            grados = lado["rotation"]
    if grados is None:
        grados = (v.get("tags") or {}).get("rotate", 0)
    try:
        return round(float(grados)) % 360
    except (TypeError, ValueError):
        return 0


def _timecode(video: dict, streams: list, formato: dict) -> str | None:
    candidatos = [video.get("tags") or {}]
    candidatos += [s.get("tags") or {} for s in streams if s.get("codec_tag_string") == "tmcd"]
    candidatos.append(formato.get("tags") or {})
    for tags in candidatos:
        if tags.get("timecode"):
            return tags["timecode"]
    return None


def _es_apac(a: dict) -> bool:
    return "apac" in (a.get("codec_name"), a.get("codec_tag_string"))


def _fecha(tags: dict, streams: list, mtime: float) -> datetime:
    textos = [tags.get("com.apple.quicktime.creationdate"), tags.get("creation_time")]
    # Grabadoras BWF: «date» = 2026-11-10 y «creation_time» = 10:00:00 (hora local, por separado).
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", (tags.get("date") or "").strip()) and \
            re.fullmatch(r"\d{2}:\d{2}:\d{2}", (tags.get("creation_time") or "").strip()):
        textos.insert(0, f"{tags['date'].strip()}T{tags['creation_time'].strip()}")
    textos += [(s.get("tags") or {}).get("creation_time") for s in streams]
    for texto in textos:
        if not texto:
            continue
        try:
            fecha = datetime.fromisoformat(texto.strip())
        except ValueError:
            continue
        if fecha.tzinfo is not None:
            fecha = fecha.astimezone().replace(tzinfo=None)
        if _AÑO_MINIMO <= fecha.year <= datetime.now().year + 1:
            return fecha
    return datetime.fromtimestamp(mtime)


def _camara(tags: dict, ruta: Path) -> str:
    for marca, modelo in (("com.apple.quicktime.make", "com.apple.quicktime.model"),
                          ("com.android.manufacturer", "com.android.model"), ("make", "model")):
        texto = " ".join(t.strip() for t in (tags.get(marca), tags.get(modelo)) if t and t.strip())
        if texto:
            return texto
    for carpeta in ruta.parents:
        nombre = carpeta.name
        if nombre and nombre.upper() not in CARPETAS_DE_TARJETA and not _DCIM_SUB.match(nombre):
            return nombre
    return "Sin cámara"


def camara_por_carpeta(ruta: Path) -> str:
    """Sin metadatos (p. ej. fotos): el nombre de la carpeta, saltando las de la estructura de tarjeta."""
    return _camara({}, ruta)


def _camara_bwf(tags: dict) -> str | None:
    """Grabadoras (Zoom, Tascam, Sound Devices): el equipo va en los datos BWF del WAV."""
    for clave in ("encoded_by", "originator"):
        texto = (tags.get(clave) or "").strip()
        if texto and not texto.startswith("Lavf"):
            return texto
    encontrado = re.search(r"T=([^;,\r\n]+)", tags.get("coding_history") or "")
    return encontrado.group(1).strip() if encontrado else None


def ficha_a_dict(f: Ficha) -> dict:
    """Para guardar la ficha en la base de datos del proyecto (JSON)."""
    return {"ruta": str(f.ruta), "tipo": f.tipo, "fps": str(f.fps) if f.fps is not None else None,
            "fotogramas": f.fotogramas, "duracion": str(f.duracion), "ancho": f.ancho, "alto": f.alto,
            "rotacion": f.rotacion, "tc_inicio": f.tc_inicio, "canales_audio": f.canales_audio,
            "frecuencia_audio": f.frecuencia_audio, "fecha": f.fecha.isoformat(), "camara": f.camara,
            "vfr": f.vfr, "pistas_audio": list(f.pistas_audio)}


def _pistas_guardadas(d: dict) -> tuple[int, ...]:
    if "pistas_audio" in d:
        return tuple(d["pistas_audio"])
    # Ficha guardada antes de la Fase 5: solo se conocía la primera pista.
    return (d["canales_audio"],) if d["canales_audio"] else ()


def ficha_de_dict(d: dict) -> Ficha:
    return Ficha(ruta=Path(d["ruta"]), tipo=d["tipo"], fps=Fraction(d["fps"]) if d["fps"] else None,
                 fotogramas=d["fotogramas"], duracion=Fraction(d["duracion"]), ancho=d["ancho"],
                 alto=d["alto"], rotacion=d["rotacion"], tc_inicio=d["tc_inicio"],
                 canales_audio=d["canales_audio"], frecuencia_audio=d["frecuencia_audio"],
                 fecha=datetime.fromisoformat(d["fecha"]), camara=d["camara"], vfr=d["vfr"],
                 pistas_audio=_pistas_guardadas(d))


def ficha_desde_ffprobe(datos: dict, ruta: Path, mtime: float) -> Ficha:
    streams = datos.get("streams") or []
    formato = datos.get("format") or {}
    tags = formato.get("tags") or {}
    videos = [s for s in streams if s.get("codec_type") == "video"
              and not (s.get("disposition") or {}).get("attached_pic")]
    audios = [s for s in streams if s.get("codec_type") == "audio"]
    if not videos and not audios:
        raise FichaNoValida("El archivo no tiene imagen ni sonido que pueda usar.")

    duracion = (_fraccion((videos or audios)[0].get("duration"))
                or _fraccion(formato.get("duration")) or Fraction(0))
    visibles = [a for a in audios if not _es_apac(a)
                and _entero(a.get("channels")) > 0 and _entero(a.get("sample_rate")) > 0]
    pistas = tuple(_entero(a.get("channels")) for a in visibles)
    canales = pistas[0] if pistas else 0
    frecuencia = _entero(visibles[0].get("sample_rate")) if visibles else 0
    fecha = _fecha(tags, streams, mtime)
    camara = _camara(tags, ruta)

    if not videos:
        return Ficha(ruta, "audio", None, 0, duracion, 0, 0, 0, None,
                     canales, frecuencia, fecha, _camara_bwf(tags) or camara, False, pistas)

    v = videos[0]
    rotacion = _rotacion(v)
    ancho, alto = _entero(v.get("width")), _entero(v.get("height"))
    if rotacion in (90, 270):
        ancho, alto = alto, ancho
    nombre_formato = formato.get("format_name") or ""
    es_imagen = (v.get("codec_name") in CODECS_IMAGEN and not audios
                 and (nombre_formato.startswith("image2") or nombre_formato.endswith("_pipe")
                      or duracion <= Fraction(1, 10)))
    if es_imagen:
        return Ficha(ruta, "foto", None, 0, Fraction(0), ancho, alto, rotacion, None,
                     0, 0, fecha, camara, False)

    fps, vfr = _fps_y_vfr(v)
    if fps is None:
        raise FichaNoValida("No sé a cuántos fotogramas por segundo va este vídeo.")
    fotogramas = segundos_a_fotogramas(duracion, fps) if fps else 0
    if fps and not vfr and str(v.get("nb_frames") or "").isdigit() and int(v["nb_frames"]) > 0:
        fotogramas = int(v["nb_frames"])
    return Ficha(ruta, "video", fps, fotogramas, duracion, ancho, alto, rotacion,
                 _tc_valido(_timecode(v, streams, formato), fps), canales, frecuencia, fecha, camara, vfr,
                 pistas)
