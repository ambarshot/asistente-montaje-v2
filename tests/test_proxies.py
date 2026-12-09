import dataclasses
import shutil
import subprocess
from fractions import Fraction

import pytest

from asistente import bd
from asistente.fichas import ficha_desde_ffprobe
from asistente.pasos import Entorno
from asistente.pasos import proxies
from asistente.pasos.proxies import PASO_PROXIES, argumentos_proxy, es_pesado, tamano_proxy
from asistente.procesos import FfmpegFallido
from asistente.rutas import buscar_herramienta
from asistente.sonda import sondear
from asistente.trabajos import ErrorParaUsuario

from ayudas import Ctx, huella_carpeta
from test_montaje import ficha

CARPETA = ("01_BRUTOS", "2026-11-10", "Sony ILME-FX3")
TODOS = {"activo": True, "solo_pesados": False}


@pytest.fixture(autouse=True)
def solo_cpu(monkeypatch):
    monkeypatch.setenv("ASISTENTE_SIN_GPU", "1")


@pytest.fixture(scope="session")
def por_fps(tmp_path_factory):
    """Un clip corto por cada fps de la tabla, con timecode."""
    ffmpeg = buscar_herramienta("ffmpeg")
    if ffmpeg is None:
        pytest.skip("No hay ffmpeg")
    raiz = tmp_path_factory.mktemp("por_fps")
    for nombre, fps, tc in (("f25.mp4", "25", "01:00:00:00"), ("f2997.mov", "30000/1001", "00:59:59;00"),
                            ("f50.mp4", "50", "02:00:00:00"), ("f23976.mov", "24000/1001", "03:00:00:00")):
        subprocess.run([str(ffmpeg), "-v", "error", "-f", "lavfi", "-i", f"testsrc=size=320x180:rate={fps}:duration=1",
                        "-f", "lavfi", "-i", "sine=duration=1:sample_rate=48000", "-c:v", "libx264", "-preset",
                        "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-timecode", tc, str(raiz / nombre)],
                       check=True)
    return raiz


def _entorno(tmp_path, origen, nombres):
    proyecto = tmp_path / "Boda"
    (proyecto / "_asistente").mkdir(parents=True)
    carpeta = proyecto.joinpath(*CARPETA)
    carpeta.mkdir(parents=True)
    ffprobe = buscar_herramienta("ffprobe")
    fichas = []
    for nombre in nombres:
        ruta = carpeta / nombre
        shutil.copy2(origen / nombre, ruta)
        fichas.append(ficha_desde_ffprobe(sondear(ruta, ffprobe), ruta, ruta.stat().st_mtime))
    return Entorno(proyecto=proyecto, con=bd.abrir_bd(proyecto), ffmpeg=buscar_herramienta("ffmpeg"),
                   ffprobe=ffprobe, fichas=fichas, carpetas={f.ruta: CARPETA for f in fichas}, nombre="Boda")


def _proxy(entorno, nombre):
    return entorno.proyecto.joinpath("Proxies", *CARPETA, nombre.rsplit(".", 1)[0] + "_Proxy.mov")


def _video(datos):
    return next(s for s in datos["streams"] if s["codec_type"] == "video")


def _tc(datos):
    for s in [datos.get("format", {}), *datos["streams"]]:
        if s.get("tags", {}).get("timecode"):
            return s["tags"]["timecode"]
    return None


def _canales(datos):
    return [s.get("channels") for s in datos["streams"] if s["codec_type"] == "audio" and s["codec_name"] != "apac"]


@pytest.mark.parametrize("ancho, alto, esperado", [
    (3840, 2160, (1280, 720)), (4096, 2160, (1024, 540)), (1920, 1080, (1280, 720)),
    (1080, 1920, (720, 1280)), (1440, 1080, (1280, 960)), (320, 180, (320, 180)), (720, 576, (720, 576)),
])
def test_proxy_misma_relacion_de_aspecto(ancho, alto, esperado):
    w, h = tamano_proxy(ancho, alto)
    assert (w, h) == esperado
    assert Fraction(w, h) == Fraction(ancho, alto)
    assert w % 2 == 0 and h % 2 == 0 and max(w, h) <= 1280


def _datos(ancho=1920, alto=1080, codec="h264", pix_fmt="yuv420p", audios=(("aac", 2),)):
    streams = [{"index": 0, "codec_type": "video", "codec_name": codec, "pix_fmt": pix_fmt, "width": ancho,
                "height": alto}]
    streams += [{"index": n, "codec_type": "audio", "codec_name": c, "channels": ch}
                for n, (c, ch) in enumerate(audios, start=1)]
    return {"streams": streams, "format": {}}


@pytest.mark.parametrize("datos, pesado", [
    (_datos(3840, 2160), True), (_datos(codec="hevc"), True), (_datos(pix_fmt="yuv420p10le"), True),
    (_datos(), False), (_datos(1080, 1920), False),
])
def test_es_pesado(datos, pesado):
    assert es_pesado(datos) is pesado


