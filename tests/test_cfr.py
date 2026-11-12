import dataclasses
import shutil
from fractions import Fraction
from pathlib import Path

import pytest

from asistente import bd
from asistente.fichas import ficha_desde_ffprobe
from asistente.pasos import Entorno
from asistente.pasos import cfr
from asistente.pasos.cfr import PASO_CFR, argumentos_cfr, fps_destino
from asistente.rutas import buscar_herramienta
from asistente.sonda import sondear
from asistente.trabajos import Cancelado

from ayudas import Ctx, huella_carpeta
from test_montaje import ficha

CARPETA = ("01_BRUTOS", "2026-11-10", "Apple iPhone 15")


@pytest.fixture(autouse=True)
def solo_cpu(monkeypatch):
    monkeypatch.setenv("ASISTENTE_SIN_GPU", "1")


def _entorno(tmp_path, moviles_vfr, nombres=("IMG_0001.MOV",), extra=()):
    proyecto = tmp_path / "Boda"
    (proyecto / "_asistente").mkdir(parents=True)
    carpeta = proyecto.joinpath(*CARPETA)
    carpeta.mkdir(parents=True)
    ffprobe = buscar_herramienta("ffprobe")
    fichas = []
    for nombre in nombres:
        ruta = carpeta / nombre
        shutil.copy2(moviles_vfr / nombre, ruta)
        fichas.append(ficha_desde_ffprobe(sondear(ruta, ffprobe), ruta, ruta.stat().st_mtime))
    for nombre, datos in extra:
        ruta = carpeta / nombre
        ruta.write_bytes(datos)
        fichas.insert(0, dataclasses.replace(fichas[0], ruta=ruta))
    return Entorno(proyecto=proyecto, con=bd.abrir_bd(proyecto), ffmpeg=buscar_herramienta("ffmpeg"),
                   ffprobe=ffprobe, fichas=fichas, carpetas={f.ruta: CARPETA for f in fichas}, nombre="Boda")


def _pistas(ruta):
    datos = sondear(ruta, buscar_herramienta("ffprobe"))
    return datos, [(s["codec_name"], s.get("channels")) for s in datos["streams"] if s["codec_type"] == "audio"]


def _convertido(entorno, nombre="IMG_0001.MOV"):
    return entorno.proyecto.joinpath("Convertidos", *CARPETA, nombre)


def test_fps_destino():
    def f(fps, n):
        return ficha(f"C{n}.MOV", "2026-11-10 10:00", fps=fps)
    assert fps_destino([f(Fraction(30), 1), f(Fraction(30), 2), f(Fraction(25), 3)]) == 30
    assert fps_destino([f(Fraction(30000, 1001), 1), f(Fraction(60), 2)]) == Fraction(30000, 1001)


def test_argumentos_cfr():
    f = dataclasses.replace(ficha("IMG_0001.MOV", "2026-11-10 10:00", fps=Fraction(30)), tc_inicio="10:00:00:00")
    salida = Path("C:/P/Convertidos/IMG_0001.MOV.parte")
    args = argumentos_cfr(f, salida, "libx264", Fraction(30000, 1001))
    texto = " ".join(args)
    assert args[:2] == ["-i", str(f.ruta)]
    assert args[-1] == str(salida)
    for trozo in ("-map 0:v:0", "-map 0:a?", "-map_metadata 0", "-fps_mode cfr", "-r 30000/1001", "-c:a copy",
                  "-timecode 10:00:00:00", "-f mov", "-c:v libx264"):
        assert trozo in texto, trozo
    mp4 = argumentos_cfr(dataclasses.replace(f, ruta=Path("C0001.MP4")), Path("C0001.MP4.parte"), "libx264",
                         Fraction(25))
    assert "-f mp4" in " ".join(mp4)


def test_vfr_sale_cfr_con_mismo_sonido(tmp_path, moviles_vfr):
    entorno = _entorno(tmp_path, moviles_vfr)
    original = entorno.fichas[0]
    assert original.vfr
    r = PASO_CFR.ejecutar(Ctx(), entorno, {"activo": True})
    assert (r.hechos, r.saltados, r.errores) == (1, 0, [])
    salida = _convertido(entorno)
    datos, _ = _pistas(salida)
    video = next(s for s in datos["streams"] if s["codec_type"] == "video")
    assert video["r_frame_rate"] == video["avg_frame_rate"] == "30/1"
    assert abs(float(datos["format"]["duration"]) - float(original.duracion)) <= 1.5 / 30
    nueva = r.sustituciones[original.ruta]
    assert nueva.ruta == salida and not nueva.vfr and nueva.fps == 30
    assert (nueva.fecha, nueva.camara) == (original.fecha, original.camara)
    assert not list(entorno.proyecto.rglob("*.parte"))


def test_mismas_pistas_y_codecs_que_el_original(tmp_path, moviles_vfr):
    entorno = _entorno(tmp_path, moviles_vfr)
    PASO_CFR.ejecutar(Ctx(), entorno, {"activo": True})
    _, antes = _pistas(entorno.fichas[0].ruta)
    _, despues = _pistas(_convertido(entorno))
    assert antes == despues == [("aac", 2), ("aac", 4)]


def test_diez_bits_se_conserva(tmp_path, moviles_vfr):
    entorno = _entorno(tmp_path, moviles_vfr, nombres=("IMG_0002.MOV",))
    r = PASO_CFR.ejecutar(Ctx(), entorno, {"activo": True})
    assert r.hechos == 1
    datos, _ = _pistas(_convertido(entorno, "IMG_0002.MOV"))
    video = next(s for s in datos["streams"] if s["codec_type"] == "video")
    assert "10" in video["pix_fmt"] and video["codec_name"] == "hevc"


