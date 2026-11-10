"""Escritor de XML FCP7 (xmeml v4): lo importan Premiere Pro, DaVinci Resolve y FilmCraft.

Solo traduce el modelo de `montaje`; reglas en .claude/skills/premiere-xml.
"""

import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from urllib.parse import quote, unquote

from asistente.montaje import Bin, Clip, Item, Marcador, Proyecto, Secuencia
from asistente.tiempo import (base_y_ntsc, fotogramas_a_tc, fotogramas_completos, segundos_a_fotogramas,
                              tc_a_fotogramas, tc_es_drop)

FPS_SIN_VIDEO = Fraction(25)
# Colores de marcador (RGB). Sin confirmar en Premiere: ver la skill premiere-xml.
COLORES = {
    "rojo": (210, 44, 54), "verde": (45, 177, 70), "azul": (63, 109, 222),
    "amarillo": (230, 200, 40), "naranja": (235, 130, 40), "morado": (150, 70, 200),
    "cian": (40, 190, 210), "blanco": (240, 240, 240),
}


def pathurl(ruta: Path) -> str:
    """URL de archivo como la exporta Premiere: file://localhost/D%3A/carpeta/archivo."""
    texto = str(ruta)
    if texto.startswith("\\\\"):  # ruta de red \\servidor\carpeta
        return "file:" + quote(Path(texto).as_posix(), safe="/")
    return "file://localhost/" + quote(Path(texto).as_posix(), safe="/")


def ruta_desde_pathurl(url: str) -> Path:
    if url.startswith("file://localhost/"):
        return Path(unquote(url[len("file://localhost/"):]))
    return Path("//" + unquote(url[len("file://"):]))


def ppro_color(rgb: tuple[int, int, int]) -> int:
    """Entero sin signo ABGR (suposición de la v1: rojo #D22C36 → 4281740498)."""
    r, g, b = rgb
    return (0xFF << 24) | (b << 16) | (g << 8) | r


def _sub(padre, etiqueta, texto=None, **atributos):
    e = ET.SubElement(padre, etiqueta, atributos)
    if texto is not None:
        e.text = str(texto)
    return e


def _rate(padre, fps: Fraction):
    base, ntsc = base_y_ntsc(fps)
    r = _sub(padre, "rate")
    _sub(r, "timebase", base)
    _sub(r, "ntsc", "TRUE" if ntsc else "FALSE")


def _timecode(padre, fps: Fraction, tc: str | None):
    tc = tc or fotogramas_a_tc(0, fps)
    t = _sub(padre, "timecode")
    _rate(t, fps)
    _sub(t, "string", tc)
    _sub(t, "frame", tc_a_fotogramas(tc, fps))
    _sub(t, "displayformat", "DF" if tc_es_drop(tc, fps) else "NDF")


def _marcador(padre, m: Marcador):
    e = _sub(padre, "marker")
    _sub(e, "comment", m.comentario)
    _sub(e, "name", m.nombre)
    _sub(e, "in", m.entrada)
    _sub(e, "out", m.salida)
    if m.color:
        rgb = COLORES[m.color]
        if m.codificacion_color in ("fcp", "ambas"):
            c = _sub(e, "color")
            for nombre, valor in zip(("red", "green", "blue"), rgb):
                _sub(c, nombre, valor)
            _sub(c, "alpha", 255)
        if m.codificacion_color in ("ppro", "ambas"):
            _sub(e, "pproColor", ppro_color(rgb))