def test_proxy_sin_pista_apac():
    f = ficha("IMG_0001.MOV", "2026-11-10 10:00")
    parte = f.ruta.with_suffix(".mov.parte")
    args = argumentos_proxy(f, _datos(audios=(("aac", 2), ("apac", 4))), parte, "libx264")
    texto = " ".join(args)
    assert "-map 0:1" in texto and "-map 0:2" not in texto
    assert "-c:a pcm_s16le" in texto and "-noautorotate" in texto and "-fps_mode passthrough" in texto
    assert args[-1] == str(parte)


def test_proxy_coincide_con_el_original(tmp_path, muestras):
    entorno = _entorno(tmp_path, muestras, ["h25.mp4"])
    r = PASO_PROXIES.ejecutar(Ctx(), entorno, TODOS)
    assert (r.hechos, r.errores) == (1, [])
    original, proxy = sondear(entorno.fichas[0].ruta, entorno.ffprobe), sondear(_proxy(entorno, "h25.mp4"),
                                                                               entorno.ffprobe)
    assert _video(proxy)["nb_frames"] == _video(original)["nb_frames"]
    assert _tc(proxy) == _tc(original) == "01:00:00:00"
    assert _canales(proxy) == _canales(original)
    assert _video(proxy)["codec_name"] == "h264"
    assert all(s["codec_name"] == "pcm_s16le" for s in proxy["streams"] if s["codec_type"] == "audio")
    assert not list(entorno.proyecto.rglob("*.parte"))


@pytest.mark.parametrize("nombre", ["f25.mp4", "f2997.mov", "f50.mp4", "f23976.mov"])
def test_proxy_mismos_fps(tmp_path, por_fps, nombre):
    entorno = _entorno(tmp_path, por_fps, [nombre])
    PASO_PROXIES.ejecutar(Ctx(), entorno, TODOS)
    original, proxy = sondear(entorno.fichas[0].ruta, entorno.ffprobe), sondear(_proxy(entorno, nombre),
                                                                               entorno.ffprobe)
    assert _video(proxy)["r_frame_rate"] == _video(original)["r_frame_rate"]
    assert _video(proxy)["nb_frames"] == _video(original)["nb_frames"]
    assert _tc(proxy) == _tc(original)


def test_proxy_mismas_pistas_de_audio(tmp_path, muestras):
    entorno = _entorno(tmp_path, muestras, ["vertical.mov"])
    PASO_PROXIES.ejecutar(Ctx(), entorno, TODOS)
    proxy = sondear(_proxy(entorno, "vertical.mov"), entorno.ffprobe)
    assert _canales(proxy) == _canales(sondear(entorno.fichas[0].ruta, entorno.ffprobe)) == [2, 4]


def test_vertical_conserva_orientacion(tmp_path, muestras):
    entorno = _entorno(tmp_path, muestras, ["vertical.mov"])
    PASO_PROXIES.ejecutar(Ctx(), entorno, TODOS)
    original, proxy = sondear(entorno.fichas[0].ruta, entorno.ffprobe), sondear(_proxy(entorno, "vertical.mov"),
                                                                               entorno.ffprobe)
    v_o, v_p = _video(original), _video(proxy)
    assert Fraction(v_p["width"], v_p["height"]) == Fraction(v_o["width"], v_o["height"])
    rotacion = ficha_desde_ffprobe(proxy, entorno.fichas[0].ruta, 0).rotacion
    assert rotacion == entorno.fichas[0].rotacion != 0


def test_solo_pesados(tmp_path, muestras):
    entorno = _entorno(tmp_path, muestras, ["h25.mp4"])
    r = PASO_PROXIES.ejecutar(Ctx(), entorno, {"activo": True, "solo_pesados": True})
    assert (r.hechos, r.saltados) == (0, 0)
    assert not (entorno.proyecto / "Proxies").exists()


def test_usa_el_convertido_si_existe(tmp_path, muestras):
    entorno = _entorno(tmp_path, muestras, ["h25.mp4"])
    original = entorno.fichas[0]
    convertido = entorno.proyecto.joinpath("Convertidos", *CARPETA, "h25.mp4")
    convertido.parent.mkdir(parents=True)
    shutil.copy2(original.ruta, convertido)
    entorno.fichas = [dataclasses.replace(original, ruta=convertido)]
    entorno.carpetas[convertido] = CARPETA
    PASO_PROXIES.ejecutar(Ctx(), entorno, TODOS)
    fila = entorno.con.execute("SELECT origen, salida FROM derivados WHERE paso = 'proxy'").fetchone()
    assert tuple(fila) == ("Convertidos/01_BRUTOS/2026-11-10/Sony ILME-FX3/h25.mp4",
                           "Proxies/01_BRUTOS/2026-11-10/Sony ILME-FX3/h25_Proxy.mov")


