"""Paso «Analizar»: mide cada clip (imagen y sonido), deja avisos y una nota por tramo, y prepara «Selects».

Las medidas se guardan en `_asistente\\analisis\\` (npz, una por clip y versión del archivo): cambiar la nota
mínima o los pesos recalcula sin volver a leer el vídeo. Un clip que no se puede medir se anota y se sigue.
"""

import hashlib
from fractions import Fraction
from pathlib import Path

import numpy as np

from asistente import medir as medidor
from asistente.analisis import PESOS, VERSION, Medidas, eventos, referencia_nitidez, texto_evento, tramos
from asistente.derivados import clave, limpiar_partes
from asistente.pasos.base import Paso, ResultadoPaso
from asistente.procesos import FfmpegFallido
from asistente.selects import MAX_POR_CLIP, NOTA_MINIMA, elegidos

PESOS_POR_TIPO = {"videoclip": {"saturado": 10}}    # en el videoclip manda la canción, no el sonido de cámara


def _firma(ruta: Path) -> str:
    try:
        datos = ruta.stat()
        return f"{datos.st_size}:{datos.st_mtime_ns}"
    except OSError:
        return "?"


def ruta_medidas(proyecto: Path, origen: Path) -> Path:
    """Una por clip y versión del archivo: si el archivo cambia, el nombre cambia y se vuelve a medir."""
    nombre = hashlib.sha1(f"{clave(origen, proyecto)}|{_firma(origen)}|{VERSION}".encode()).hexdigest()[:20]
    return Path(proyecto) / "_asistente" / "analisis" / f"{nombre}.npz"


def nota_minima(ajustes: dict) -> int:
    try:
        return max(0, min(101, int(ajustes.get("nota_minima", NOTA_MINIMA))))
    except (TypeError, ValueError):
        return NOTA_MINIMA


def _que_se_analiza(entorno):
    """Vídeos y sonidos; un sustituido (convertido) se mide a él, pero se apunta por su original."""
    originales = {nueva.ruta: original for original, nueva in entorno.sustituciones.items()}
    return [(f, originales.get(f.ruta, f.ruta)) for f in entorno.fichas if f.tipo in ("video", "audio")]


def _limpiar_viejas(carpeta: Path, vigentes: set[Path]) -> None:
    if carpeta.is_dir():
        for resto in carpeta.glob("*.npz"):
            if resto not in vigentes:
                resto.unlink(missing_ok=True)


def avisos_utiles(evs: list, es_cancion: bool) -> list:
    """La canción del proyecto viene masterizada: llega al tope a propósito y no se avisa como saturada."""
    return [e for e in evs if not (es_cancion and e.tipo == "saturado")]


def ejecutar(ctx, entorno, ajustes: dict) -> ResultadoPaso:
    proyecto = Path(entorno.proyecto)
    tmp = proyecto / "_asistente" / "tmp"
    lista = _que_se_analiza(entorno)
    medidas: dict[Path, tuple] = {}
    hechos = saltados = 0
    no_medibles: list[str] = []
    errores: list[str] = []
    try:
        for n, (ficha, origen) in enumerate(lista):
            ctx.comprobar_cancelado()
            entorno.avance(n, len(lista))
            ruta = ruta_medidas(proyecto, ficha.ruta)
            m = Medidas.cargar(ruta) if ruta.exists() else None
            if m is not None:
                saltados += 1
            else:
                ctx.progreso(n, len(lista), f"Analizando {ficha.ruta.name}…")
                try:
                    m = medidor.medir(ctx, entorno.ffmpeg, ficha, tmp)
                except (medidor.NoMedible, FfmpegFallido, OSError) as error:
                    motivo = str(error) or "no se ha podido leer"
                    texto = f"«{ficha.ruta.name}»: no lo he podido analizar ({motivo}). Los demás siguen."
                    ctx.incidencia(texto)
                    no_medibles.append(ficha.ruta.name)
                    errores.append(texto)
                    continue
                m.guardar(ruta)
                hechos += 1
            medidas[origen] = (ficha, m, ruta)
    finally:
        limpiar_partes(tmp)
    entorno.avance(len(lista), len(lista))
    _limpiar_viejas(proyecto / "_asistente" / "analisis", {r for _f, _m, r in medidas.values()})

    pesos = {**PESOS, **PESOS_POR_TIPO.get(entorno.tipo or "", {})}
    nitideces = [referencia_nitidez(m) for f, m, _r in medidas.values() if f.tipo == "video" and len(m.nitidez)]
    nitidez_proyecto = float(np.median(nitideces)) if nitideces else None
    minima = nota_minima(ajustes)
    analisis, avisos, selects = {}, [], 0
    for origen, (ficha, m, _r) in medidas.items():
        evs = avisos_utiles(eventos(m), es_cancion=origen == entorno.cancion or ficha.ruta == entorno.cancion)
        t = tramos(m, evs, float(ficha.duracion or Fraction(0)), pesos, nitidez_proyecto)
        analisis[origen] = (t, evs)
        if ficha.ruta != origen:
            analisis[ficha.ruta] = (t, evs)
        textos = [texto_evento(e) for e in evs if e.tipo != "corte"]
        if textos:
            avisos.append({"archivo": origen.name, "avisos": textos})
        if ficha.tipo == "video":
            selects += len(elegidos(t, minima, MAX_POR_CLIP))
    entorno.analisis, entorno.nota_minima = analisis, minima
    datos = {"medidos": hechos, "ya_estaban": saltados, "no_medibles": no_medibles, "avisos": avisos,
             "selects": selects, "nota_minima": minima,
             "videos": sum(1 for f, _m, _r in medidas.values() if f.tipo == "video")}
    return ResultadoPaso(hechos=hechos, saltados=saltados, errores=errores, datos=datos)


PASO_ANALIZAR = Paso("analizar", "Analizar y Selects",
                     "Avisos de desenfoque, imagen movida, exposición y sonido saturado (marcadores rojos), y la "
                     "secuencia «Selects» con los mejores tramos.", (), ejecutar)
