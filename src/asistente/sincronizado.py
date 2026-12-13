"""De lo que decidió la sincronía (quién va dónde) a secuencias de varias pistas.

Modo canción → «01_Videoclip — <canción>»: la canción arriba del audio (A1–A2) y cada toma donde suena,
una pista por toma (o compactadas), con su audio desactivado. Modo directo → «01_Multicámara» si dos
cámaras graban a la vez, si no «01_Sincronizado»: una pista por cámara, la grabadora abajo,
los grupos uno detrás de otro. Lo que quedó fuera (menos lo mudo) → «99_Sin sincronizar».
Aquí no se escucha nada ni se escribe XML.
"""

from fractions import Fraction
from pathlib import Path

from asistente.idiomas import t
from asistente.fichas import Ficha
from asistente.montaje import (NOMBRE_FUERA, NOMBRE_MULTICAMARA, NOMBRE_SINCRONIZADO, PREFIJO_VIDEOCLIP, Clip,
                               Formato, Item, Marcador, Pista, Secuencia, _clave_rodaje, _formato_mayoritario,
                               _secuencia_seguida)
from asistente.plan_sincronia import Colocacion, Fuera, Resultado
from asistente.tiempo import fotogramas_a_tc, fotogramas_completos, segundos_a_fotogramas

HUECO_ENTRE_GRUPOS = 2      # s entre un grupo y el siguiente
_PISADA_TOLERADA = 2        # fotogramas: si dos clips seguidos de una cámara se pisan menos, se recorta el primero
ID_VIDEOCLIP, ID_MULTICAMARA, ID_SINCRONIZADO = "secuencia-videoclip", "secuencia-multicamara", "secuencia-sincronizado"
ID_FUERA = "secuencia-sin-sincronizar"


def _fotogramas(segundos: float, fps: Fraction) -> int:
    return segundos_a_fotogramas(Fraction(segundos).limit_denominator(100000), fps)


def _largo(f: Ficha, fps: Fraction) -> int:
    if f.tipo == "video" and f.fps == fps:
        return f.fotogramas
    return fotogramas_completos(f.duracion, fps)


def _formato(r: Resultado, formato: Formato | None) -> Formato | None:
    videos = [c.ficha for c in r.colocadas if c.ficha.tipo == "video" and c.ficha.fps]
    if not videos:
        return None
    return formato or _formato_mayoritario(videos)


def _inicios_de_grupo(r: Resultado, fps: Fraction) -> list[int]:
    """Fotograma de la secuencia en que empieza cada grupo (uno detrás de otro, con hueco)."""
    largos = [0] * r.grupos
    for c in r.colocadas:
        largos[c.grupo] = max(largos[c.grupo], _fotogramas(c.inicio, fps) + _largo(c.ficha, fps))
    inicios, siguiente = [], 0
    for largo in largos:
        inicios.append(siguiente)
        siguiente += largo + _fotogramas(HUECO_ENTRE_GRUPOS, fps)
    return inicios


def _item(clip: Clip, inicio: int, fps: Fraction) -> Item | None:
    """El clip entero en `inicio`; si empieza antes que la secuencia, recortado por delante."""
    largo = _largo(clip.ficha, fps)
    entrada = max(0, -inicio)
    if largo - entrada <= 0:
        return None
    return Item(clip, max(inicio, 0), entrada, largo)


def _fin(item: Item) -> int:
    return item.inicio + item.salida - item.entrada


def _repartir(items: list[Item], nombre: str, activo: bool, tolerancia: int = _PISADA_TOLERADA) -> list[Pista]:
    """Los clips en las menos pistas posibles sin que se pisen. Una pisada de un par de fotogramas
    (redondeos, fps mezclados) se arregla recortando el final del clip anterior."""
    pistas: list[Pista] = []
    for item in sorted(items, key=lambda i: (i.inicio, _clave_rodaje(i.clip.ficha))):
        for pista in pistas:
            ultimo = pista.items[-1]
            pisada = _fin(ultimo) - item.inicio
            if pisada <= 0:
                pista.items.append(item)
                break
            if pisada <= tolerancia and ultimo.salida - ultimo.entrada > pisada:
                ultimo.salida -= pisada
                pista.items.append(item)
                break
        else:
            pistas.append(Pista(nombre if not pistas else f"{nombre} ({len(pistas) + 1})", [item], activo))
    return pistas


