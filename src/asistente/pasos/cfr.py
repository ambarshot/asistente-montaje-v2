"""Paso «Convertir a fps fijos»: los clips de móvil con fps variable pasan a fps fijos.

El convertido va a `Convertidos\\<carpeta del clip>\\<mismo nombre>` (para «Vincular material» en
Premiere) con las mismas pistas de audio copiadas tal cual, también la espacial del iPhone (`apac`),
que Premiere sigue ignorando. El original no se toca.
"""

import dataclasses
import os
from collections import Counter
from fractions import Fraction
from pathlib import Path

from asistente.idiomas import t
from asistente.proyecto import carpeta_del_proyecto
from asistente.codificadores import args_video, orden
from asistente.derivados import apuntar, fila_de, limpiar_partes, ya_hecho
from asistente.pasos.base import Paso, ResultadoPaso
from asistente.procesos import FfmpegFallido, ejecutar_ffmpeg
from asistente.salida import ruta_libre
from asistente.sonda import SondaFallida, sondear
from asistente.trabajos import Cancelado, ErrorParaUsuario

VERSION = 1   # sube si cambia la receta: lo convertido antes se rehace


def fps_destino(fichas_de_la_camara: list) -> Fraction:
    """El fps (ya estándar) más repetido entre los vídeos de esa cámara; en empate, el primero."""
    cuenta = Counter(f.fps for f in fichas_de_la_camara if f.fps)
    mas = max(cuenta.values())
    return next(f.fps for f in fichas_de_la_camara if f.fps and cuenta[f.fps] == mas)


def _texto_fps(fps: Fraction) -> str:
    return f"{fps.numerator}/{fps.denominator}"


def argumentos_cfr(ficha, salida: Path, codificador: str, fps: Fraction, diez_bits: bool = False) -> list[str]:
    formato = "mp4" if ficha.ruta.suffix.lower() == ".mp4" else "mov"
    return ["-i", str(ficha.ruta), "-map", "0:v:0", "-map", "0:a?", "-map_metadata", "0",
            "-fps_mode", "cfr", "-r", _texto_fps(fps), *args_video(codificador, "cfr", diez_bits),
            "-c:a", "copy", *(["-timecode", ficha.tc_inicio] if ficha.tc_inicio else []),
            "-movflags", "+write_colr+use_metadata_tags", "-f", formato, str(salida)]


def _video(datos: dict) -> dict:
    return next((s for s in datos.get("streams", []) if s.get("codec_type") == "video"), {})


def _audio(datos: dict) -> list:
    return [(s.get("codec_name"), s.get("channels")) for s in datos.get("streams", []) if s.get("codec_type") == "audio"]


def _diez_bits(datos: dict) -> bool:
    return "10" in (_video(datos).get("pix_fmt") or "")


def _duracion(datos: dict) -> float:
    try:
        return float(datos["format"]["duration"])
    except (KeyError, TypeError, ValueError):
        return 0.0


def _fraccion(texto) -> Fraction | None:
    try:
        return Fraction(str(texto))
    except (ValueError, ZeroDivisionError):
        return None


def _verificar(original: dict, convertido: dict, fps: Fraction, diez_bits: bool) -> str | None:
    """None si está bien; si no, qué ha fallado."""
    v = _video(convertido)
    for clave in ("r_frame_rate", "avg_frame_rate"):
        valor = _fraccion(v.get(clave))
        if valor is None or abs(valor - fps) / fps > Fraction(1, 1000):
            return f"{clave} = {v.get(clave)}, esperado {_texto_fps(fps)}"
    if abs(_duracion(convertido) - _duracion(original)) > 1.5 / float(fps):
        return t("pasos.cfr.duracion-distinta", valor=_duracion(convertido), valor2=_duracion(original))
    if _audio(convertido) != _audio(original):
        return t("pasos.cfr.pistas-distintas", valor=_audio(convertido), valor2=_audio(original))
    if diez_bits and not _diez_bits(convertido):
        return t("pasos.cfr.diez-bits", valor=v.get('pix_fmt'))
    return None


def _ficha_convertida(ficha, ruta: Path, fps: Fraction, datos: dict):
    duracion = Fraction(_duracion(datos)).limit_denominator(1_000_000) if _duracion(datos) else ficha.duracion
    try:
        fotogramas = int(_video(datos).get("nb_frames"))
    except (TypeError, ValueError):
        fotogramas = round(duracion * fps)
    # ffmpeg gira la imagen al recodificar: el convertido ya está derecho.
    return dataclasses.replace(ficha, ruta=ruta, fps=fps, fotogramas=fotogramas, duracion=duracion, vfr=False,
                               rotacion=0)


def borrar(ruta: Path) -> None:
    try:
        ruta.unlink(missing_ok=True)
    except OSError:
        pass


def _destino(entorno, ficha) -> Path:
    """Misma carpeta y nombre que en el proyecto. Si ya hay un archivo que no es nuestro, no se pisa."""
    carpeta = carpeta_del_proyecto(entorno.proyecto, "convertidos", entorno.con)
    destino = carpeta.joinpath(*entorno.carpetas.get(ficha.ruta, ()), ficha.ruta.name)
    if destino.exists():
        fila = fila_de(entorno.con, entorno.proyecto, ficha.ruta, "cfr")
        if fila is None or entorno.proyecto / fila["salida"] != destino:
            return ruta_libre(destino.parent, destino.name)
    return destino


