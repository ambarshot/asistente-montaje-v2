"""Modelo de varias pistas (Fase 5): Pista, Secuencia.pistas y los canales que ocupa cada clip."""

from dataclasses import replace
from datetime import datetime
from fractions import Fraction
from pathlib import Path

import pytest

from asistente.fichas import Ficha
from asistente.montaje import Clip, Item, Pista, Secuencia, canales_de

FPS = Fraction(25)


def ficha(nombre="C0001.MP4", pistas=(2,), tipo="video", fotogramas=250):
    return Ficha(Path("D:/Rodaje") / nombre, tipo, FPS if tipo == "video" else None, fotogramas,
                 Fraction(fotogramas, 25), 1920, 1080, 0, None, pistas[0] if pistas else 0,
                 48000 if pistas else 0, datetime(2026, 11, 10, 10, 0, 0), "Cámara A", False, tuple(pistas))


def item(inicio, largo, nombre="C0001.MP4", **mas):
    return Item(Clip(f"clip-{nombre}", ficha(nombre, **mas), nombre), inicio, 0, largo)


def test_secuencia_antigua_es_una_pista():
    s = Secuencia("s", "Todo", FPS, 1920, 1080, items=[item(0, 100), item(100, 50)])
    pistas = s.todas_las_pistas()
    assert len(pistas) == 1
    assert pistas[0].items is s.items
    assert pistas[0].audio_activo is True


def test_secuencia_con_pistas_no_inventa_otra():
    s = Secuencia("s", "Multi", FPS, 1920, 1080,
                  pistas=[Pista("Cámara A", [item(0, 100)]), Pista("Cámara B", [item(10, 100, "B.MP4")])])
    assert [p.nombre for p in s.todas_las_pistas()] == ["Cámara A", "Cámara B"]


def test_duracion_con_varias_pistas():
    s = Secuencia("s", "Multi", FPS, 1920, 1080,
                  pistas=[Pista("Cámara A", [item(0, 100)]),
                          Pista("Grabadora", [item(40, 300, "ZOOM0001.WAV", tipo="audio")], audio_activo=False)])
    assert s.duracion == 340


def test_secuencia_vacia_dura_cero():
    assert Secuencia("s", "Vacía", FPS, 1920, 1080).duracion == 0
    assert Secuencia("s", "Vacía", FPS, 1920, 1080).todas_las_pistas() == []


@pytest.mark.parametrize("pistas, esperado", [
    ((), []),
    ((1,), [(1, 1, "mono")]),
    ((2,), [(1, 1, "stereo"), (1, 2, "stereo")]),
    ((4,), [(1, 1, "mono"), (1, 2, "mono"), (1, 3, "mono"), (1, 4, "mono")]),
    ((1, 1, 1, 1), [(1, 1, "mono"), (2, 1, "mono"), (3, 1, "mono"), (4, 1, "mono")]),
    ((2, 4), [(1, 1, "stereo"), (1, 2, "stereo"), (2, 1, "mono"), (2, 2, "mono"), (2, 3, "mono"),
              (2, 4, "mono")]),
])
def test_canales_de_tabla(pistas, esperado):
    assert canales_de(ficha(pistas=pistas)) == esperado


def test_canales_de_ficha_antigua_sin_pistas():
    """Una ficha construida sin `pistas_audio` (código y tests anteriores) usa `canales_audio`."""
    antigua = replace(ficha(pistas=(2,)), pistas_audio=())
    assert canales_de(antigua) == [(1, 1, "stereo"), (1, 2, "stereo")]