def test_segunda_vez_lo_salta(tmp_path, muestras):
    entorno = _entorno(tmp_path, muestras, ["h25.mp4"])
    PASO_PROXIES.ejecutar(Ctx(), entorno, TODOS)
    r = PASO_PROXIES.ejecutar(Ctx(), entorno, TODOS)
    assert (r.hechos, r.saltados) == (0, 1)


def test_disco_lleno_para_sin_restos(tmp_path, muestras, monkeypatch):
    entorno = _entorno(tmp_path, muestras, ["h25.mp4", "n2997.mov"])
    hecho = _proxy(entorno, "h25.mp4")
    real = proxies.ejecutar_ffmpeg

    def lleno(ctx, argumentos, duracion, **kw):
        if "n2997" in " ".join(argumentos):
            parte = argumentos[-1]
            open(parte, "wb").write(b"a medias")
            raise FfmpegFallido("ffmpeg no ha podido procesar este archivo.",
                                f"Error writing trailer of {parte}: No space left on device")
        return real(ctx, argumentos, duracion, **kw)

    monkeypatch.setattr(proxies, "ejecutar_ffmpeg", lleno)
    antes = huella_carpeta(entorno.proyecto / "01_BRUTOS")
    with pytest.raises(ErrorParaUsuario) as error:
        PASO_PROXIES.ejecutar(Ctx(), entorno, TODOS)
    assert error.value.mensaje.startswith("No queda espacio en")
    assert not list(entorno.proyecto.rglob("*.parte"))
    assert hecho.exists()
    assert entorno.con.execute("SELECT COUNT(*) FROM derivados WHERE estado = 'hecho'").fetchone()[0] == 1
    assert huella_carpeta(entorno.proyecto / "01_BRUTOS") == antes


def test_clip_danado_incidencia_y_sigue(tmp_path, muestras):
    entorno = _entorno(tmp_path, muestras, ["h25.mp4"])
    roto = entorno.proyecto.joinpath(*CARPETA, "ROTO.MP4")
    roto.write_bytes(b"\0" * 5000)
    entorno.fichas.insert(0, dataclasses.replace(entorno.fichas[0], ruta=roto))
    ctx = Ctx()
    r = PASO_PROXIES.ejecutar(ctx, entorno, TODOS)
    assert r.hechos == 1 and len(r.errores) == 1 and "ROTO.MP4" in ctx.incidencias[0]
    fallido = r.datos["fallidos"][0]
    assert fallido["archivo"] == "ROTO.MP4" and fallido["paso"] == "Proxies" and "sin proxy" in fallido["consejo"]


def test_mismo_nombre_en_el_bin_no_se_pisan(tmp_path, muestras):
    """«X.MP4» y «X.MOV» (o dos C0001 de tarjetas usadas donde están) en el mismo bin."""
    entorno = _entorno(tmp_path, muestras, ["h25.mp4"])
    otro = entorno.proyecto.joinpath(*CARPETA, "h25.mov")
    shutil.copy2(muestras / "n2997.mov", otro)
    entorno.fichas.append(ficha_desde_ffprobe(sondear(otro, entorno.ffprobe), otro, otro.stat().st_mtime))
    entorno.carpetas[otro] = CARPETA
    ctx = Ctx()
    r = PASO_PROXIES.ejecutar(ctx, entorno, TODOS)
    assert (r.hechos, r.errores) == (2, [])
    hechos = sorted(p.name for p in entorno.proyecto.joinpath("Proxies", *CARPETA).iterdir())
    assert hechos == ["h25_Proxy (2).mov", "h25_Proxy.mov"]
    assert any("h25_Proxy (2).mov" in i and "a mano" in i for i in ctx.incidencias)
    r = PASO_PROXIES.ejecutar(Ctx(), entorno, TODOS)
    assert (r.hechos, r.saltados) == (0, 2)


def test_error_del_sistema_en_un_clip_sigue(tmp_path, muestras, monkeypatch):
    entorno = _entorno(tmp_path, muestras, ["h25.mp4", "n2997.mov"])
    real = proxies.argumentos_proxy

    def raro(ficha, datos, salida, codificador):
        if ficha.ruta.name == "h25.mp4":
            raise TypeError("unsupported operand type(s) for *: 'NoneType' and 'int'")
        return real(ficha, datos, salida, codificador)

    monkeypatch.setattr(proxies, "argumentos_proxy", raro)
    r = PASO_PROXIES.ejecutar(Ctx(), entorno, TODOS)
    assert r.hechos == 1 and len(r.errores) == 1 and "h25.mp4" in r.errores[0]
    assert not list(entorno.proyecto.rglob("*.parte"))


def test_un_proxy_normal_no_avisa(tmp_path, muestras):
    """Con el sufijo «_Proxy» el nombre ya no es el del clip: eso no es «otro clip se llama igual»."""
    entorno = _entorno(tmp_path, muestras, ["h25.mp4"])
    ctx = Ctx()
    assert PASO_PROXIES.ejecutar(ctx, entorno, TODOS).hechos == 1
    assert _proxy(entorno, "h25.mp4").is_file()
    assert not any("a mano" in i for i in ctx.incidencias)