def _videoclip(clips: dict[Path, Clip], r: Resultado, formato: Formato, beats, compactar: bool) -> Secuencia | None:
    tema, *tomas = r.colocadas
    if not tomas or tema.ficha.ruta not in clips:
        return None
    fps = formato.fps
    cancion = _item(clips[tema.ficha.ruta], 0, fps)
    if cancion is None:
        return None
    pistas = [Pista(t("sincronizado.cancion"), [cancion])]
    tomas.sort(key=lambda c: (c.ficha.camara, _clave_rodaje(c.ficha)))
    items = [i for c in tomas if c.ficha.ruta in clips
             and (i := _item(clips[c.ficha.ruta], _fotogramas(c.inicio, fps), fps)) is not None]
    if compactar:
        pistas += [Pista(t("sincronizado.tomas-n", n=n), p.items, False) for n, p in enumerate(_repartir(items, t("sincronizado.tomas"), False, 0), 1)]
    else:
        pistas += [Pista(i.clip.nombre, [i], False) for i in items]
    if len(pistas) == 1:
        return None
    return Secuencia(ID_VIDEOCLIP, nombre_de_la_secuencia(r), fps, formato.ancho, formato.alto,
                     marcadores=list(beats), pistas=pistas)


def _directo(clips: dict[Path, Clip], r: Resultado, formato: Formato) -> Secuencia | None:
    fps = formato.fps
    if not _hay_pareja(r):
        return None
    inicios = _inicios_de_grupo(r, fps)
    por_camara: dict[tuple[str, str], list[Item]] = {}
    metraje: dict[str, float] = {}
    for c in r.colocadas:
        f = c.ficha
        if f.ruta not in clips:
            continue
        item = _item(clips[f.ruta], inicios[c.grupo] + _fotogramas(c.inicio, fps), fps)
        if item is None:
            continue
        por_camara.setdefault((f.tipo, f.camara), []).append(item)
        if f.tipo == "video":
            metraje[f.camara] = metraje.get(f.camara, 0.0) + float(f.duracion)
    camaras = sorted(metraje, key=lambda camara: (-metraje[camara], camara))     # V1: la que más grabó
    grabadoras = sorted(camara for tipo, camara in por_camara if tipo == "audio")
    pistas: list[Pista] = []
    for numero, camara in enumerate(camaras):
        suena = not grabadoras and numero == 0
        pistas += _repartir(por_camara[("video", camara)], camara, suena)
    for grabadora in grabadoras:                                                  # la grabadora, abajo, y suena ella
        pistas += _repartir(por_camara[("audio", grabadora)], grabadora, True)
    marcadores = []
    if r.grupos > 1:
        for grupo in range(r.grupos):
            # la hora del vídeo: la de una grabadora puede ser falsa (sin la fecha puesta)
            del_grupo = [c.ficha for c in r.colocadas if c.grupo == grupo]
            primera = min(f.fecha for f in ([f for f in del_grupo if f.tipo == "video"] or del_grupo))
            marcadores.append(Marcador(t("sincronizado.grupo", valor=grupo + 1, primera=primera), entrada=inicios[grupo], color="azul"))
    id_ = ID_MULTICAMARA if _es_multicamara(r) else ID_SINCRONIZADO
    return Secuencia(id_, nombre_de_la_secuencia(r), fps, formato.ancho, formato.alto, marcadores=marcadores, pistas=pistas)


