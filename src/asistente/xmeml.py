"""Escritor de XML FCP7 (xmeml v4): lo importan Premiere Pro, DaVinci Resolve y FilmCraft.

Solo traduce el modelo de `montaje`. La forma (orden de etiquetas, pistas con enabled/locked,
audio estéreo en dos pistas, uuid, pproTicks, pproColor) copia lo que exporta el propio
Premiere, para dar los menos motivos posibles a versiones estrictas. Reglas y lo ya
comprobado en editores: .claude/skills/premiere-xml.
"""

import uuid
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from urllib.parse import quote, unquote

from asistente.montaje import Bin, Clip, Item, Marcador, Proyecto, Secuencia
from asistente.tiempo import (base_y_ntsc, fotogramas_a_tc, fotogramas_completos, segundos_a_fotogramas,
                              tc_a_fotogramas, tc_es_drop)

FPS_SIN_VIDEO = Fraction(25)
TICKS_POR_SEGUNDO = 254016000000  # unidad de tiempo interna de Premiere
# Colores de marcador leídos de un XML exportado por Premiere 26.3 (solo <pproColor>).
# El verde es el color por defecto: va SIN etiqueta de color.
COLORES_PPRO = {"rojo": 4281740498, "azul": 4294741314}
_ESPACIO_UUID = uuid.UUID("6f1c2f0e-6f6b-5d0a-9a57-617369737465")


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
    if m.color in COLORES_PPRO:
        _sub(e, "pproColor", COLORES_PPRO[m.color])


def _cerrar_pista(pista, canal_salida: int | None = None):
    _sub(pista, "enabled", "TRUE")
    _sub(pista, "locked", "FALSE")
    if canal_salida is not None:
        _sub(pista, "outputchannelindex", canal_salida)


def _pistas_audio(padre) -> list:
    """Una pista estéreo, escrita como Premiere: dos pistas, una por canal."""
    return [_sub(padre, "track", premiereTrackType="Stereo", currentExplodedTrackIndex=str(n),
                 totalExplodedTrackCount="2") for n in (0, 1)]


def _canales_de(clip: Clip) -> int:
    """Pistas de audio que ocupa el clip: 0 (mudo), 1 (mono) o 2 (estéreo; lo demás se trata así)."""
    return min(clip.ficha.canales_audio, 2)


def _tipo_canal(clip: Clip) -> str:
    return "mono" if _canales_de(clip) == 1 else "stereo"


def _pista_origen(item, indice: int):
    origen = _sub(item, "sourcetrack")
    _sub(origen, "mediatype", "audio")
    _sub(origen, "trackindex", indice)


