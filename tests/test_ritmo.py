"""Beats y BPM de una canción (Fase 5). Canciones sintéticas de tempo conocido."""

from fractions import Fraction

import numpy as np
import pytest

from asistente.ritmo import Ritmo, ajustar, detectar, marcadores
from tests.sonidos import a_8k, cancion, escena


def _detectar(bpm, segundos=40, **mas):
    return detectar(a_8k(cancion(bpm, segundos, **mas)), 8000)


@pytest.mark.parametrize("bpm", [90, 120, 128, 174])
def test_bpm_de_cancion_sintetica(bpm):
    r = _detectar(bpm)
    posibles = [bpm, bpm / 2] if bpm == 174 else [bpm]
    assert any(abs(r.bpm - b) <= 1 for b in posibles), r.bpm
    assert r.confianza >= 0.5


@pytest.mark.parametrize("bpm,primer_golpe", [(90, 0.0), (120, 0.37), (128, 1.2)])
def test_beats_caen_en_los_golpes(bpm, primer_golpe):
    r = _detectar(bpm, primer_golpe=primer_golpe)
    paso = 60 / bpm
    assert len(r.beats) >= 0.9 * (40 - primer_golpe) / paso
    for beat in r.beats:
        fuera = (beat - primer_golpe) % paso
        assert min(fuera, paso - fuera) <= 0.03, (beat, fuera)
    assert list(r.beats) == sorted(r.beats)


def test_acepta_sonido_a_48_khz():
    r = detectar(cancion(120, 20), 48000)
    assert abs(r.bpm - 120) <= 1


def test_silencio_o_sin_ritmo_confianza_baja():
    assert detectar(np.zeros(8000 * 20, dtype=np.int16), 8000) == Ritmo(0.0, (), 0.0)
    assert detectar(a_8k(escena(3, 30)), 8000).confianza < 0.3
    assert detectar(np.zeros(100, dtype=np.int16), 8000).confianza == 0.0


RITMO = Ritmo(120.0, tuple(1.0 + 0.5 * k for k in range(16)), 0.9)


def test_ajustar_de_serie_todos_los_beats_y_compas_de_cuatro():
    beats = ajustar(RITMO)
    assert [t for t, _ in beats] == list(RITMO.beats)
    assert [primero for _, primero in beats[:6]] == [True, False, False, False, True, False]


def test_mitad_y_doble():
    assert [t for t, _ in ajustar(RITMO, tempo="mitad")][:3] == [1.0, 2.0, 3.0]
    doble = ajustar(RITMO, tempo="doble")
    assert [t for t, _ in doble][:4] == [1.0, 1.25, 1.5, 1.75]
    assert len(doble) == 32                       # también después del último, al mismo paso
    assert [p for _, p in doble[:5]] == [True, False, False, False, True]


def test_desplazar():
    assert ajustar(RITMO, desplazar_ms=-40)[0][0] == pytest.approx(0.96)
    assert ajustar(RITMO, desplazar_ms=40)[1][0] == pytest.approx(1.54)
    antes_de_cero = ajustar(Ritmo(120.0, (0.0, 0.5, 1.0), 0.9), desplazar_ms=-100)
    assert antes_de_cero[0][0] == pytest.approx(0.4)          # nunca antes del principio


def test_cada_compas():
    assert ajustar(RITMO, cada=4) == [(1.0, True), (3.0, True), (5.0, True), (7.0, True)]
    assert ajustar(RITMO, cada=2)[:3] == [(1.0, True), (2.0, False), (3.0, True)]


def test_el_compas_empieza_en_otro_beat():
    beats = ajustar(RITMO, primer_tiempo=3)
    assert [p for _, p in beats[:7]] == [False, False, True, False, False, False, True]
    assert ajustar(RITMO, cada=4, primer_tiempo=3)[0] == (2.0, True)
    assert ajustar(RITMO, cada=2, primer_tiempo=2)[:2] == [(1.5, True), (2.5, False)]


def test_marcadores_verdes_y_azules():
    m = marcadores(ajustar(RITMO), Fraction(25))
    assert [(x.nombre, x.entrada, x.color) for x in m[:5]] == [
        ("Compás 1", 25, "azul"), ("Beat", 38, None), ("Beat", 50, None), ("Beat", 63, None), ("Compás 2", 75, "azul")]
    assert all(x.salida == -1 for x in m)


def test_marcadores_en_fotogramas_distintos():
    juntos = [(k * 0.01, k % 4 == 0) for k in range(40)]     # 100 por segundo: muchos caen en el mismo fotograma
    m = marcadores(juntos, Fraction(24000, 1001))
    entradas = [x.entrada for x in m]
    assert len(entradas) == len(set(entradas)) == 10
    assert m[0].nombre == "Compás 1"                         # si coinciden, manda el del compás