class _Escritor:
    def __init__(self, p: Proyecto):
        self.p = p
        self.fps_audio = p.secuencias[0].fps if p.secuencias else FPS_SIN_VIDEO
        self.ids_file: dict[Path, str] = {}
        self.ids_maestro: dict[Path, str] = {}
        self.definidos: set[str] = set()
        self.contador_items = 0

    # --- archivos ---
    def _fps_clip(self, clip: Clip) -> Fraction:
        return clip.ficha.fps or self.fps_audio

    def _duracion_clip(self, clip: Clip) -> int:
        f = clip.ficha
        return f.fotogramas if f.fps else segundos_a_fotogramas(f.duracion, self.fps_audio)

    def _file(self, padre, clip: Clip):
        f = clip.ficha
        id_ = self.ids_file.setdefault(f.ruta, f"file-{len(self.ids_file) + 1}")
        e = _sub(padre, "file", id=id_)
        if id_ in self.definidos:
            return
        self.definidos.add(id_)
        fps = self._fps_clip(clip)
        _sub(e, "name", f.ruta.name)
        _sub(e, "pathurl", pathurl(f.ruta))
        _rate(e, fps)
        _sub(e, "duration", self._duracion_clip(clip))
        if f.tipo == "video":
            _timecode(e, fps, f.tc_inicio)
        media = _sub(e, "media")
        if f.tipo == "video":
            sc = _sub(_sub(media, "video"), "samplecharacteristics")
            _rate(sc, fps)
            _sub(sc, "width", f.ancho)
            _sub(sc, "height", f.alto)
            _sub(sc, "anamorphic", "FALSE")
            _sub(sc, "pixelaspectratio", "square")
            _sub(sc, "fielddominance", "none")
        if f.canales_audio:
            audio = _sub(media, "audio")
            sc = _sub(audio, "samplecharacteristics")
            _sub(sc, "depth", 16)
            _sub(sc, "samplerate", f.frecuencia_audio or 48000)
            _sub(audio, "channelcount", f.canales_audio)

    # --- bins y clips ---
    def _bin(self, padre, b: Bin):
        e = _sub(padre, "bin")
        _sub(e, "name", b.nombre)
        hijos = _sub(e, "children")
        for hijo in b.hijos:
            if isinstance(hijo, Bin):
                self._bin(hijos, hijo)
            else:
                self._clip(hijos, hijo)

    def _clip(self, padre, clip: Clip):
        f = clip.ficha
        if clip.subclip is None:
            maestro = self.ids_maestro.setdefault(f.ruta, f"masterclip-{len(self.ids_maestro) + 1}")
            e = _sub(padre, "clip", id=maestro)
        else:
            maestro = self.ids_maestro.get(f.ruta, clip.id)
            e = _sub(padre, "clip", id=f"subclip-{clip.id}")
        _sub(e, "masterclipid", maestro)
        _sub(e, "ismasterclip", "TRUE" if clip.subclip is None else "FALSE")
        _sub(e, "name", clip.nombre)
        duracion = self._duracion_clip(clip)
        _sub(e, "duration", duracion)
        _rate(e, self._fps_clip(clip))
        entrada, salida = clip.subclip or (-1, -1)
        _sub(e, "in", entrada)
        _sub(e, "out", salida)
        if clip.subclip is not None:
            info = _sub(e, "subclipinfo")
            _sub(info, "startoffset", entrada)
            _sub(info, "endoffset", duracion - salida)
        media = _sub(e, "media")
        if f.tipo == "video":
            item = _sub(_sub(_sub(media, "video"), "track"), "clipitem", id=f"{e.get('id')}-v")
            _sub(item, "name", clip.nombre)
            self._file(item, clip)
        if f.canales_audio:
            item = _sub(_sub(_sub(media, "audio"), "track"), "clipitem", id=f"{e.get('id')}-a")
            _sub(item, "name", clip.nombre)
            self._file(item, clip)
            self._pista_origen(item)
        for m in clip.marcadores:
            _marcador(e, m)

    @staticmethod
    def _pista_origen(item):
        origen = _sub(item, "sourcetrack")
        _sub(origen, "mediatype", "audio")
        _sub(origen, "trackindex", 1)

    # --- secuencias ---
    def _formato(self, padre, s: Secuencia):
        sc = _sub(_sub(padre, "format"), "samplecharacteristics")
        _rate(sc, s.fps)
        _sub(sc, "width", s.ancho)
        _sub(sc, "height", s.alto)
        _sub(sc, "anamorphic", "FALSE")
        _sub(sc, "pixelaspectratio", "square")
        _sub(sc, "fielddominance", "none")

    def _clipitem(self, pista, s: Secuencia, item: Item, id_: str, tipo: str):
        clip = item.clip
        e = _sub(pista, "clipitem", id=id_)
        _sub(e, "masterclipid", self.ids_maestro.get(clip.ficha.ruta, ""))
        _sub(e, "name", clip.nombre)
        _sub(e, "enabled", "TRUE")
        f = clip.ficha
        total = f.fotogramas if f.fps == s.fps else fotogramas_completos(f.duracion, s.fps)
        _sub(e, "duration", total)
        _rate(e, s.fps)
        _sub(e, "start", item.inicio)
        _sub(e, "end", item.inicio + item.salida - item.entrada)
        _sub(e, "in", item.entrada)
        _sub(e, "out", item.salida)
        self._file(e, clip)
        if tipo == "audio":
            self._pista_origen(e)
        else:
            for m in item.marcadores:
                _marcador(e, m)
        return e

    def _secuencia(self, padre, s: Secuencia):
        e = _sub(padre, "sequence", id=s.id)
        _sub(e, "name", s.nombre)
        _sub(e, "duration", s.duracion)
        _rate(e, s.fps)
        _timecode(e, s.fps, None)
        media = _sub(e, "media")
        video = _sub(media, "video")
        self._formato(video, s)
        pista_v = _sub(video, "track")
        audio = _sub(media, "audio")
        _sub(audio, "numOutputChannels", 2)
        sc = _sub(_sub(audio, "format"), "samplecharacteristics")
        _sub(sc, "depth", 16)
        _sub(sc, "samplerate", 48000)
        pista_a = _sub(audio, "track")

        posicion_audio = 0
        for posicion, item in enumerate(s.items, start=1):
            self.contador_items += 1
            id_v = f"clipitem-{self.contador_items}"
            v = self._clipitem(pista_v, s, item, id_v, "video")
            if not item.clip.ficha.canales_audio:
                continue
            self.contador_items += 1
            posicion_audio += 1
            id_a = f"clipitem-{self.contador_items}"
            a = self._clipitem(pista_a, s, item, id_a, "audio")
            for destino in (v, a):
                for ref, tipo, indice in ((id_v, "video", posicion), (id_a, "audio", posicion_audio)):
                    enlace = _sub(destino, "link")
                    _sub(enlace, "linkclipref", ref)
                    _sub(enlace, "mediatype", tipo)
                    _sub(enlace, "trackindex", 1)
                    _sub(enlace, "clipindex", indice)
                    if tipo == "audio":
                        _sub(enlace, "groupindex", 1)
        for m in s.marcadores:
            _marcador(e, m)

    def escribir(self) -> bytes:
        raiz = ET.Element("xmeml", version="4")
        proyecto = _sub(raiz, "project")
        _sub(proyecto, "name", self.p.nombre)
        hijos = _sub(proyecto, "children")
        for b in self.p.bins:
            self._bin(hijos, b)
        for s in self.p.secuencias:
            self._secuencia(hijos, s)
        ET.indent(raiz, space="  ")
        cuerpo = ET.tostring(raiz, encoding="unicode")
        return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n' + cuerpo + "\n").encode("utf-8")


def escribir_xmeml(p: Proyecto) -> bytes:
    return _Escritor(p).escribir()
