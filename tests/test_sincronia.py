"""Encajar dos sonidos: desfase, seguridad, solape parcial, estribillos y deriva (Fase 5)."""

import numpy as np
import pytest

from asistente.sincronia import Encaje, afinar, encajar
from asistente.sonido import huella
from sonidos import a_8k, cancion, como_camara, escena


def medir(ref, clip, esperado=None) -> Encaje:
    return afinar(ref, clip, encajar(huella(ref), huella(clip)), esperado)


@pytest.fixture(scope="module")
def plaza():
    return escena(1, 90)


@pytest.fixture(scope="module")
def grabadora(plaza):
    return a_8k(como_camara(plaza, 0, ruido=0.02, ganancia=0.8, semilla=5))


@pytest.mark.parametrize("desfase", [0.0, 1.234, 37.5, -4.2])
def test_desfase_conocido(plaza, grabadora, desfase):
    camara = a_8k(como_camara(plaza, desfase, segundos=30))
    e = medir(grabadora, camara)
    assert e.estado == "seguro"
    assert abs(e.desfase - desfase) < 0.002
    assert e.confianza >= 0.5
    assert e.alternativa is None


def test_con_ruido_y_otra_ganancia(plaza, grabadora):
    camara = a_8k(como_camara(plaza, 12.0, ruido=1.0, ganancia=0.08, segundos=30))
    e = medir(grabadora, camara)
    assert e.estado == "seguro"
    assert abs(e.desfase - 12.0) < 0.005


def test_solape_parcial_por_delante_y_por_detras(plaza):
    ref = a_8k(como_camara(plaza, 20, segundos=30))            # la escena del 20 al 50
    antes = a_8k(como_camara(plaza, 10, segundos=18))          # del 10 al 28: 8 s comunes
    despues = a_8k(como_camara(plaza, 44, segundos=26))        # del 44 al 70: 6 s comunes
    e = medir(ref, antes)
    assert e.estado == "seguro" and abs(e.desfase + 10) < 0.005 and abs(e.solape - 8) < 0.2
    e = medir(ref, despues)
    assert e.estado == "seguro" and abs(e.desfase - 24) < 0.005 and abs(e.solape - 6) < 0.2


def test_clip_corto_dentro_de_una_grabacion_larga():
    larga = escena(11, 600)
    ref = a_8k(como_camara(larga, 0, ruido=0.02))
    clip = a_8k(como_camara(larga, 431.5, segundos=8))
    e = medir(ref, clip)
    assert e.estado == "seguro" and abs(e.desfase - 431.5) < 0.005


def test_clip_de_otro_momento_sin_encaje(grabadora):
    for semilla in (2, 3, 4):
        otro = a_8k(como_camara(escena(semilla, 40), 0, segundos=30))
        assert medir(grabadora, otro).estado == "sin_encaje"


def test_ningun_falso_seguro_con_clips_cortos():
    """Lo que nunca puede pasar: dar por seguro un clip que no coincide. Los clips cortos contra una
    grabación larga son los que más se prestan a coincidencias casuales."""
    ref = a_8k(como_camara(escena(100, 300), 0, ruido=0.02))
    huella_ref = huella(ref)
    for semilla in range(200, 224):
        clip = a_8k(como_camara(escena(semilla, 7), 0, segundos=5))
        assert afinar(ref, clip, encajar(huella_ref, huella(clip))).estado != "seguro"


def test_menos_de_3_s_comunes_sin_encaje(plaza):
    ref = a_8k(como_camara(plaza, 0, segundos=20))
    clip = a_8k(como_camara(plaza, 18, segundos=12))           # solo 2 s comunes
    assert medir(ref, clip).estado == "sin_encaje"


def test_velocidad_distinta_sin_encaje(plaza, grabadora):
    rapido = a_8k(como_camara(plaza, 10, segundos=40, hz_real=48000 * 0.8))   # playback acelerado
    assert medir(grabadora, rapido).estado == "sin_encaje"


def test_huella_vacia_sin_encaje():
    vacia = np.zeros((0, 8), dtype=np.float32)
    assert encajar(vacia, vacia).estado == "sin_encaje"
    assert afinar(np.zeros(0, dtype=np.int16), np.zeros(0, dtype=np.int16), encajar(vacia, vacia)).estado == "sin_encaje"


@pytest.fixture(scope="module")
def tema():
    return cancion(120, 80, con_estribillo=True)   # un bloque de 16 s que se repite


def test_estribillo_repetido_es_dudoso(tema):
    ref = a_8k(tema)
    toma = a_8k(como_camara(tema, 20, segundos=12))
    e = medir(ref, toma)
    assert e.estado == "dudoso"
    assert e.alternativa is not None
    assert min(abs((e.desfase - 20) % 16), abs((e.desfase - 20) % 16 - 16)) < 0.02   # un sitio posible
    assert abs(e.alternativa - e.desfase) > 1


def test_la_hora_desempata_el_estribillo(tema):
    ref = a_8k(tema)
    toma = a_8k(como_camara(tema, 20, segundos=12))
    e = medir(ref, toma, esperado=21.5)
    assert e.estado == "seguro"
    assert abs(e.desfase - 20) < 0.005


def test_la_hora_no_desempata_si_cae_entre_dos(tema):
    ref = a_8k(tema)
    toma = a_8k(como_camara(tema, 20, segundos=12))
    assert medir(ref, toma, esperado=28.0).estado == "dudoso"


def test_cancion_sin_repetir_encaja(tema):
    libre = cancion(120, 80)
    e = medir(a_8k(libre), a_8k(como_camara(libre, 33.0, segundos=20, ruido=0.3)))
    assert e.estado == "seguro" and abs(e.desfase - 33.0) < 0.005


def test_deriva_medida():
    larga = escena(21, 320)
    ref = a_8k(como_camara(larga, 0, ruido=0.02))
    clip = a_8k(como_camara(larga, 5.0, segundos=300, hz_real=48002.4))   # 50 partes por millón
    e = medir(ref, clip)
    assert e.estado == "seguro"
    assert abs(e.desfase - 5.0) < 0.002
    assert e.deriva == pytest.approx(-0.18, rel=0.10)   # segundos por hora


def test_reloj_casi_igual_desfase_del_inicio():
    larga = escena(22, 140)
    ref = a_8k(como_camara(larga, 0, ruido=0.02))
    clip = a_8k(como_camara(larga, 5.0, segundos=120, hz_real=48000.5))
    e = medir(ref, clip)
    assert e.estado == "seguro" and abs(e.desfase - 5.0) < 0.002
    assert abs(e.deriva) < 0.1


def test_clip_corto_sin_deriva(plaza, grabadora):
    e = medir(grabadora, a_8k(como_camara(plaza, 3.0, segundos=20)))
    assert e.deriva is None
