import pytest

from asistente import bd
from asistente.perfiles import PERFILES, guardar_pasos, pasos_del_proyecto
from asistente.proyecto import TIPOS_TRABAJO


@pytest.fixture
def con(tmp_path):
    (tmp_path / "_asistente").mkdir()
    return bd.abrir_bd(tmp_path)


def test_hay_perfil_para_cada_tipo():
    assert set(PERFILES) == set(TIPOS_TRABAJO)


@pytest.mark.parametrize("tipo, proxies", [("reel", True), ("videoclip", True), ("evento", True),
                                           ("entrevista", False), ("cortometraje", True)])
def test_perfil_por_tipo(tipo, proxies):
    p = PERFILES[tipo]
    assert p["cfr"]["activo"] is True
    assert p["proxies"]["activo"] is proxies
    assert p["proxies"]["solo_pesados"] is True
    assert p["xml"] == {"activo": True, "dia": True, "camara": True}


def test_sin_guardar_sale_el_perfil(con):
    assert pasos_del_proyecto(con, "entrevista") == PERFILES["entrevista"]


def test_pasos_guardados_mandan_sobre_el_perfil(con):
    guardar_pasos(con, {"proxies": {"activo": True, "solo_pesados": False}, "inventado": {"activo": True}})
    pasos = pasos_del_proyecto(con, "entrevista")
    assert pasos["proxies"] == {"activo": True, "solo_pesados": False}
    assert pasos["cfr"] == PERFILES["entrevista"]["cfr"]
    assert "inventado" not in pasos


def test_perfil_no_se_modifica_al_cambiar_lo_devuelto(con):
    pasos = pasos_del_proyecto(con, "reel")
    pasos["cfr"]["activo"] = False
    assert PERFILES["reel"]["cfr"]["activo"] is True


def test_tipo_desconocido_usa_cortometraje(con):
    assert pasos_del_proyecto(con, None) == PERFILES["cortometraje"]