def test_clip_cfr_no_se_toca(tmp_path, moviles_vfr):
    entorno = _entorno(tmp_path, moviles_vfr)
    entorno.fichas = [dataclasses.replace(entorno.fichas[0], vfr=False)]
    r = PASO_CFR.ejecutar(Ctx(), entorno, {"activo": True})
    assert (r.hechos, r.saltados, r.sustituciones) == (0, 0, {})
    assert not (entorno.proyecto / "Convertidos").exists()


def test_segunda_vez_lo_salta(tmp_path, moviles_vfr):
    entorno = _entorno(tmp_path, moviles_vfr)
    PASO_CFR.ejecutar(Ctx(), entorno, {"activo": True})
    r = PASO_CFR.ejecutar(Ctx(), entorno, {"activo": True})
    assert (r.hechos, r.saltados) == (0, 1)
    assert r.sustituciones[entorno.fichas[0].ruta].ruta == _convertido(entorno)


def test_fallo_de_gpu_repite_por_cpu(tmp_path, moviles_vfr, monkeypatch):
    entorno = _entorno(tmp_path, moviles_vfr)
    monkeypatch.setattr(cfr, "orden", lambda disponibles, familia, diez: ["hevc_falso", "libx264"])
    real = cfr.args_video
    monkeypatch.setattr(cfr, "args_video",
                        lambda c, uso, diez: ["-c:v", "no_existe"] if c == "hevc_falso" else real(c, uso, diez))
    ctx = Ctx()
    r = PASO_CFR.ejecutar(ctx, entorno, {"activo": True})
    assert r.hechos == 1 and not r.errores
    fila = entorno.con.execute("SELECT codificador, estado FROM derivados").fetchone()
    assert tuple(fila) == ("libx264", "hecho")
    assert any("IMG_0001.MOV" in i and "procesador" in i for i in ctx.incidencias)


def test_clip_danado_incidencia_y_sigue(tmp_path, moviles_vfr):
    entorno = _entorno(tmp_path, moviles_vfr, extra=[("ROTO.MOV", b"\0" * 5000)])
    ctx = Ctx()
    r = PASO_CFR.ejecutar(ctx, entorno, {"activo": True})
    assert r.hechos == 1 and len(r.errores) == 1 and "ROTO.MOV" in r.errores[0]
    assert any("ROTO.MOV" in i for i in ctx.incidencias)
    assert not _convertido(entorno, "ROTO.MOV").exists()
    fallido = r.datos["fallidos"][0]
    assert fallido["archivo"] == "ROTO.MOV" and fallido["paso"] == "Convertir a fps fijos"
    assert fallido["motivo"] and "original" in fallido["consejo"]
    assert not list(entorno.proyecto.rglob("*.parte"))


def test_cancelar_no_deja_parte(tmp_path, moviles_vfr):
    entorno = _entorno(tmp_path, moviles_vfr)
    with pytest.raises(Cancelado):
        PASO_CFR.ejecutar(Ctx(cancelar_tras=1), entorno, {"activo": True})
    assert not list(entorno.proyecto.rglob("*.parte"))
    assert not _convertido(entorno).exists()


def test_original_intacto(tmp_path, moviles_vfr):
    entorno = _entorno(tmp_path, moviles_vfr, nombres=("IMG_0001.MOV", "IMG_0002.MOV"))
    antes = huella_carpeta(entorno.proyecto / "01_BRUTOS")
    PASO_CFR.ejecutar(Ctx(), entorno, {"activo": True})
    assert huella_carpeta(entorno.proyecto / "01_BRUTOS") == antes


def test_vertical_sale_derecho(tmp_path, moviles_vfr, muestras):
    entorno = _entorno(tmp_path, moviles_vfr)
    vertical = entorno.proyecto.joinpath(*CARPETA, "VERTICAL.MOV")
    shutil.copy2(muestras / "vertical.mov", vertical)
    f = ficha_desde_ffprobe(sondear(vertical, entorno.ffprobe), vertical, vertical.stat().st_mtime)
    assert f.rotacion in (90, 270) and f.alto > f.ancho
    entorno.fichas = [dataclasses.replace(f, vfr=True)]
    entorno.carpetas = {vertical: CARPETA}
    r = PASO_CFR.ejecutar(Ctx(), entorno, {"activo": True})
    assert r.hechos == 1
    datos, _ = _pistas(_convertido(entorno, "VERTICAL.MOV"))
    video = next(s for s in datos["streams"] if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (f.ancho, f.alto)
    assert not any("rotation" in d for d in video.get("side_data_list", []))
    assert r.sustituciones[vertical].rotacion == 0
    assert r.datos["girados"] == ["VERTICAL.MOV"]   # el informe avisa al vincularlos en Premiere


def test_error_del_sistema_en_un_clip_sigue(tmp_path, moviles_vfr, monkeypatch):
    """Premiere tiene abierto el destino (PermissionError al renombrar): ese clip se anota y el resto sigue."""
    import os
    entorno = _entorno(tmp_path, moviles_vfr, nombres=("IMG_0001.MOV", "IMG_0002.MOV"))
    real = os.replace

    def bloqueado(origen, destino):
        if str(destino).endswith("IMG_0001.MOV"):
            raise PermissionError(13, "El proceso no tiene acceso al archivo", str(destino))
        return real(origen, destino)

    monkeypatch.setattr(cfr.os, "replace", bloqueado)
    ctx = Ctx()
    r = PASO_CFR.ejecutar(ctx, entorno, {"activo": True})
    assert r.hechos == 1 and len(r.errores) == 1 and "IMG_0001.MOV" in r.errores[0]
    assert not list(entorno.proyecto.rglob("*.parte"))
