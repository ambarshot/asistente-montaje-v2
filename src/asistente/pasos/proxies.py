"""Paso «Proxies»: copias ligeras para «Adjuntar proxies» de Premiere.

Premiere solo las acepta si tienen la misma relación de aspecto, los mismos fps y fotogramas,
el mismo timecode y las mismas pistas y canales de audio que él ve en el original (sin la pista
espacial `apac` del iPhone). H.264 8 bits, lado largo 1280 como mucho, sonido PCM.
"""

import os
from fractions import Fraction
from pathlib import Path

from asistente.codificadores import args_video, orden
from asistente.derivados import apuntar, fila_de, limpiar_partes, ya_hecho
from asistente.salida import ruta_libre
from asistente.pasos.base import Paso, ResultadoPaso
from asistente.pasos.cfr import borrar, motivo_sistema, sin_espacio
from asistente.procesos import FfmpegFallido, ejecutar_ffmpeg
from asistente.sonda import SondaFallida, sondear
from asistente.trabajos import Cancelado, ErrorParaUsuario

VERSION = 1
CARPETA = "Proxies"
SUFIJO = "_Proxy"
LADO = 1280


def tamano_proxy(ancho: int, alto: int, lado: int = LADO) -> tuple[int, int]:
    """El mayor tamaño con lado largo ≤ `lado`, misma relación de aspecto exacta y medidas pares."""
    largo, corto = max(ancho, alto), min(ancho, alto)
    for l in range(min(lado, largo), 1, -1):
        if (corto * l) % largo == 0:
            c = corto * l // largo
            if l % 2 == 0 and c % 2 == 0:
                return (l, c) if ancho >= alto else (c, l)
    return ancho, alto


def _video(datos: dict) -> dict:
    return next((s for s in datos.get("streams", []) if s.get("codec_type") == "video"), {})


def _audios_visibles(datos: dict) -> list[dict]:
    return [s for s in datos.get("streams", []) if s.get("codec_type") == "audio"
            and "apac" not in (s.get("codec_name"), s.get("codec_tag_string"))]


def _timecode(datos: dict) -> str | None:
    for bloque in (datos.get("format", {}), *datos.get("streams", [])):
        tc = (bloque.get("tags") or {}).get("timecode")
        if tc:
            return tc
    return None


def _rotacion(datos: dict) -> int:
    v = _video(datos)
    for d in v.get("side_data_list", []):
        if "rotation" in d:
            return int(float(d["rotation"])) % 360
    try:
        return -int((v.get("tags") or {}).get("rotate", 0)) % 360
    except ValueError:
        return 0


def es_pesado(datos: dict) -> bool:
    """Más de 1920×1080, HEVC o 10 bits: lo que hace ir lento al ordenador al montar."""
    v = _video(datos)
    return ((v.get("width") or 0) * (v.get("height") or 0) > 1920 * 1080 or v.get("codec_name") == "hevc"
            or "10" in (v.get("pix_fmt") or ""))


def argumentos_proxy(ficha, datos: dict, salida: Path, codificador: str) -> list[str]:
    v = _video(datos)
    ancho, alto = tamano_proxy(v.get("width") or ficha.ancho, v.get("height") or ficha.alto)
    tc = _timecode(datos)
    mapas = [a for s in _audios_visibles(datos) for a in ("-map", f"0:{s['index']}")]
    return ["-noautorotate", "-i", str(ficha.ruta), "-map", "0:v:0", *mapas, "-map_metadata", "-1",
            "-fps_mode", "passthrough", "-vf", f"scale={ancho}:{alto},setsar=1",
            *args_video(codificador, "proxy", False), "-c:a", "pcm_s16le",
            *(["-timecode", tc] if tc else []), "-f", "mov", str(salida)]


def _verificar(original: dict, proxy: dict) -> str | None:
    vo, vp = _video(original), _video(proxy)
    esperado = tamano_proxy(vo.get("width") or 0, vo.get("height") or 0)
    if (vp.get("width"), vp.get("height")) != esperado:
        return f"tamaño {vp.get('width')}×{vp.get('height')}, esperado {esperado[0]}×{esperado[1]}"
    if vp.get("r_frame_rate") != vo.get("r_frame_rate"):
        return f"fps {vp.get('r_frame_rate')}, el original {vo.get('r_frame_rate')}"
    if vo.get("nb_frames") and vp.get("nb_frames") != vo.get("nb_frames"):
        return f"{vp.get('nb_frames')} fotogramas, el original {vo.get('nb_frames')}"
    if _timecode(proxy) != _timecode(original):
        return f"timecode {_timecode(proxy)}, el original {_timecode(original)}"
    canales = [s.get("channels") for s in _audios_visibles(original)]
    if [s.get("channels") for s in _audios_visibles(proxy)] != canales:
        return f"pistas de audio distintas (el original: {canales})"
    if _rotacion(proxy) != _rotacion(original):
        return "ha perdido el giro del vídeo vertical"
    return None


