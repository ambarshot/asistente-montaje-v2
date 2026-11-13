"""Paso «Sincronizar por sonido»: escucha los clips, decide dónde va cada uno y lo deja para el XML.

Cada comparación se guarda en el proyecto (tabla `sincronia`): la segunda vez no se vuelve a escuchar
nada que no haya cambiado. El sonido de cada clip solo vive en memoria mientras dura el paso (con un
tope), y el temporal de ffmpeg se borra siempre. El original solo se lee.
"""

import logging
from collections import OrderedDict
from pathlib import Path

from asistente.derivados import clave, limpiar_partes
from asistente.montaje import _formato_mayoritario
from asistente.pasos.base import Paso, ResultadoPaso
from asistente.plan_sincronia import Mudo, Resultado, hay_algo_que_sincronizar, sincronizar_fichas
from asistente.sincronia import Encaje, afinar, encajar
from asistente.sincronizado import nombre_de_la_secuencia, tc_en
from asistente.sonido import SinSonido, huella, sacar_mono

registro = logging.getLogger(__name__)

VERSION = 1                       # sube cuando cambian los umbrales o la forma de comparar: se vuelve a escuchar
MEMORIA_MAXIMA = 400 * 1024 ** 2  # bytes de sonido de clips que se guardan a la vez
_YO = ""                          # `referencia` de la fila que apunta que un clip no tiene sonido
AVISO_NADA = ("No hay nada que sincronizar: hace falta una canción, o audio de grabadora, o dos cámaras "
              "que hayan grabado lo mismo.")


def _firma(f) -> str:
    try:
        datos = f.ruta.stat()
        return f"{datos.st_size}:{datos.st_mtime_ns}"
    except OSError:
        return "?"


class _Sonidos:
    """El mono y la huella de cada clip, con un tope de memoria (se suelta lo que hace más que no se usa)."""

    def __init__(self, ctx, entorno, tmp: Path):
        self.ctx, self.entorno, self.tmp = ctx, entorno, tmp
        self.guardados: OrderedDict = OrderedDict()
        self.mudos: dict[Path, str] = {}
        self.escuchados = 0

    def de(self, f):
        if f.ruta in self.mudos:
            raise Mudo(f)
        if f.ruta in self.guardados:
            self.guardados.move_to_end(f.ruta)
            return self.guardados[f.ruta]
        try:
            mono = sacar_mono(self.ctx, self.entorno.ffmpeg, f, self.tmp)
        except SinSonido as error:
            self.mudos[f.ruta] = str(error)
            raise Mudo(f) from error
        self.escuchados += 1
        par = (mono, huella(mono))
        self.guardados[f.ruta] = par
        while len(self.guardados) > 2 and sum(m.nbytes + h.nbytes for m, h in self.guardados.values()) > MEMORIA_MAXIMA:
            self.guardados.popitem(last=False)
        return par


def _leer(con, proyecto, ref, clip, firma: str) -> Encaje | None:
    fila = con.execute("SELECT * FROM sincronia WHERE clip = ? AND referencia = ?",
                       (clave(clip.ruta, proyecto), clave(ref.ruta, proyecto))).fetchone()
    if fila is None or fila["huella"] != firma or fila["version"] != VERSION:
        return None
    return Encaje(fila["desfase"], fila["confianza"], fila["solape"], fila["deriva"], fila["estado"], fila["alternativa"])


def _apuntar(con, proyecto, ref, clip, firma: str, e: Encaje) -> None:
    with con:
        con.execute("INSERT OR REPLACE INTO sincronia(clip, referencia, desfase, confianza, solape, deriva, "
                    "alternativa, estado, huella, version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (clave(clip.ruta, proyecto), clave(ref.ruta, proyecto), e.desfase, e.confianza, e.solape,
                     e.deriva, e.alternativa, e.estado, firma, VERSION))


def _es_mudo(con, proyecto, f) -> bool:
    fila = con.execute("SELECT huella, version FROM sincronia WHERE clip = ? AND referencia = ? AND "
                       "estado = 'sin_sonido'", (clave(f.ruta, proyecto), _YO)).fetchone()
    return fila is not None and fila["huella"] == _firma(f) and fila["version"] == VERSION


def _apuntar_mudo(con, proyecto, f) -> None:
    with con:
        con.execute("INSERT OR REPLACE INTO sincronia(clip, referencia, estado, huella, version) "
                    "VALUES (?, ?, 'sin_sonido', ?, ?)", (clave(f.ruta, proyecto), _YO, _firma(f), VERSION))


def _porcentaje(confianza: float) -> int:
    return int(round(confianza * 100))


