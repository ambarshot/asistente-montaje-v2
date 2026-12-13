"""Paso «Transcribir»: la voz de cada clip a texto, en local, con el glosario del proyecto aplicado.

Lo transcrito se guarda en el proyecto (tabla `transcripciones`) y no se repite mientras el archivo no
cambie: Whisper no da siempre lo mismo y se perderían las correcciones. El glosario se aplica encima (sin
Whisper); las frases donde un término parece mal escrito se repasan con Whisper una sola vez por término.
El original solo se lee; el temporal de ffmpeg se borra siempre.
"""

import dataclasses
import json
import logging
from collections import Counter
from fractions import Fraction
from pathlib import Path

from asistente.perfiles import idioma_de_voz
from asistente.idiomas import t as traducir
from asistente import bd, voz
from asistente.derivados import clave, limpiar_partes
from asistente.descargas import ErrorDescarga
from asistente.documentos import DocumentoAbierto, FilaClip, escribir_transcripcion
from asistente.pasos.base import Paso, ResultadoPaso
from asistente.trabajos import Cancelado, ErrorParaUsuario
from asistente.transcripcion import Correccion, Transcripcion, aplicar_glosario, tc_de
from asistente.voz import Resultado, SinVoz, normalizar

registro = logging.getLogger(__name__)

VERSION = 1
IDIOMAS = tuple(voz.IDIOMAS)
MODELOS = ("auto", *voz.MODELOS)


def crear_motor(nombre: str, gpu: bool):
    """Se sustituye en las pruebas (sin modelo real)."""
    return voz.Motor(nombre, gpu)


def _firma_archivo(ruta: Path) -> str:
    try:
        datos = ruta.stat()
        return f"{datos.st_size}:{datos.st_mtime_ns}"
    except OSError:
        return "?"


def ajustes_limpios(ajustes: dict, defecto: str = "es") -> dict:
    idioma = ajustes.get("idioma") if ajustes.get("idioma") in IDIOMAS else defecto
    modelo = ajustes.get("modelo") if ajustes.get("modelo") in MODELOS else "auto"
    return {"idioma": idioma, "modelo": modelo}


def glosario_del_proyecto(con) -> list[str]:
    try:
        lista = json.loads(bd.leer_dato(con, "glosario") or "[]")
    except ValueError:
        return []
    return [t for t in lista if isinstance(t, str) and t.strip()]


def leer(con, proyecto: Path, ruta: Path) -> tuple[Transcripcion, str, dict] | None:
    """(transcripción, huella del archivo, firma) guardadas de ese clip, o None."""
    fila = con.execute("SELECT huella, firma, datos FROM transcripciones WHERE clip = ?",
                       (clave(ruta, proyecto),)).fetchone()
    if fila is None:
        return None
    try:
        return Transcripcion.desde_dict(json.loads(fila["datos"])), fila["huella"], json.loads(fila["firma"])
    except (ValueError, KeyError, TypeError):
        return None


def guardar(con, proyecto: Path, ruta: Path, t: Transcripcion, huella: str, firma: dict) -> None:
    with con:
        con.execute("INSERT OR REPLACE INTO transcripciones(clip, huella, firma, datos) VALUES (?, ?, ?, ?)",
                    (clave(ruta, proyecto), huella, json.dumps(firma),
                     json.dumps(t.a_dict(), ensure_ascii=False)))


def _que_se_transcribe(entorno) -> list:
    """Vídeos y audios sueltos con sonido; un clip sustituido (convertido) se lee y se apunta por su original."""
    original_de = {n.ruta: o for o, n in entorno.sustituciones.items()}
    salida = []
    for f in entorno.fichas:
        if f.tipo not in ("video", "audio"):
            continue
        ruta = original_de.get(f.ruta, f.ruta)
        salida.append((ruta, f))
    return salida


def _fps_del_proyecto(fichas) -> Fraction:
    cuenta = Counter(f.fps for f in fichas if f.tipo == "video" and f.fps)
    return cuenta.most_common(1)[0][0] if cuenta else Fraction(25)


def _duracion(segundos: float) -> str:
    segundos = int(round(segundos))
    if segundos < 60:
        return f"{segundos} s"
    return f"{segundos // 60} min {segundos % 60} s" if segundos % 60 else f"{segundos // 60} min"


