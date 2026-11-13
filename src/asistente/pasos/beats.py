"""Paso «Beats de la canción»: busca el tempo y los golpes, y los deja para el XML como marcadores.

Lo que se oye se guarda en el proyecto (tabla `ritmo`); cambiar un ajuste (cada cuántos, mitad/doble,
desplazar, dónde empieza el compás) no vuelve a escuchar la canción: solo se rehace el XML.
"""

import json

from asistente.derivados import clave, limpiar_partes
from asistente.pasos.base import Paso, ResultadoPaso
from asistente.ritmo import Ritmo, ajustar, detectar
from asistente.sonido import HZ, SinSonido, sacar_mono

VERSION = 1
CONFIANZA_MINIMA = 0.3
AVISO_SIN_CANCION = "No hay canción elegida en el proyecto: no he buscado beats."
_TEMPOS, _CADAS = ("normal", "mitad", "doble"), (1, 2, 4)


def _firma(ruta) -> str:
    try:
        datos = ruta.stat()
        return f"{datos.st_size}:{datos.st_mtime_ns}"
    except OSError:
        return "?"


def _entero(valor, por_defecto: int) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return por_defecto


def ajustes_limpios(ajustes: dict) -> dict:
    """Lo que eligió el montador, con valores válidos pase lo que pase."""
    tempo = ajustes.get("tempo") if ajustes.get("tempo") in _TEMPOS else "normal"
    cada = _entero(ajustes.get("cada"), 1)
    return {"tempo": tempo, "cada": cada if cada in _CADAS else 1,
            "desplazar_ms": max(-2000, min(2000, _entero(ajustes.get("desplazar_ms"), 0))),
            "primer_tiempo": min(4, max(1, _entero(ajustes.get("primer_tiempo"), 1)))}


def ejecutar(ctx, entorno, ajustes: dict) -> ResultadoPaso:
    con, proyecto, cancion = entorno.con, entorno.proyecto, entorno.cancion
    ficha = next((f for f in entorno.fichas if f.ruta == cancion), None) if cancion else None
    if ficha is None:
        return ResultadoPaso(saltados=1, datos={"aviso": AVISO_SIN_CANCION})
    firma, origen = _firma(ficha.ruta), clave(ficha.ruta, proyecto)
    fila = con.execute("SELECT * FROM ritmo WHERE cancion = ?", (origen,)).fetchone()
    if fila is not None and fila["huella"] == firma and fila["version"] == VERSION:
        ritmo, de_antes = Ritmo(fila["bpm"], tuple(json.loads(fila["beats"])), fila["confianza"]), True
    else:
        ctx.comprobar_cancelado()
        ctx.progreso(0, None, f"Buscando los beats de {ficha.ruta.name}…")
        entorno.avance(0, 1)
        tmp = proyecto / "_asistente" / "tmp"
        try:
            ritmo = detectar(sacar_mono(ctx, entorno.ffmpeg, ficha, tmp), HZ)
        except SinSonido as error:
            texto = f"«{ficha.ruta.name}»: no he podido escuchar la canción ({error}). No hay marcadores de beat."
            ctx.incidencia(texto)
            return ResultadoPaso(errores=[texto], datos={"aviso": texto})
        finally:
            limpiar_partes(tmp)
        with con:
            con.execute("INSERT OR REPLACE INTO ritmo(cancion, bpm, beats, confianza, huella, version) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (origen, ritmo.bpm, json.dumps(list(ritmo.beats)), ritmo.confianza, firma, VERSION))
        de_antes = False
    entorno.avance(1, 1)
    if not ritmo.beats:
        texto = f"«{ficha.ruta.name}»: no le encuentro un ritmo claro. No he puesto marcadores de beat."
        ctx.incidencia(texto)
        return ResultadoPaso(saltados=1, datos={"aviso": texto, "cancion": ficha.ruta.name})
    limpios = ajustes_limpios(ajustes)
    entorno.ritmo = ritmo
    entorno.beats = ajustar(ritmo, **limpios)
    factor = {"normal": 1, "mitad": 0.5, "doble": 2}[limpios["tempo"]]
    datos = {"cancion": ficha.ruta.name, "bpm": round(ritmo.bpm * factor, 1), "marcadores": len(entorno.beats),
             "confianza": int(round(ritmo.confianza * 100)), "poco_claro": ritmo.confianza < CONFIANZA_MINIMA}
    if datos["poco_claro"]:
        ctx.incidencia(f"«{ficha.ruta.name}»: el ritmo no está muy claro. Mira si los marcadores de beat caen "
                       "en su sitio; si van a la mitad o al doble, cámbialo en «Beats de la canción».")
    return ResultadoPaso(hechos=0 if de_antes else 1, saltados=1 if de_antes else 0, datos=datos)


PASO_BEATS = Paso("beats", "Beats de la canción",
                  "Marcadores en cada golpe de la canción (verde) y en cada compás (azul), para cortar a ritmo.",
                  (), ejecutar)