def _datos(r: Resultado, entorno, cancion: Path | None) -> dict:
    """Lo que necesitan el informe y la pantalla, ya en texto (timecodes de la secuencia sincronizada)."""
    videos = [f for f in entorno.fichas if f.tipo == "video" and f.fps]
    fps = _formato_mayoritario(videos).fps
    colocados = [{"archivo": c.ficha.ruta.name, "contra": c.referencia.ruta.name if c.referencia else None,
                  "tc": tc_en(fps, r, c.grupo, c.inicio), "grupo": c.grupo + 1,
                  "confianza": _porcentaje(c.encaje.confianza), "deriva": c.encaje.deriva}
                 for c in r.colocadas if c.encaje is not None]
    fuera = []
    for x in r.fuera:
        fila = {"archivo": x.ficha.ruta.name, "motivo": x.motivo, "sin_sonido": x.sin_sonido, "tc": None,
                "contra": x.referencia.ruta.name if x.referencia else None, "confianza": None, "otro_tc": None}
        if x.candidato is not None:
            fila["tc"] = tc_en(fps, r, x.candidato.grupo, x.candidato.inicio)
            fila["confianza"] = _porcentaje(x.encaje.confianza) if x.encaje else None
            if x.encaje is not None and x.encaje.alternativa is not None:
                fila["otro_tc"] = tc_en(fps, r, x.candidato.grupo,
                                        x.candidato.inicio + x.encaje.alternativa - x.encaje.desfase)
        fuera.append(fila)
    return {"modo": r.modo, "cancion": cancion.name if cancion else None, "secuencia": nombre_de_la_secuencia(r),
            "grupos": r.grupos, "colocados": colocados, "fuera": fuera, "total": len(colocados) + len(fuera)}


def _avisos_de_deriva(ctx, r: Resultado, fps) -> None:
    for c in r.colocadas:
        if c.encaje is None or c.encaje.deriva is None:
            continue
        minutos = float(c.ficha.duracion) / 60
        fotogramas = abs(c.encaje.deriva) * minutos / 60 * float(fps)
        if fotogramas >= 1:
            ctx.incidencia(f"«{c.ficha.ruta.name}» se va separando de «{c.referencia.ruta.name}»: "
                           f"{fotogramas:.0f} fotogramas en {minutos:.0f} min (los relojes de los dos aparatos no van "
                           "igual). Corta el clip por la mitad y recoloca la segunda parte.")


def ejecutar(ctx, entorno, ajustes: dict) -> ResultadoPaso:
    entorno.compactar = bool(ajustes.get("compactar"))
    con, proyecto, cancion = entorno.con, entorno.proyecto, entorno.cancion
    fichas = [f for f in entorno.fichas if f.tipo in ("video", "audio")]
    if not hay_algo_que_sincronizar(fichas, cancion):
        return ResultadoPaso(saltados=1, datos={"aviso": AVISO_NADA})
    tmp = proyecto / "_asistente" / "tmp"
    limpiar_partes(tmp)
    sonidos = _Sonidos(ctx, entorno, tmp)
    sonidos.mudos = {f.ruta: "" for f in fichas if _es_mudo(con, proyecto, f)}
    reutilizados = 0

    def comparar(ref, clip, esperado) -> Encaje:
        nonlocal reutilizados
        ctx.comprobar_cancelado()
        for f in (ref, clip):
            if f.ruta in sonidos.mudos:
                raise Mudo(f)
        firma = f"{_firma(ref)}|{_firma(clip)}|{None if esperado is None else round(esperado, 1)}"
        guardado = _leer(con, proyecto, ref, clip, firma)
        if guardado is not None:
            reutilizados += 1
            return guardado
        try:
            mono_ref, huella_ref = sonidos.de(ref)
            mono_clip, huella_clip = sonidos.de(clip)
        except Mudo as mudo:
            _apuntar_mudo(con, proyecto, mudo.ficha)
            raise
        ctx.comprobar_cancelado()
        e = afinar(mono_ref, mono_clip, encajar(huella_ref, huella_clip), esperado)
        _apuntar(con, proyecto, ref, clip, firma, e)
        return e

    def avisar(hechos: int, total: int) -> None:
        entorno.avance(hechos, total)
        if hechos < total:
            ctx.progreso(hechos, total, f"Escuchando {hechos + 1} de {total}")

    ctx.progreso(0, None, "Escuchando…")
    try:
        r = sincronizar_fichas(fichas, cancion, comparar, avisar)
    finally:
        limpiar_partes(tmp)
    entorno.resultado_sincronia = r
    datos = _datos(r, entorno, cancion)
    datos["escuchados"], datos["reutilizados"] = sonidos.escuchados, reutilizados
    for x in r.fuera:
        if x.sin_sonido:
            ctx.incidencia(f"«{x.ficha.ruta.name}»: no tiene sonido para comparar; no se ha sincronizado.")
    con_sonido = [x for x in r.fuera if not x.sin_sonido]
    if con_sonido:
        uno = len(con_sonido) == 1
        ctx.incidencia(f"{len(con_sonido)} {'clip ha' if uno else 'clips han'} quedado sin sincronizar. En el informe "
                       "está dónde creo que iría cada uno, para colocarlo a mano.")
    videos = [f for f in entorno.fichas if f.tipo == "video" and f.fps]
    _avisos_de_deriva(ctx, r, _formato_mayoritario(videos).fps)
    return ResultadoPaso(hechos=len(datos["colocados"]), saltados=0, datos=datos)


PASO_SINCRONIZAR = Paso("sincronizar", "Sincronizar por sonido",
                        "Coloca cada toma con la canción, o las cámaras y la grabadora entre sí, escuchando el sonido.",
                        (), ejecutar)