def _bin_de_secuencias(nombre: str, secuencias: list[Secuencia]) -> Bin:
    """Las secuencias sueltas arriba y las de cada `carpeta` (Por día, Por cámara) en su sub-bin."""
    raiz = Bin(nombre)
    for s in secuencias:
        actual = raiz
        for parte in s.carpeta:
            siguiente = next((h for h in actual.hijos if isinstance(h, Bin) and h.nombre == parte), None)
            if siguiente is None:
                siguiente = Bin(parte)
                actual.hijos.append(siguiente)
            actual = siguiente
        actual.hijos.append(s)
    return raiz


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

    def _id_maestro(self, clip: Clip) -> str:
        return self.ids_maestro.setdefault(clip.ficha.ruta, f"masterclip-{len(self.ids_maestro) + 1}")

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
            elif isinstance(hijo, Secuencia):
                self._secuencia(hijos, hijo)
            else:
                self._clip(hijos, hijo)

    def _clip(self, padre, clip: Clip):
        f = clip.ficha
        maestro = self._id_maestro(clip)
        id_ = maestro if clip.subclip is None else f"subclip-{clip.id}"
        e = _sub(padre, "clip", id=id_, explodedTracks="true")
        fps = self._fps_clip(clip)
        _sub(e, "masterclipid", maestro)
        _sub(e, "ismasterclip", "TRUE" if clip.subclip is None else "FALSE")
        duracion = self._duracion_clip(clip)
        _sub(e, "duration", duracion)
        _rate(e, fps)
        entrada, salida = clip.subclip or (-1, -1)
        _sub(e, "in", entrada)
        _sub(e, "out", salida)
        if clip.subclip is not None:
            info = _sub(e, "subclipinfo")
            _sub(info, "startoffset", entrada)
            _sub(info, "endoffset", duracion - salida)
        _sub(e, "name", clip.nombre)
        media = _sub(e, "media")

        def interno(pista, sufijo: str, **atributos):
            item = _sub(pista, "clipitem", id=f"{id_}-{sufijo}", **atributos)
            _sub(item, "masterclipid", maestro)
            _sub(item, "name", clip.nombre)
            _rate(item, fps)
            self._file(item, clip)
            return item

        if f.tipo == "video":
            pista = _sub(_sub(media, "video"), "track")
            interno(pista, "v")
            _cerrar_pista(pista)
        if f.canales_audio:
            audio = _sub(media, "audio")
            for indice, pista in enumerate(_pistas_audio(audio), start=1):
                if indice <= _canales_de(clip):
                    _pista_origen(interno(pista, f"a{indice}", premiereChannelType=_tipo_canal(clip)), indice)
                _cerrar_pista(pista, indice)
        for m in clip.marcadores:
            _marcador(e, m)

    # --- secuencias ---
    def _uuid(self, s: Secuencia) -> str:
        """Estable: la misma secuencia con los mismos clips da siempre el mismo uuid."""
        huella = "|".join([self.p.nombre, s.id, s.nombre, str(s.fps), f"{s.ancho}x{s.alto}",
                           *(f"{i.clip.ficha.ruta}:{i.inicio}:{i.entrada}:{i.salida}" for i in s.items)])
        return str(uuid.uuid5(_ESPACIO_UUID, huella))

    def _formato(self, padre, s: Secuencia):
        sc = _sub(_sub(padre, "format"), "samplecharacteristics")
        _rate(sc, s.fps)
        _sub(sc, "width", s.ancho)
        _sub(sc, "height", s.alto)
        _sub(sc, "anamorphic", "FALSE")
        _sub(sc, "pixelaspectratio", "square")
        _sub(sc, "fielddominance", "none")

    def _clipitem(self, pista, s: Secuencia, item: Item, id_: str, **atributos):
        clip = item.clip
        f = clip.ficha
        e = _sub(pista, "clipitem", id=id_, **atributos)
        _sub(e, "masterclipid", self._id_maestro(clip))
        _sub(e, "name", clip.nombre)
        _sub(e, "enabled", "TRUE")
        _sub(e, "duration", f.fotogramas if f.fps == s.fps else fotogramas_completos(f.duracion, s.fps))
        _rate(e, s.fps)
        _sub(e, "start", item.inicio)
        _sub(e, "end", item.inicio + item.salida - item.entrada)
        _sub(e, "in", item.entrada)
        _sub(e, "out", item.salida)
        ticks = Fraction(TICKS_POR_SEGUNDO) / s.fps
        _sub(e, "pproTicksIn", int(item.entrada * ticks))
        _sub(e, "pproTicksOut", int(item.salida * ticks))
        self._file(e, clip)
        return e

    def _secuencia(self, padre, s: Secuencia):
        e = _sub(padre, "sequence", id=s.id, explodedTracks="true")
        _sub(e, "uuid", self._uuid(s))
        # Una secuencia vacía con duración 0 sale en Premiere acabando en 23:00:00:01: mínimo 1 fotograma.
        _sub(e, "duration", max(s.duracion, 1))
        _rate(e, s.fps)
        _sub(e, "name", s.nombre)
        media = _sub(e, "media")
        video = _sub(media, "video")
        self._formato(video, s)
        pista_v = _sub(video, "track")
        audio = _sub(media, "audio")
        _sub(audio, "numOutputChannels", 2)
        sc = _sub(_sub(audio, "format"), "samplecharacteristics")
        _sub(sc, "depth", 16)
        _sub(sc, "samplerate", 48000)
        salidas = _sub(audio, "outputs")
        for canal in (1, 2):
            grupo = _sub(salidas, "group")
            _sub(grupo, "index", canal)
            _sub(grupo, "numchannels", 1)
            _sub(grupo, "downmix", 0)
            _sub(_sub(grupo, "channel"), "index", canal)
        pistas_a = _pistas_audio(audio)
        cuenta_audio = [0, 0]

        for posicion, item in enumerate(s.items, start=1):
            self.contador_items += 1
            miembros = [(self._clipitem(pista_v, s, item, f"clipitem-{self.contador_items}"),
                         "video", 1, posicion)]
            for m in item.marcadores:
                _marcador(miembros[0][0], m)
            for canal in range(_canales_de(item.clip)):
                self.contador_items += 1
                cuenta_audio[canal] += 1
                a = self._clipitem(pistas_a[canal], s, item, f"clipitem-{self.contador_items}",
                                   premiereChannelType=_tipo_canal(item.clip))
                _pista_origen(a, canal + 1)
                miembros.append((a, "audio", canal + 1, cuenta_audio[canal]))
            if len(miembros) > 1:
                for destino, *_ in miembros:
                    for elemento, tipo, pista, indice in miembros:
                        enlace = _sub(destino, "link")
                        _sub(enlace, "linkclipref", elemento.get("id"))
                        _sub(enlace, "mediatype", tipo)
                        _sub(enlace, "trackindex", pista)
                        _sub(enlace, "clipindex", indice)
                        if tipo == "audio":
                            _sub(enlace, "groupindex", 1)
        _cerrar_pista(pista_v)
        for canal, pista in enumerate(pistas_a, start=1):
            _cerrar_pista(pista, canal)
        _timecode(e, s.fps, None)
        for m in s.marcadores:
            _marcador(e, m)

    def escribir(self) -> bytes:
        raiz = ET.Element("xmeml", version="4")
        proyecto = _sub(raiz, "project")
        _sub(proyecto, "name", self.p.nombre)
        hijos = _sub(proyecto, "children")
        for b in self.p.bins:
            self._bin(hijos, b)
        if self.p.bin_secuencias:   # al final: los clips de sus secuencias ya están definidos en los bins
            self._bin(hijos, _bin_de_secuencias(self.p.bin_secuencias, self.p.secuencias))
        else:
            for s in self.p.secuencias:
                self._secuencia(hijos, s)
        ET.indent(raiz, space="  ")
        cuerpo = ET.tostring(raiz, encoding="unicode")
        return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n' + cuerpo + "\n").encode("utf-8")


def escribir_xmeml(p: Proyecto) -> bytes:
    return _Escritor(p).escribir()
