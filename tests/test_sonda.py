import time

import pytest

from asistente.rutas import buscar_herramienta
from asistente.sonda import SondaFallida, sondear


@pytest.fixture
def ffprobe():
    ruta = buscar_herramienta("ffprobe")
    if ruta is None:
        pytest.skip("No hay ffprobe")
    return ruta


def test_lee_muestra(muestras, ffprobe):
    datos = sondear(muestras / "h25.mp4", ffprobe)
    tipos = {s["codec_type"] for s in datos["streams"]}
    assert {"audio", "video"} <= tipos  # además, una pista "data" con el timecode
    assert datos["streams"][0]["r_frame_rate"] == "25/1"


def test_lee_ruta_con_tildes_y_ampersand(muestras, ffprobe):
    datos = sondear(muestras / "Tarjeta Año 2º & cía" / "C0001.MP4", ffprobe)
    assert datos["streams"]


def test_roto_lanza_sonda_fallida(muestras, ffprobe):
    with pytest.raises(SondaFallida) as error:
        sondear(muestras / "roto.mp4", ffprobe)
    assert error.value.mensaje == "No he podido leer este archivo: puede estar dañado o incompleto."


def test_limite_de_tiempo(tmp_path):
    lento = tmp_path / "ffprobe_lento.cmd"
    lento.write_text("@ping -n 30 127.0.0.1 >nul 2>nul\n", encoding="ascii")
    inicio = time.monotonic()
    with pytest.raises(SondaFallida) as error:
        sondear(tmp_path / "x.mp4", lento, limite=0.5)
    assert time.monotonic() - inicio < 5
    assert "tardado demasiado" in error.value.mensaje
