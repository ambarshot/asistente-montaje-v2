import json
import os
import time

import pytest

from asistente import codificadores
from asistente.codificadores import CANDIDATOS, args_video, detectar, orden
from asistente.rutas import buscar_herramienta, carpeta_datos

TODOS_SI = {c: {"8": True, "10": True} for familia in CANDIDATOS.values() for c in familia}


def _pares(args):
    return dict(zip(args[::2], args[1::2]))


@pytest.mark.parametrize("codificador, uso, diez, esperado", [
    ("hevc_nvenc", "cfr", False, {"-c:v": "hevc_nvenc", "-cq": "16", "-tag:v": "hvc1", "-pix_fmt": "yuv420p"}),
    ("hevc_nvenc", "cfr", True, {"-c:v": "hevc_nvenc", "-cq": "16", "-profile:v": "main10", "-pix_fmt": "p010le"}),
    ("hevc_qsv", "cfr", False, {"-c:v": "hevc_qsv", "-global_quality": "16", "-tag:v": "hvc1"}),
    ("hevc_amf", "cfr", True, {"-c:v": "hevc_amf", "-qp_i": "16", "-qp_p": "16", "-pix_fmt": "p010le"}),
    ("libx264", "cfr", False, {"-c:v": "libx264", "-crf": "16", "-preset": "medium", "-pix_fmt": "yuv420p"}),
    ("libx265", "cfr", True, {"-c:v": "libx265", "-crf": "16", "-pix_fmt": "yuv420p10le", "-tag:v": "hvc1"}),
    ("h264_nvenc", "proxy", False, {"-c:v": "h264_nvenc", "-cq": "28", "-pix_fmt": "yuv420p"}),
    ("h264_qsv", "proxy", False, {"-c:v": "h264_qsv", "-global_quality": "28"}),
    ("h264_amf", "proxy", False, {"-c:v": "h264_amf", "-qp_i": "28"}),
    ("libx264", "proxy", False, {"-c:v": "libx264", "-crf": "26", "-pix_fmt": "yuv420p"}),
])
def test_args_por_codificador_tabla(codificador, uso, diez, esperado):
    pares = _pares(args_video(codificador, uso, diez))
    for clave, valor in esperado.items():
        assert pares.get(clave) == valor, (clave, pares)


def test_proxy_siempre_8_bits():
    assert _pares(args_video("h264_nvenc", "proxy", True))["-pix_fmt"] == "yuv420p"


def test_orden_con_gpu():
    assert orden(TODOS_SI, "hevc", False) == ["hevc_nvenc", "hevc_qsv", "hevc_amf", "libx264"]
    assert orden(TODOS_SI, "hevc", True) == ["hevc_nvenc", "hevc_qsv", "hevc_amf", "libx265"]
    assert orden(TODOS_SI, "h264", False) == ["h264_nvenc", "h264_qsv", "h264_amf", "libx264"]


def test_orden_salta_lo_que_no_hay():
    disponibles = {**TODOS_SI, "hevc_nvenc": {"8": True, "10": False}, "hevc_qsv": {"8": False, "10": False}}
    assert orden(disponibles, "hevc", True) == ["hevc_amf", "libx265"]


def test_orden_sin_gpu_solo_cpu(monkeypatch):
    monkeypatch.setenv("ASISTENTE_SIN_GPU", "1")
    assert orden(TODOS_SI, "hevc", False) == ["libx264"]
    assert orden(TODOS_SI, "h264", False) == ["libx264"]


def test_cache_se_reusa_y_caduca(tmp_path, monkeypatch):
    ffmpeg = tmp_path / "ffmpeg.exe"
    ffmpeg.write_bytes(b"falso")
    llamadas = []

    def probar(_ffmpeg, codificador, diez):
        llamadas.append(codificador)
        return codificador.startswith("lib")

    monkeypatch.setattr(codificadores, "_probar", probar)
    primero = detectar(ffmpeg)
    assert primero["libx264"]["8"] and not primero["h264_nvenc"]["8"]
    n = len(llamadas)
    assert n > 0
    assert detectar(ffmpeg) == primero and len(llamadas) == n          # se reusa
    detectar(ffmpeg, forzar=True)
    assert len(llamadas) == 2 * n                                       # forzado
    os.utime(ffmpeg, ns=(time.time_ns(), time.time_ns() + 10**9))       # ffmpeg cambia
    detectar(ffmpeg)
    assert len(llamadas) == 3 * n
    cache = carpeta_datos() / "codificadores.json"
    datos = json.loads(cache.read_text(encoding="utf-8"))
    datos["fecha"] = time.time() - 31 * 86400                           # más de 30 días
    cache.write_text(json.dumps(datos), encoding="utf-8")
    detectar(ffmpeg)
    assert len(llamadas) == 4 * n


def test_detectar_con_ffmpeg_real_tiene_libx264():
    ffmpeg = buscar_herramienta("ffmpeg")
    if ffmpeg is None:
        pytest.skip("No hay ffmpeg")
    disponibles = detectar(ffmpeg)
    assert disponibles["libx264"]["8"] is True
    assert disponibles["libx265"]["10"] is True


def test_args_funcionan_con_los_disponibles():
    """Los argumentos de cada codificador que hay en este PC los acepta ffmpeg de verdad."""
    import subprocess
    ffmpeg = buscar_herramienta("ffmpeg")
    if ffmpeg is None:
        pytest.skip("No hay ffmpeg")
    disponibles = detectar(ffmpeg)
    casos = [(c, "cfr", diez) for c in CANDIDATOS["hevc"] + ["libx264"] for diez in (False, True)
             if disponibles[c]["10" if diez else "8"] and not (c == "libx264" and diez)]
    casos += [(c, "proxy", False) for c in CANDIDATOS["h264"] if disponibles[c]["8"]]
    for codificador, uso, diez in casos:
        r = subprocess.run([str(ffmpeg), "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=25:d=0.2",
                            *args_video(codificador, uso, diez), "-f", "null", "-"], capture_output=True)
        assert r.returncode == 0, (codificador, uso, diez, r.stderr[-300:])