def filas_para_documentos(con, proyecto: Path, fichas: list) -> list[FilaClip]:
    """Los clips transcritos en orden de rodaje, con cada frase y su timecode."""
    fps = _fps_del_proyecto(fichas)
    filas = []
    for f in sorted(fichas, key=lambda f: (f.fecha, f.ruta.name)):
        guardada = leer(con, proyecto, f.ruta)
        if guardada is None:
            continue
        t = guardada[0]
        frases = [(tc_de(x.inicio, f.tc_inicio, f.fps or fps), x.texto) for x in t.resultado.frases]
        filas.append(FilaClip(f.ruta.name, f.camara or "", f"{f.fecha:%d/%m/%Y %H:%M}",
                              _duracion(float(f.duracion)), frases))
    return filas


def _elegir_modelo(ajustes: dict) -> tuple[str, bool]:
    gpu = voz.hay_nvidia()
    nombre = ajustes["modelo"] if ajustes["modelo"] != "auto" else voz.modelo_recomendado(gpu)
    return nombre, gpu and nombre in ("large-v3", "medium", "small", "tiny")


def _preparar_motor(ctx, entorno, ajustes: dict):
    """Descarga lo que falte (la primera vez) y carga el modelo; si la gráfica falla, el procesador."""
    nombre, gpu = _elegir_modelo(ajustes)

    def avance_descarga(texto):
        def avance(hecho, total):
            ctx.progreso(hecho, total, f"{texto}: {hecho / 1e9:.1f} de {total / 1e9:.1f} GB".replace(".", ","))
        return avance

    if gpu and not voz.cuda_lista():
        try:
            voz.descargar_cuda(ctx, avance_descarga(traducir("pasos.transcribir.descarga-nvidia")))
        except (ErrorDescarga, voz.ErrorVoz, OSError) as error:
            ctx.incidencia(traducir("pasos.transcribir.gpu-no-preparada", error=error))
            gpu = False
            nombre = ajustes["modelo"] if ajustes["modelo"] != "auto" else voz.modelo_recomendado(False)
    if not voz.modelo_listo(nombre):
        try:
            voz.descargar_modelo(ctx, nombre, avance_descarga(traducir("pasos.transcribir.descarga-modelo", nombre=nombre)))
        except ErrorDescarga as error:
            raise voz.ErrorVoz(str(error)) from error
    ctx.progreso(0, None, traducir("pasos.transcribir.cargando-modelo"))
    try:
        return crear_motor(nombre, gpu), nombre, gpu
    except Exception as error:
        if not gpu:
            raise voz.ErrorVoz(traducir("pasos.transcribir.modelo-no-cargado", error=error)) from error
        registro.warning("La gráfica no ha podido cargar el modelo: %s", error)
        return _motor_procesador(ctx, ajustes, avance_descarga)


def _motor_procesador(ctx, ajustes: dict, avance_descarga=None):
    """Cuando la gráfica falla (al cargar o al transcribir: p. ej. sin memoria con DaVinci abierto)."""
    ctx.incidencia(traducir("pasos.transcribir.transcribe-cpu"))
    nombre = ajustes["modelo"] if ajustes["modelo"] != "auto" else voz.modelo_recomendado(False)
    if not voz.modelo_listo(nombre):
        try:
            voz.descargar_modelo(ctx, nombre, avance_descarga(traducir("pasos.transcribir.descarga-modelo-cpu"))
                                 if avance_descarga else None)
        except ErrorDescarga as error:
            raise voz.ErrorVoz(str(error)) from error
    return crear_motor(nombre, False), nombre, False


