"""Qué codificador de vídeo usar: la gráfica si funciona de verdad, si no, el procesador.

Se prueba una vez (0,1 s de negro, 8 y 10 bits) y se guarda en `codificadores.json`; se
repite si cambia ffmpeg o pasan 30 días. Orden: NVENC → Quick Sync → AMF → CPU.
"""

import json
import os
import subprocess
import time
from pathlib import Path

from asistente.procesos import SIN_VENTANA
from asistente.rutas import carpeta_datos

CANDIDATOS = {"h264": ["h264_nvenc", "h264_qsv", "h264_amf", "libx264"],
              "hevc": ["hevc_nvenc", "hevc_qsv", "hevc_amf", "libx265"]}
CADUCA = 30 * 86400
ARCHIVO = "codificadores.json"


def _probar(ffmpeg: Path, codificador: str, diez: bool) -> bool:
    formato = ("yuv420p10le" if codificador.startswith("lib") else "p010le") if diez else "yuv420p"
    orden = [str(ffmpeg), "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi",
             "-i", "color=black:s=256x256:r=25:d=0.1", "-pix_fmt", formato, "-c:v", codificador,
             *(["-profile:v", "main10"] if diez and codificador.startswith("hevc_") else []),
             "-f", "null", "-"]
    try:
        r = subprocess.run(orden, capture_output=True, stdin=subprocess.DEVNULL,
                           creationflags=SIN_VENTANA, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def _huella(ffmpeg: Path) -> dict:
    datos = ffmpeg.stat()
    return {"ffmpeg": str(ffmpeg), "tamano": datos.st_size, "mtime_ns": datos.st_mtime_ns}


def detectar(ffmpeg: Path, forzar: bool = False) -> dict[str, dict]:
    """Por codificador: `{"8": bool, "10": bool}`."""
    cache = carpeta_datos() / ARCHIVO
    huella = _huella(ffmpeg)
    if not forzar:
        try:
            guardado = json.loads(cache.read_text(encoding="utf-8"))
            if (guardado.get("huella") == huella and time.time() - guardado.get("fecha", 0) < CADUCA
                    and guardado.get("resultado")):
                return guardado["resultado"]
        except (OSError, ValueError):
            pass
    resultado = {}
    for familia in CANDIDATOS.values():
        for c in familia:
            # libx264 de 10 bits no sirve para nada aquí (la CPU de 10 bits va con libx265).
            resultado[c] = {"8": _probar(ffmpeg, c, False),
                            "10": c != "libx264" and not c.startswith("h264_") and _probar(ffmpeg, c, True)}
    try:
        cache.write_text(json.dumps({"huella": huella, "fecha": time.time(), "resultado": resultado}),
                         encoding="utf-8")
    except OSError:
        pass
    return resultado


def orden(disponibles: dict, familia: str, diez_bits: bool) -> list[str]:
    """Codificadores a intentar, en orden. El último es siempre el de CPU (el que nunca falla):
    para HEVC de 8 bits es libx264 (libx265 es demasiado lento por CPU)."""
    clave = "10" if diez_bits else "8"
    cpu = "libx265" if familia == "hevc" and diez_bits else "libx264"
    gpu = [] if os.environ.get("ASISTENTE_SIN_GPU") == "1" else [
        c for c in CANDIDATOS[familia] if not c.startswith("lib") and disponibles.get(c, {}).get(clave)]
    return gpu + [cpu]


def args_video(codificador: str, uso: str, diez_bits: bool) -> list[str]:
    """Argumentos de vídeo. `uso`: «cfr» (calidad alta) o «proxy» (H.264 8 bits, ligero)."""
    if uso == "proxy":
        return {
            "h264_nvenc": ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", "28", "-b:v", "0",
                           "-pix_fmt", "yuv420p"],
            "h264_qsv": ["-c:v", "h264_qsv", "-preset", "medium", "-global_quality", "28", "-pix_fmt", "nv12"],
            "h264_amf": ["-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "28", "-qp_p", "28",
                         "-pix_fmt", "yuv420p"],
            "libx264": ["-c:v", "libx264", "-preset", "fast", "-crf", "26", "-pix_fmt", "yuv420p"],
        }[codificador]
    diez = ["-profile:v", "main10", "-pix_fmt", "p010le"] if diez_bits else ["-pix_fmt", "yuv420p"]
    return {
        "hevc_nvenc": ["-c:v", "hevc_nvenc", "-preset", "p6", "-tune", "hq", "-rc", "vbr", "-cq", "16",
                       "-b:v", "0", "-maxrate", "400M", "-bufsize", "800M", *diez, "-tag:v", "hvc1"],
        "hevc_qsv": ["-c:v", "hevc_qsv", "-preset", "slow", "-global_quality", "16", *diez, "-tag:v", "hvc1"],
        "hevc_amf": ["-c:v", "hevc_amf", "-quality", "quality", "-rc", "cqp", "-qp_i", "16", "-qp_p", "16",
                     *diez, "-tag:v", "hvc1"],
        "libx264": ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p"],
        "libx265": ["-c:v", "libx265", "-preset", "medium", "-crf", "16",
                    "-pix_fmt", "yuv420p10le" if diez_bits else "yuv420p", "-tag:v", "hvc1"],
    }[codificador]
