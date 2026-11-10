from fractions import Fraction

import pytest

from asistente import tiempo

F2997 = Fraction(30000, 1001)
F5994 = Fraction(60000, 1001)
F23976 = Fraction(24000, 1001)


@pytest.mark.parametrize("fps, esperado", [
    (F23976, (24, True)), (Fraction(24), (24, False)), (Fraction(25), (25, False)),
    (F2997, (30, True)), (Fraction(30), (30, False)), (Fraction(50), (50, False)),
    (F5994, (60, True)),
])
def test_base_y_ntsc(fps, esperado):
    assert tiempo.base_y_ntsc(fps) == esperado


def test_drop_solo_en_2997_y_5994():
    assert tiempo.es_drop(F2997) and tiempo.es_drop(F5994)
    assert not tiempo.es_drop(F23976)
    assert not tiempo.es_drop(Fraction(25))


def test_tc_df_conocidos():
    assert tiempo.tc_a_fotogramas("00:10:00;00", F2997) == 17982
    assert tiempo.tc_a_fotogramas("01:00:00;00", F2997) == 107892
    assert tiempo.fotogramas_a_tc(107892, F2997) == "01:00:00;00"
    assert tiempo.fotogramas_a_tc(1800, F2997) == "00:01:00;02"


def test_tc_ndf():
    assert tiempo.tc_a_fotogramas("01:00:00:00", Fraction(25)) == 90000
    assert tiempo.fotogramas_a_tc(90001, Fraction(25)) == "01:00:00:01"
    assert tiempo.fotogramas_a_tc(24, F23976) == "00:00:01:00"  # 23,976 nunca DF


@pytest.mark.parametrize("fps", [F2997, F5994, Fraction(25)])
def test_ida_y_vuelta(fps):
    for n in range(0, 200_000, 7):
        assert tiempo.tc_a_fotogramas(tiempo.fotogramas_a_tc(n, fps), fps) == n


def test_fracciones_fcpxml():
    assert tiempo.fotogramas_a_fraccion(3, F2997) == "1001/10000s"
    assert tiempo.fotogramas_a_fraccion(0, F2997) == "0s"
    assert tiempo.fotogramas_a_fraccion(250, Fraction(25)) == "10s"


def test_segundos_a_fotogramas_redondea():
    assert tiempo.segundos_a_fotogramas(Fraction(1), F2997) == 30
    assert tiempo.segundos_a_fotogramas(Fraction(2), Fraction(25)) == 50
    assert tiempo.segundos_a_fotogramas(Fraction(1, 50), Fraction(25)) == 1  # medio fotograma sube


def test_fps_desde_texto():
    assert tiempo.fps_desde_texto("30000/1001") == F2997
    assert tiempo.fps_desde_texto("25") == Fraction(25)
    assert tiempo.fps_desde_texto("0/0") is None
    assert tiempo.fps_desde_texto("") is None


def test_2997_sin_drop_si_el_tc_usa_dos_puntos():
    assert tiempo.tc_a_fotogramas("01:00:00:00", F2997) == 108000
    assert tiempo.tc_es_drop("01:00:00:00", F2997) is False
    assert tiempo.tc_es_drop("01:00:00;00", F2997) is True
    assert tiempo.tc_es_drop("01:00:00;00", Fraction(25)) is False