def secuencias_sincronizadas(clips: dict[Path, Clip], r: Resultado | None, formato: Formato | None,
                             beats=(), compactar: bool = False) -> list[Secuencia]:
    """La secuencia sincronizada y, si algo quedó fuera, «Sin sincronizar». Vacío si no se colocó nada."""
    if r is None:
        return []
    formato = _formato(r, formato)
    if formato is None:
        return []
    if r.modo == "cancion":
        principal = _videoclip(clips, r, formato, beats, compactar)
    else:
        principal = _directo(clips, r, formato)
    if principal is None:
        return []
    secuencias = [principal]
    sueltos = [clips[x.ficha.ruta] for x in r.fuera
               if not x.sin_sonido and x.ficha.tipo == "video" and x.ficha.ruta in clips]
    fuera = _secuencia_seguida(ID_FUERA, t(NOMBRE_FUERA), sueltos, formato)
    if fuera is not None:
        secuencias.append(fuera)
    return secuencias


def _es_multicamara(r: Resultado) -> bool:
    """Multicámara es que dos cámaras graben lo mismo a la vez: algún grupo con vídeo de dos cámaras. Una sola
    cámara (aunque un archivo raro parezca de otra, en otro grupo) es «Sincronizado»."""
    por_grupo: dict[int, set[str]] = {}
    for c in r.colocadas:
        if c.ficha.tipo == "video":
            por_grupo.setdefault(c.grupo, set()).add(c.ficha.camara)
    return any(len(camaras) > 1 for camaras in por_grupo.values())


def _hay_pareja(r: Resultado) -> bool:
    """¿Algún grupo tiene más de un clip? (Si no, no hay nada sincronizado que enseñar.)"""
    grupos = [c.grupo for c in r.colocadas]
    return len(grupos) > len(set(grupos))


def nombre_de_la_secuencia(r: Resultado) -> str | None:
    """Cómo se llamará la secuencia sincronizada (None si no se colocó nada)."""
    if not _hay_pareja(r) or not any(c.ficha.tipo == "video" for c in r.colocadas):
        return None
    if r.modo == "cancion":
        return f"{t(PREFIJO_VIDEOCLIP)} — {r.colocadas[0].ficha.ruta.stem}"
    return t(NOMBRE_MULTICAMARA if _es_multicamara(r) else NOMBRE_SINCRONIZADO)


def tc_en(fps: Fraction, r: Resultado, grupo: int, segundos: float) -> str:
    """Timecode de la secuencia sincronizada (a esos fps) que corresponde a ese segundo de ese grupo."""
    inicios = [0] if r.modo == "cancion" else _inicios_de_grupo(r, fps)
    return fotogramas_a_tc(max(0, inicios[grupo] + _fotogramas(segundos, fps)), fps)


def tc_en_secuencia(secuencia: Secuencia, r: Resultado, grupo: int, segundos: float) -> str:
    return tc_en(secuencia.fps, r, grupo, segundos)


def tc_del_candidato(f: Fuera, secuencia: Secuencia, r: Resultado) -> str | None:
    """Dónde iría, en la secuencia sincronizada, un clip que quedó fuera (None si no hay candidato)."""
    if f.candidato is None:
        return None
    return tc_en_secuencia(secuencia, r, f.candidato.grupo, f.candidato.inicio)


def tc_de_la_alternativa(f: Fuera, secuencia: Secuencia, r: Resultado) -> str | None:
    """El otro sitio casi igual de probable, si lo hay."""
    if f.candidato is None or f.encaje is None or f.encaje.alternativa is None:
        return None
    segundos = f.candidato.inicio + (f.encaje.alternativa - f.encaje.desfase)
    return tc_en_secuencia(secuencia, r, f.candidato.grupo, segundos)


__all__ = ["HUECO_ENTRE_GRUPOS", "Colocacion", "secuencias_sincronizadas", "nombre_de_la_secuencia", "tc_en",
           "tc_en_secuencia", "tc_del_candidato", "tc_de_la_alternativa"]
