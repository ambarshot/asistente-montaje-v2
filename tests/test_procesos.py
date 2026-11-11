import time

import pytest

from asistente.procesos import FfmpegFallido, ejecutar_ffmpeg
from asistente.rutas import buscar_herramienta
from asistente.trabajos import GestorTrabajos


@pytest.fixture
def ffmpeg():
    ruta = buscar_herramienta("ffmpeg")
    if ruta is None:
        pytest.skip("No hay ffmpeg")
    return ruta


def esperar(gestor, id_, limite=20):
    fin = time.monotonic() + limite
    while time.monotonic() < fin:
        info = gestor.obtener(id_)
        if info["estado"] != "en_marcha":
            return info
        time.sleep(0.02)
    raise AssertionError(f"El trabajo no acabó: {gestor.obtener(id_)}")


def _lavfi(origen, *salida):
    return ["-f", "lavfi", "-i", origen, *salida, "-f", "null", "-"]


def test_progreso_avanza(ffmpeg):
    vistos = []
    ejecutar_ffmpeg(None, [str(ffmpeg), *_lavfi("testsrc=size=160x90:rate=25:duration=3")], 3,
                    al_avanzar=vistos.append)
    assert vistos, "no llegó ningún progreso"
    assert vistos == sorted(vistos)
    assert vistos[-1] >= 2.5


def test_cancelar_mata_el_proceso(ffmpeg):
    gestor = GestorTrabajos()
    empezado = []

    def trabajo(ctx):
        ejecutar_ffmpeg(ctx, [str(ffmpeg), "-re", *_lavfi("testsrc=size=160x90:rate=25:duration=120")], 120,
                        al_avanzar=empezado.append)

    id_ = gestor.lanzar("prueba", trabajo)
    fin = time.monotonic() + 10
    while not empezado and time.monotonic() < fin:
        time.sleep(0.02)
    assert empezado
    antes = time.monotonic()
    gestor.cancelar(id_)
    info = esperar(gestor, id_)
    assert info["estado"] == "cancelado"
    assert time.monotonic() - antes < 3


def test_sin_avance_lo_mata(ffmpeg):
    # 1 fotograma cada 100 s: el tiempo de salida no avanza.
    origen = "testsrc=size=160x90:rate=1:duration=1000,realtime=speed=0.01"
    antes = time.monotonic()
    with pytest.raises(FfmpegFallido) as error:
        ejecutar_ffmpeg(None, [str(ffmpeg), *_lavfi(origen)], 1000, sin_avance=1)
    assert time.monotonic() - antes < 6
    assert "parado" in error.value.mensaje


def test_limite_lo_mata(ffmpeg):
    antes = time.monotonic()
    with pytest.raises(FfmpegFallido) as error:
        ejecutar_ffmpeg(None, [str(ffmpeg), "-re", *_lavfi("testsrc=size=160x90:rate=25:duration=120")], 120,
                        limite=1)
    assert time.monotonic() - antes < 6
    assert "demasiado" in error.value.mensaje


def test_error_trae_stderr(ffmpeg, tmp_path):
    with pytest.raises(FfmpegFallido) as error:
        ejecutar_ffmpeg(None, [str(ffmpeg), "-i", str(tmp_path / "no-existe.mov"), "-f", "null", "-"], 1)
    assert error.value.mensaje
    assert "no-existe.mov" in error.value.detalle


def test_detalle_sale_en_el_estado():
    gestor = GestorTrabajos()

    def trabajo(ctx):
        ctx.detalle(pasos=[{"id": "cfr", "estado": "hecho"}])

    id_ = gestor.lanzar("prueba", trabajo)
    info = esperar(gestor, id_)
    assert info["estado"] == "terminado"
    assert info["pasos"] == [{"id": "cfr", "estado": "hecho"}]