def _destino(entorno, ficha) -> Path:
    r"""`Proxies\<bin>\<nombre>_Proxy.mov` (el sufijo que pone el propio Premiere a sus proxies: se ve qué es y
    «Adjuntar proxies» los reconoce). Si ya hay un archivo de otro clip (mismo nombre en el bin), no se pisa."""
    destino = entorno.proyecto.joinpath(CARPETA, *entorno.carpetas.get(ficha.ruta, ()),
                                        ficha.ruta.stem + SUFIJO + ".mov")
    fila = fila_de(entorno.con, entorno.proyecto, ficha.ruta, "proxy")
    if fila is not None and fila["estado"] == "hecho" and entorno.proyecto / fila["salida"] != destino:
        return entorno.proyecto / fila["salida"]       # el suyo, de la vez anterior (p. ej. «X (2).mov»)
    if destino.exists() and (fila is None or entorno.proyecto / fila["salida"] != destino):
        return ruta_libre(destino.parent, destino.name)
    return destino


def ejecutar(ctx, entorno, ajustes: dict) -> ResultadoPaso:
    resultado = ResultadoPaso()
    limpiar_partes(entorno.proyecto / CARPETA)
    receta = {"lado": LADO, "version": VERSION}
    videos = [f for f in entorno.fichas if f.tipo == "video" and f.fps]
    total = len(videos)
    for numero, ficha in enumerate(videos, start=1):
        parte = destino = None
        try:
            ctx.comprobar_cancelado()
            entorno.avance(numero - 1, total)
            nombre = ficha.ruta.name
            ctx.progreso(numero - 1, total, f"Clip {numero} de {total}: {nombre}")
            if ya_hecho(entorno.con, entorno.proyecto, ficha.ruta, "proxy", receta):
                resultado.saltados += 1
                continue
            try:
                original = sondear(ficha.ruta, entorno.ffprobe)
            except SondaFallida as error:
                _fallo(ctx, entorno, resultado, ficha, receta, error.mensaje, error.detalle)
                continue
            if ajustes.get("solo_pesados", True) and not es_pesado(original):
                continue
            destino = _destino(entorno, ficha)
            destino.parent.mkdir(parents=True, exist_ok=True)
            parte = destino.with_name(destino.name + ".parte")
            fallos = []
            for codificador in orden(entorno.disponibles, "h264", False):
                try:
                    ejecutar_ffmpeg(ctx, [str(entorno.ffmpeg), *argumentos_proxy(ficha, original, parte, codificador)],
                                    float(ficha.duracion))
                    problema = _verificar(original, sondear(parte, entorno.ffprobe))
                    if problema:
                        raise FfmpegFallido("El proxy no coincide con el original.", problema)
                except Cancelado:
                    borrar(parte)
                    raise
                except (FfmpegFallido, SondaFallida) as error:
                    borrar(parte)
                    if sin_espacio(error.detalle):
                        raise ErrorParaUsuario(f"No queda espacio en {destino.anchor or destino.parent}. Libera espacio "
                                               "y pulsa Empezar otra vez: lo ya hecho no se repite.", error.detalle)
                    fallos.append((codificador, error))
                    continue
                os.replace(parte, destino)
                apuntar(entorno.con, entorno.proyecto, ficha.ruta, "proxy", receta, destino, codificador, "hecho")
                if destino.stem not in (Path(nombre).stem + SUFIJO, Path(nombre).stem):   # «Path.stem» = proxy de la 1.0.0
                    ctx.incidencia(f"«{nombre}»: su proxy se llama «{destino.name}» porque otro clip del mismo bin se "
                                   "llama igual; en Premiere adjúntalo a mano.")
                if fallos:
                    con_que = "el procesador" if codificador.startswith("lib") else codificador
                    ctx.incidencia(f"«{nombre}»: la gráfica ({fallos[0][0]}) falló con este clip; "
                                   f"he hecho el proxy con {con_que}.")
                resultado.hechos += 1
                break
            else:
                _fallo(ctx, entorno, resultado, ficha, receta, fallos[-1][1].mensaje, fallos[-1][1].detalle)
        except (Cancelado, ErrorParaUsuario):
            raise
        except Exception as error:   # un clip raro (permisos, ruta larga, datos raros) nunca para el paso
            if parte is not None:
                borrar(parte)
            _fallo(ctx, entorno, resultado, ficha, receta, motivo_sistema(error), repr(error))
    entorno.avance(total, total)
    resultado.datos["carpeta"] = str(entorno.proyecto / CARPETA)
    return resultado


def _fallo(ctx, entorno, resultado, ficha, receta, mensaje, detalle) -> None:
    texto = f"«{ficha.ruta.name}»: no he podido hacer su proxy ({mensaje})."
    ctx.incidencia(texto)
    resultado.errores.append(texto)
    resultado.datos.setdefault("fallidos", []).append({
        "archivo": ficha.ruta.name, "paso": "Proxies", "motivo": mensaje,
        "consejo": "Ese clip se monta sin proxy: funciona igual, solo va más lento. Si no se reproduce bien, "
                   "cópialo otra vez de la tarjeta y pulsa Empezar."})
    apuntar(entorno.con, entorno.proyecto, ficha.ruta, "proxy", receta, ficha.ruta, None, "error", detalle or mensaje)


PASO_PROXIES = Paso("proxies", "Proxies",
                    "Copias ligeras para montar con fluidez; en Premiere se usan con «Adjuntar proxies».",
                    (), ejecutar)
