"""Escritor de FCPXML 1.10 (Final Cut Pro y DaVinci Resolve; Premiere no lo importa).

Tiempos racionales en segundos ("1001/30000s"). Un <event> por bin y otro "Secuencias".
"""

import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from urllib.parse import quote

from asistente.idiomas import t
from asistente.montaje import Bin, Clip, Marcador, Proyecto, Secuencia
from asistente.tiempo import es_drop, tc_a_fotogramas, tc_es_drop


def _t(segundos: Fraction) -> str:
    segundos = Fraction(segundos)
    if segundos.denominator == 1:
        return f"{segundos.numerator}s"
    return f"{segundos.numerator}/{segundos.denominator}s"


def src(ruta: Path) -> str:
    texto = str(ruta)
    if texto.startswith("\\\\"):
        return "file:" + quote(Path(texto).as_posix(), safe="/")
    return "file:///" + quote(Path(texto).as_posix(), safe="/:")


def _hojas(bins: list[Bin], prefijo: str = ""):
    """Recorre los bins y devuelve (nombre plano, clips) de los que tienen clips."""
    for b in bins:
        nombre = f"{prefijo} — {b.nombre}" if prefijo else b.nombre
        clips = [h for h in b.hijos if isinstance(h, Clip)]
        if clips:
            yield nombre, clips
        yield from _hojas([h for h in b.hijos if isinstance(h, Bin)], nombre)


def _drop_del_clip(f) -> bool:
    return tc_es_drop(f.tc_inicio, f.fps) if f.tc_inicio else es_drop(f.fps)


