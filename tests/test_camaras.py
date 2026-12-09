"""1.0.1: un archivo derivado (C0363_stabilized.mp4) va con la cámara de su original; nunca con el nombre de
su carpeta («SIN ESTABILIZAR») como si fuera otra cámara."""

import dataclasses
from datetime import datetime
from pathlib import Path

import pytest

from asistente.camaras import CAMARA_DESCONOCIDA, ajustar_derivados, original_de
from test_cruce_parte import ficha


@pytest.mark.parametrize("nombre, base", [
    ("C0363_stabilized.mp4", "C0363"), ("C0363-Stabilized.MP4", "C0363"), ("C0363 estabilizado.mov", "C0363"),
    ("C0363_edit.mp4", "C0363"), ("IMG_0001_editado.mov", "IMG_0001"), ("C0363_v2.mp4", "C0363"),
    ("C0363_final.mp4", "C0363"), ("C0363_graded.mov", "C0363"), ("C0363 copia.mp4", "C0363"),
    ("C0363.mp4", None), ("Plano_final_boda.mp4", None), ("C0363_Proxy.mov", None)])
def test_original_de(nombre, base):
    assert original_de(nombre) == base


def _de_carpeta(nombre, carpeta, camara=None):
    """Como la deja ficha_desde_ffprobe: sin datos de cámara, el nombre de la carpeta."""
    f = ficha(nombre)
    ruta = Path(f"C:/corto/{carpeta}/{nombre}")
    return dataclasses.replace(f, ruta=ruta, camara=camara or carpeta, fecha=datetime(2026, 12, 1, 9))


def test_derivado_toma_la_camara_y_la_fecha_del_original():
    original = dataclasses.replace(ficha("C0363.MP4"), camara="Sony ZV-E10")
    derivado = _de_carpeta("C0363_stabilized.mp4", "SIN ESTABILIZAR")
    fichas, avisos = ajustar_derivados([original, derivado])
    assert fichas[1].camara == "Sony ZV-E10" and fichas[1].fecha == original.fecha
    assert fichas[0] == original and avisos == []


def test_derivado_sin_original_va_a_camara_desconocida_con_aviso():
    derivado = _de_carpeta("C0363_stabilized.mp4", "SIN ESTABILIZAR")
    fichas, avisos = ajustar_derivados([derivado])
    assert fichas[0].camara == CAMARA_DESCONOCIDA == "Cámara desconocida"
    assert len(avisos) == 1 and "C0363_stabilized.mp4" in avisos[0] and "C0363" in avisos[0]


def test_derivado_con_datos_de_camara_propios_los_conserva_si_no_hay_original():
    derivado = _de_carpeta("C0363_stabilized.mp4", "SIN ESTABILIZAR", camara="Sony ZV-E10")
    fichas, avisos = ajustar_derivados([derivado])
    assert fichas[0].camara == "Sony ZV-E10" and avisos == []


def test_archivos_normales_no_se_tocan():
    a = _de_carpeta("entrevista.mp4", "Camara B")
    assert ajustar_derivados([a]) == ([a], [])