def ejecutar(ctx, entorno, ajustes: dict) -> ResultadoPaso:
    con, proyecto = entorno.con, entorno.proyecto
    defecto = idioma_de_voz(con)
    ajustes = ajustes_limpios(ajustes, defecto)
    glosario = glosario_del_proyecto(con)
    clips = _que_se_transcribe(entorno)
    pendientes, repasar, ya, corregidas = [], [], 0, 0
    for ruta, f in clips:
        guardada = leer(con, proyecto, ruta)
        huella = _firma_archivo(ruta)
        firma_vieja = guardada[2] if guardada else {}
        otro_idioma = firma_vieja.get("idioma") != ajustes["idioma"] and "sin_voz" not in firma_vieja
        if guardada is None or guardada[1] != huella or firma_vieja.get("version") != VERSION or otro_idioma:
            pendientes.append((ruta, f))
            continue
        t, _h, firma = guardada
        hechas, deshechas = aplicar_glosario(t, glosario)
        corregidas += hechas
        if hechas or deshechas:
            guardar(con, proyecto, ruta, t, huella, firma)
        if voz.necesita_repaso(t.resultado.frases, _sin_repasar(t, glosario)):
            repasar.append((ruta, f))
        ya += 1

    motor = nombre = None
    gpu = False
    sin_voz, nuevas = [], 0
    tmp = proyecto / "_asistente" / "tmp"
    limpiar_partes(tmp)
    try:
        trabajo = pendientes + repasar
        if trabajo:
            motor, nombre, gpu = _preparar_motor(ctx, entorno, ajustes)
            motor.idioma_por_defecto = defecto
        for numero, (ruta, f) in enumerate(trabajo, start=1):
            ctx.comprobar_cancelado()
            entorno.avance(numero - 1, len(trabajo))
            nueva = numero <= len(pendientes)
            texto = traducir("pasos.transcribir.transcribiendo") if nueva else traducir("pasos.transcribir.repasando")
            ctx.progreso(numero - 1, len(trabajo), traducir("pasos.transcribir.progreso", texto=texto, numero=numero, valor=len(trabajo), name=ruta.name))
            firma = {"modelo": nombre, "idioma": ajustes["idioma"], "version": VERSION}
            try:
                audio = voz.leer_audio(ctx, entorno.ffmpeg, f, tmp)
            except voz.LecturaFallida as error:
                ctx.incidencia(traducir("pasos.transcribir.audio-no-extraido", name=ruta.name, error=error))
                continue
            except SinVoz as error:
                if nueva:
                    guardar(con, proyecto, ruta, Transcripcion(Resultado(ajustes["idioma"], 0, float(f.duracion), 0)),
                            _firma_archivo(ruta), {**firma, "sin_voz": str(error)})
                    sin_voz.append(ruta.name)
                    nuevas += 1
                continue
            def avance(fraccion, numero=numero, texto=texto, nombre_clip=ruta.name):
                ctx.progreso(numero - 1 + fraccion, len(trabajo), traducir("pasos.transcribir.progreso-clip", texto=texto, numero=numero, valor=len(trabajo), nombre_clip=nombre_clip, valor2=int(fraccion * 100)))

            def con_whisper(t_previa):
                t = t_previa
                hechas = 0
                if t is None:
                    t = Transcripcion(motor.transcribir(ctx, audio, ajustes["idioma"], avance))
                    hechas += aplicar_glosario(t, glosario)[0]
                terminos = _sin_repasar(t, glosario)
                if terminos and voz.necesita_repaso(t.resultado.frases, terminos):
                    for injerto in motor.repasar(ctx, audio, t.resultado.frases, t.resultado.idioma or defecto,
                                                 glosario, terminos):
                        t.correcciones.append(Correccion(injerto.original, injerto.nuevo, injerto.inicio, "glosario"))
                        hechas += 1
                return t, terminos, hechas

            previa = None
            if not nueva:
                previa, _h, firma = leer(con, proyecto, ruta)
            try:
                try:
                    t, terminos, hechas = con_whisper(previa)
                except (Cancelado, ErrorParaUsuario):
                    raise
                except Exception as error:
                    if not gpu:
                        raise
                    registro.warning("La gráfica ha fallado transcribiendo %s: %s", ruta.name, error)
                    motor.cerrar()
                    motor = None
                    motor, nombre, gpu = _motor_procesador(ctx, ajustes)
                    motor.idioma_por_defecto = defecto
                    firma = {**firma, "modelo": nombre}
                    if not nueva:
                        previa = leer(con, proyecto, ruta)[0]
                    t, terminos, hechas = con_whisper(previa)
            except (Cancelado, ErrorParaUsuario):
                raise
            except Exception as error:      # un clip raro no para a los demás
                registro.exception("Fallo transcribiendo %s", ruta.name)
                ctx.incidencia(traducir("pasos.transcribir.transcripcion-fallida", name=ruta.name, error=error))
                continue
            corregidas += hechas
            t.repasados = sorted({*t.repasados, *terminos}, key=str.lower)
            guardar(con, proyecto, ruta, t, _firma_archivo(ruta), firma)
            if nueva:
                nuevas += 1
                if t.resultado.sin_voz:
                    sin_voz.append(ruta.name)
        entorno.avance(len(trabajo), len(trabajo))
    finally:
        limpiar_partes(tmp)
        if motor is not None:
            motor.cerrar()

    originales = [o for o, _f in clips]
    fichas_doc = [_con_ruta(f, o) for o, f in clips]
    documentos = []
    if any(leer(con, proyecto, o) for o in originales):
        try:
            documentos = [str(p) for p in escribir_transcripcion(proyecto, entorno.nombre or proyecto.name,
                                                                 filas_para_documentos(con, proyecto, fichas_doc))]
        except DocumentoAbierto as aviso:
            ctx.incidencia(str(aviso))
    datos = {"transcritos": nuevas, "ya_estaban": ya, "sin_voz": sin_voz, "modelo": nombre,
             "dispositivo": (traducir("pasos.transcribir.nvidia") if gpu else traducir("pasos.cfr.procesador")) if nombre else None,
             "correcciones": corregidas, "documentos": documentos, "glosario": len(glosario)}
    return ResultadoPaso(hechos=nuevas, saltados=ya, datos=datos)