class _Escritor:
    def __init__(self, p: Proyecto):
        self.p = p
        self.recursos = ET.Element("resources")
        self.formatos: dict[tuple, str] = {}
        self.assets: dict[Path, str] = {}
        self.inicio_asset: dict[Path, Fraction] = {}

    def _id(self) -> str:
        return f"r{len(self.formatos) + len(self.assets) + 1}"

    def _formato(self, ancho: int, alto: int, fps: Fraction) -> str:
        clave = (ancho, alto, fps)
        if clave not in self.formatos:
            id_ = self._id()
            self.formatos[clave] = id_
            ET.SubElement(self.recursos, "format", id=id_, frameDuration=_t(1 / fps),
                          width=str(ancho), height=str(alto))
        return self.formatos[clave]

    def _asset(self, clip: Clip) -> str:
        f = clip.ficha
        if f.ruta in self.assets:
            return self.assets[f.ruta]
        atributos = {"name": f.ruta.name}
        inicio = Fraction(0)
        if f.tipo == "video":
            formato = self._formato(f.ancho, f.alto, f.fps)
            if f.tc_inicio:
                inicio = Fraction(tc_a_fotogramas(f.tc_inicio, f.fps)) / f.fps
            duracion = Fraction(f.fotogramas) / f.fps
            atributos.update(hasVideo="1", format=formato)
        else:
            duracion = f.duracion
            atributos["hasVideo"] = "0"
        atributos.update(start=_t(inicio), duration=_t(duracion))
        if f.canales_audio:
            atributos.update(hasAudio="1", audioSources=str(len(f.pistas_audio) or 1),
                             audioChannels=str(sum(f.pistas_audio) or f.canales_audio),
                             audioRate=str(f.frecuencia_audio or 48000))
        else:
            atributos["hasAudio"] = "0"
        id_ = self._id()
        self.assets[f.ruta] = id_
        self.inicio_asset[f.ruta] = inicio
        e = ET.SubElement(self.recursos, "asset", id=id_, **atributos)
        ET.SubElement(e, "media-rep", kind="original-media", src=src(f.ruta))
        return id_

    @staticmethod
    def _marcador(padre, inicio: Fraction, duracion: Fraction, m: Marcador):
        atributos = {"start": _t(inicio), "duration": _t(duracion), "value": m.nombre}
        if m.comentario:
            atributos["note"] = m.comentario
        ET.SubElement(padre, "marker", **atributos)

    def _clip_de_bin(self, evento, clip: Clip):
        f = clip.ficha
        ref = self._asset(clip)
        fps = f.fps or (self.p.secuencias[0].fps if self.p.secuencias else Fraction(25))   # como xmeml
        inicio = self.inicio_asset[f.ruta]
        duracion = Fraction(f.fotogramas) / f.fps if f.fps else f.duracion
        if clip.subclip:
            inicio += Fraction(clip.subclip[0]) / fps
            duracion = Fraction(clip.subclip[1] - clip.subclip[0]) / fps
        e = ET.SubElement(evento, "asset-clip", ref=ref, name=clip.nombre, start=_t(inicio),
                          duration=_t(duracion))
        for m in clip.marcadores:
            largo = (m.salida - m.entrada) if m.salida > m.entrada else 1
            self._marcador(e, self.inicio_asset[f.ruta] + Fraction(m.entrada) / fps, largo / fps, m)

    def _secuencia(self, evento, s: Secuencia):
        proyecto = ET.SubElement(evento, "project", name=s.nombre)
        paso = 1 / s.fps
        secuencia = ET.SubElement(
            proyecto, "sequence", format=self._formato(s.ancho, s.alto, s.fps),
            duration=_t(s.duracion * paso), tcStart="0s", tcFormat="DF" if es_drop(s.fps) else "NDF",
            audioLayout="stereo", audioRate="48k")
        spine = ET.SubElement(secuencia, "spine")

        def colocar(padre, item, activo=True, **extra):
            f = item.clip.ficha
            ref = self._asset(item.clip)
            inicio_origen = self.inicio_asset[f.ruta] + item.entrada * paso
            e = ET.SubElement(padre, "asset-clip", ref=ref, name=item.clip.nombre, **extra,
                              offset=_t(item.inicio * paso), start=_t(inicio_origen),
                              duration=_t((item.salida - item.entrada) * paso),
                              tcFormat="DF" if _drop_del_clip(f) else "NDF")
            if (activo if item.audio_activo is None else item.audio_activo) is False and f.canales_audio:
                ET.SubElement(e, "adjust-volume", amount="-96dB")    # su sonido está, pero no suena
            return e

        if s.pistas:
            # Varias pistas: un hueco que dura toda la secuencia y cada clip conectado a él en su «lane»
            # (vídeo hacia arriba; lo de solo audio, hacia abajo). Los marcadores de secuencia, en el hueco.
            hueco = ET.SubElement(spine, "gap", name="Pistas", offset="0s", start="0s",
                                  duration=_t(max(s.duracion, 1) * paso))
            arriba = abajo = 0
            for pista in s.pistas:
                if any(i.clip.ficha.tipo == "video" for i in pista.items):
                    arriba += 1
                    lane = arriba
                else:
                    abajo -= 1
                    lane = abajo
                for item in pista.items:
                    e = colocar(hueco, item, pista.audio_activo, lane=str(lane))
                    for m in item.marcadores:
                        largo = (m.salida - m.entrada) if m.salida > m.entrada else 1
                        self._marcador(e, self.inicio_asset[item.clip.ficha.ruta] + (item.entrada + m.entrada) * paso,
                                       largo * paso, m)
            for m in s.marcadores:
                largo = (m.salida - m.entrada) if m.salida > m.entrada else 1
                self._marcador(hueco, m.entrada * paso, largo * paso, m)
            return

        for item in s.items:
            f = item.clip.ficha
            e = colocar(spine, item)
            marcas = [(item.entrada + m.entrada, m) for m in item.marcadores]
            fin = item.inicio + item.salida - item.entrada
            # FCPXML no tiene marcadores de secuencia: van en el clip que hay en ese instante.
            marcas += [(item.entrada + m.entrada - item.inicio, m) for m in s.marcadores
                       if item.inicio <= m.entrada < fin]
            for fotograma, m in marcas:
                largo = (m.salida - m.entrada) if m.salida > m.entrada else 1
                self._marcador(e, self.inicio_asset[f.ruta] + fotograma * paso, largo * paso, m)

    def escribir(self) -> bytes:
        raiz = ET.Element("fcpxml", version="1.10")
        raiz.append(self.recursos)
        biblioteca = ET.SubElement(raiz, "library")
        for nombre, clips in _hojas(self.p.bins):
            evento = ET.SubElement(biblioteca, "event", name=nombre)
            for clip in clips:
                self._clip_de_bin(evento, clip)
        if self.p.secuencias:
            evento = ET.SubElement(biblioteca, "event", name=self.p.bin_secuencias or t("montaje.secuencias"))
            for s in self.p.secuencias:
                self._secuencia(evento, s)
        ET.indent(raiz, space="  ")
        cuerpo = ET.tostring(raiz, encoding="unicode")
        return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n' + cuerpo + "\n").encode("utf-8")


def escribir_fcpxml(p: Proyecto) -> bytes:
    return _Escritor(p).escribir()