def motivo_sistema(error: Exception) -> str:
    if isinstance(error, PermissionError):
        return t("pasos.cfr.sin-permiso")
    if isinstance(error, OSError):
        return t("pasos.cfr.error-windows", valor=error.strerror or error)
    return t("pasos.cfr.datos-inesperados", error=error)


def sin_espacio(detalle: str) -> bool:
    texto = (detalle or "").lower()
    return "no space left" in texto or "disk full" in texto or "errno 28" in texto


def ejecutar(ctx, entorno, ajustes: dict) -> ResultadoPaso:
    resultado = ResultadoPaso()
    limpiar_partes(carpeta_del_proyecto(entorno.proyecto, "convertidos", entorno.con))
    videos = [f for f in entorno.fichas if f.tipo == "video" and f.fps]
    por_camara: dict[str, list] = {}
    for f in videos:
        por_camara.setdefault(f.camara, []).append(f)
    pendientes = [f for f in videos if f.vfr]
    total = len(pendientes)
    for numero, ficha in enumerate(pendientes, start=1):
        parte = receta = destino = None
        try:
            ctx.comprobar_cancelado()
            entorno.avance(numero - 1, total)
            nombre = ficha.ruta.name
            ctx.progreso(numero - 1, total, t("pasos.cfr.progreso", numero=numero, total=total, nombre=nombre))
            fps = fps_destino(por_camara[ficha.camara])
            receta = {"fps": _texto_fps(fps), "version": VERSION}
            hecho = ya_hecho(entorno.con, entorno.proyecto, ficha.ruta, "cfr", receta)
            if hecho:
                try:
                    resultado.sustituciones[ficha.ruta] = _ficha_convertida(ficha, hecho, fps,
                                                                            sondear(hecho, entorno.ffprobe))
                    resultado.saltados += 1
                    if ficha.rotacion:
                        resultado.datos.setdefault("girados", []).append(nombre)
                    continue
                except SondaFallida:
                    pass   # el convertido no se puede leer: se rehace
            try:
                original = sondear(ficha.ruta, entorno.ffprobe)
            except SondaFallida as error:
                _fallo(ctx, entorno, resultado, ficha, receta, None, error.mensaje, error.detalle)
                continue
            diez = _diez_bits(original)
            destino = _destino(entorno, ficha)
            destino.parent.mkdir(parents=True, exist_ok=True)
            parte = destino.with_name(destino.name + ".parte")
            fallos = []
            for codificador in orden(entorno.disponibles, "hevc", diez):
                try:
                    ejecutar_ffmpeg(ctx, [str(entorno.ffmpeg), *argumentos_cfr(ficha, parte, codificador, fps, diez)],
                                    float(ficha.duracion))
                    convertido = sondear(parte, entorno.ffprobe)
                    problema = _verificar(original, convertido, fps, diez)
                    if problema:
                        raise FfmpegFallido(t("pasos.cfr.conversion-no-coincide"), problema)
                except Cancelado:
                    borrar(parte)
                    raise
                except (FfmpegFallido, SondaFallida) as error:
                    borrar(parte)
                    if sin_espacio(error.detalle):
                        raise ErrorParaUsuario(t("pasos.cfr.sin-espacio", valor=destino.anchor or destino.parent), error.detalle)
                    fallos.append((codificador, error))
                    continue
                os.replace(parte, destino)
                apuntar(entorno.con, entorno.proyecto, ficha.ruta, "cfr", receta, destino, codificador, "hecho")
                if fallos:
                    con_que = t("pasos.cfr.procesador") if codificador.startswith("lib") else codificador
                    ctx.incidencia(t("pasos.cfr.gpu-fallo", nombre=nombre, valor=fallos[0][0], con_que=con_que))
                resultado.sustituciones[ficha.ruta] = _ficha_convertida(ficha, destino, fps, convertido)
                resultado.hechos += 1
                break
            else:
                ultimo = fallos[-1][1]
                _fallo(ctx, entorno, resultado, ficha, receta, destino, ultimo.mensaje, ultimo.detalle)
                continue
            if ficha.rotacion:
                resultado.datos.setdefault("girados", []).append(nombre)
        except (Cancelado, ErrorParaUsuario):
            raise
        except Exception as error:   # un clip raro (permisos, ruta larga, datos raros) nunca para el paso
            if parte is not None:
                borrar(parte)
            _fallo(ctx, entorno, resultado, ficha, receta, destino, motivo_sistema(error), repr(error))
    entorno.avance(total, total)
    return resultado


def _fallo(ctx, entorno, resultado, ficha, receta, destino, mensaje, detalle) -> None:
    texto = t("pasos.cfr.fallo-clip", name=ficha.ruta.name, mensaje=mensaje)
    ctx.incidencia(texto)
    resultado.errores.append(texto)
    resultado.datos.setdefault("fallidos", []).append({
        "archivo": ficha.ruta.name, "paso": t("pasos.cfr.etiqueta"), "motivo": mensaje,
        "consejo": t("pasos.cfr.consejo")})
    apuntar(entorno.con, entorno.proyecto, ficha.ruta, "cfr", receta, destino or ficha.ruta, None, "error",
            detalle or mensaje)


PASO_CFR = Paso("cfr", "pasos.cfr.nombre",
                "pasos.cfr.descripcion",
                (), ejecutar)