def _sin_repasar(t: Transcripcion, glosario: list[str]) -> list[str]:
    hechos = {normalizar(x) for x in t.repasados}
    return [x for x in glosario if normalizar(x) not in hechos]


def _con_ruta(ficha, ruta: Path):
    return dataclasses.replace(ficha, ruta=ruta)


PASO_TRANSCRIBIR = Paso("transcribir", "pasos.transcribir.nombre",
                        "pasos.transcribir.descripcion", (), ejecutar)


# ---------------------------------------------------------------- para la pantalla (sin Whisper)

def transcritos(con, proyecto: Path, fichas: list) -> dict:
    """clave → (nombre, Transcripcion, tc_inicio, fps) de los clips del proyecto ya transcritos."""
    fps = _fps_del_proyecto(fichas)
    salida = {}
    for f in sorted(fichas, key=lambda f: (f.fecha, f.ruta.name)):
        guardada = leer(con, proyecto, f.ruta)
        if guardada is not None:
            salida[clave(f.ruta, proyecto)] = (f.ruta.name, guardada[0], f.tc_inicio, f.fps or fps)
    return salida


def guardar_glosario(con, proyecto: Path, fichas: list, nombre: str, lista: list[str]) -> dict:
    """Guarda el glosario y lo aplica al momento a todo lo transcrito (deshace lo de los términos quitados).
    El repaso con Whisper de las frases dudosas se hace en la próxima preparación."""
    bd.poner_dato(con, "glosario", json.dumps(lista, ensure_ascii=False))
    corregidas = deshechas = 0
    for f in fichas:
        guardada = leer(con, proyecto, f.ruta)
        if guardada is None:
            continue
        t, huella, firma = guardada
        hechas, quitadas = aplicar_glosario(t, lista)
        corregidas, deshechas = corregidas + hechas, deshechas + quitadas
        if hechas or quitadas:
            guardar(con, proyecto, f.ruta, t, huella, firma)
    pendientes = sum(1 for _n, t, _tc, _fps in transcritos(con, proyecto, fichas).values()
                     if voz.necesita_repaso(t.resultado.frases, _sin_repasar(t, lista)))
    aviso = None
    if corregidas or deshechas:
        try:
            escribir_transcripcion(proyecto, nombre, filas_para_documentos(con, proyecto, fichas))
        except DocumentoAbierto as error:
            aviso = str(error)
    return {"glosario": lista, "corregidas": corregidas, "deshechas": deshechas, "por_repasar": pendientes,
            "aviso": aviso}
