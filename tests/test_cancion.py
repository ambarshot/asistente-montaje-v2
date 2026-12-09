"""La canción del proyecto: propuesta, elección y «Añadir canción…» (copia verificada)."""

from datetime import datetime
from fractions import Fraction
from pathlib import Path

import pytest

from ayudas import Ctx, huella_carpeta
from asistente import bd, cancion
from asistente import preparar as modulo_preparar
from asistente.fichas import Ficha
from asistente.importar import _fichas_del_proyecto, importar
from asistente.plan_importacion import analizar
from asistente.plantillas import cargar_plantillas
from asistente.preparar import preparar
from asistente.proyecto import crear_proyecto
from asistente.rutas import buscar_herramienta
from asistente.trabajos import ErrorParaUsuario
from tests.sonidos import cancion as tema_sintetico
from tests.sonidos import como_camara, guardar_clip, guardar_wav

P = Path("D:/Proyecto")


def ficha(relativa, dura, tipo="audio"):
    return Ficha(P / relativa, tipo, Fraction(25) if tipo == "video" else None, int(dura * 25), Fraction(dura),
                 1920, 1080, 0, None, 2, 48000, datetime(2026, 11, 10, 10, 0, 0), "A", False, (2,))


def carpetas(*fichas):
    return {f.ruta: f.ruta.relative_to(P).parent.parts for f in fichas}


TEMA, OTRA = ficha("02_CANCION/tema.wav", 200), ficha("02_CANCION/instrumental.wav", 200)
REFERENCIA, CORTO = ficha("03_AUDIO_REFERENCIA/d1/Zoom/ZOOM0001.WAV", 300), ficha("03_AUDIO_REFERENCIA/d1/Zoom/claqueta.wav", 4)
TOMA = ficha("01_VIDEO/d1/A/T1.MP4", 200, "video")


def test_propone_la_cancion_de_la_carpeta_de_musica():
    fichas = [TEMA, REFERENCIA, TOMA]
    assert cancion.proponer(fichas, carpetas(*fichas), "evento") == TEMA.ruta      # vale para cualquier tipo
    musica = ficha("Música/tema.mp3", 200)
    assert cancion.proponer([musica, TOMA], carpetas(musica, TOMA), None) == musica.ruta


def test_sin_carpeta_de_musica_el_unico_audio_largo_solo_en_videoclip_y_reel():
    fichas = [REFERENCIA, CORTO, TOMA]
    assert cancion.proponer(fichas, carpetas(*fichas), "videoclip") == REFERENCIA.ruta
    assert cancion.proponer(fichas, carpetas(*fichas), "reel") == REFERENCIA.ruta
    assert cancion.proponer(fichas, carpetas(*fichas), "evento") is None            # ahí es la grabadora
    assert cancion.proponer([CORTO, TOMA], carpetas(CORTO, TOMA), "videoclip") is None


def test_si_hay_varias_donde_elegir_no_propone_ninguna():
    fichas = [TEMA, OTRA, TOMA]
    assert cancion.proponer(fichas, carpetas(*fichas), "videoclip") is None
    otro_largo = ficha("03_AUDIO_REFERENCIA/d1/Zoom/ZOOM0002.WAV", 300)
    fichas = [REFERENCIA, otro_largo, TOMA]
    assert cancion.proponer(fichas, carpetas(*fichas), "videoclip") is None


@pytest.fixture
def con(tmp_path):
    (tmp_path / "_asistente").mkdir()
    conexion = bd.abrir_bd(tmp_path)
    yield conexion
    conexion.close()


def test_elegir_manda_sobre_la_propuesta(con):
    fichas = [TEMA, OTRA, TOMA]
    assert cancion.elegida(con, P, fichas, carpetas(*fichas), "videoclip") is None
    cancion.elegir(con, P, OTRA.ruta)
    assert bd.leer_dato(con, "cancion") == "02_CANCION/instrumental.wav"            # relativa al proyecto
    assert cancion.elegida(con, P, fichas, carpetas(*fichas), "videoclip") == OTRA.ruta


def test_decir_que_no_hay_cancion_tambien_se_recuerda(con):
    fichas = [TEMA, TOMA]
    assert cancion.elegida(con, P, fichas, carpetas(*fichas), "videoclip") == TEMA.ruta
    cancion.elegir(con, P, None)
    assert cancion.elegida(con, P, fichas, carpetas(*fichas), "videoclip") is None


def test_resumen_trae_los_fps_del_proyecto_para_pasar_ms_a_fotogramas(con):
    fichas = [TEMA, TOMA]
    assert cancion.resumen(con, P, fichas, carpetas(*fichas), "videoclip")["fps"] == 25.0
    assert cancion.resumen(con, P, [TEMA], carpetas(TEMA), "videoclip")["fps"] is None   # sin vídeo


def test_si_la_elegida_ya_no_esta_vuelve_a_proponer(con):
    cancion.elegir(con, P, OTRA.ruta)
    assert cancion.elegida(con, P, [TEMA, TOMA], carpetas(TEMA, TOMA), "videoclip") == TEMA.ruta


# --- Con archivos de verdad ---------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def rodaje_videoclip(tmp_path_factory):
    ffmpeg = buscar_herramienta("ffmpeg")
    if ffmpeg is None:
        pytest.skip("No hay ffmpeg para generar muestras")
    raiz = tmp_path_factory.mktemp("videoclip")
    tema = tema_sintetico(100, 30)
    guardar_wav(raiz / "musica" / "Mi canción.wav", tema)
    guardar_clip(ffmpeg, raiz / "tarjeta" / "T1.mp4", como_camara(tema, 0.0, ruido=0.1))
    guardar_clip(ffmpeg, raiz / "tarjeta" / "T2.mp4", como_camara(tema, 8.0, ruido=0.1, segundos=12))
    return raiz


def _proyecto(tmp_path, rodaje):
    proyecto = crear_proyecto(tmp_path / "proyectos", "Clip", "videoclip", cargar_plantillas()["videoclip"])
    plan = analizar(Ctx(), proyecto, [rodaje / "tarjeta"], "copiar", None)
    importar(Ctx(), proyecto, plan["importacion"])
    return proyecto


def test_anadir_cancion_copia_y_no_toca_el_original(tmp_path, rodaje_videoclip):
    proyecto = _proyecto(tmp_path, rodaje_videoclip)
    original = rodaje_videoclip / "musica" / "Mi canción.wav"
    antes = huella_carpeta(rodaje_videoclip)
    conexion = bd.abrir_bd(proyecto)
    try:
        destino = cancion.anadir(Ctx(), conexion, proyecto, original, buscar_herramienta("ffprobe"))
        assert destino == proyecto / "02_CANCION" / "Mi canción.wav"
        assert destino.read_bytes() == original.read_bytes()
        assert huella_carpeta(rodaje_videoclip) == antes
        fichas, carpetas_ = _fichas_del_proyecto(conexion, proyecto)
        assert carpetas_[destino] == ("02_CANCION",)                                 # ya es material del proyecto
        assert cancion.elegida(conexion, proyecto, fichas, carpetas_, "videoclip") == destino
        # Añadir la misma otra vez no duplica nada.
        assert cancion.anadir(Ctx(), conexion, proyecto, original, buscar_herramienta("ffprobe")) == destino
        assert len([f for f in _fichas_del_proyecto(conexion, proyecto)[0] if f.tipo == "audio"]) == 1
        assert sorted(p.name for p in (proyecto / "02_CANCION").iterdir()) == ["Mi canción.wav"]
    finally:
        conexion.close()


def test_anadir_algo_que_no_es_sonido_lo_dice(tmp_path, rodaje_videoclip):
    proyecto = _proyecto(tmp_path, rodaje_videoclip)
    conexion = bd.abrir_bd(proyecto)
    try:
        with pytest.raises(ErrorParaUsuario) as error:
            cancion.anadir(Ctx(), conexion, proyecto, rodaje_videoclip / "tarjeta" / "T1.mp4",
                           buscar_herramienta("ffprobe"))
        assert "no es de sonido" in error.value.mensaje
        texto = tmp_path / "notas.wav"
        texto.write_text("esto no es un wav", encoding="utf-8")
        with pytest.raises(ErrorParaUsuario):
            cancion.anadir(Ctx(), conexion, proyecto, texto, buscar_herramienta("ffprobe"))
        assert not list((proyecto / "02_CANCION").iterdir())
    finally:
        conexion.close()


def test_preparar_un_videoclip_con_la_cancion_anadida(tmp_path, rodaje_videoclip, monkeypatch):
    monkeypatch.setattr(modulo_preparar, "detectar", lambda ffmpeg: {})
    proyecto = _proyecto(tmp_path, rodaje_videoclip)
    conexion = bd.abrir_bd(proyecto)
    try:
        cancion.anadir(Ctx(), conexion, proyecto, rodaje_videoclip / "musica" / "Mi canción.wav",
                       buscar_herramienta("ffprobe"))
    finally:
        conexion.close()
    ctx = Ctx()
    r = preparar(ctx, proyecto, {"proxies": {"activo": False}})
    assert r["sincronizar"]["secuencia"] == "01_Videoclip — Mi canción"
    assert sorted(c["archivo"] for c in r["sincronizar"]["colocados"]) == ["T1.mp4", "T2.mp4"]
    assert abs(r["beats"]["bpm"] - 100) <= 1
    assert "preparado" in Path(r["xml"]).name
    assert "01_Videoclip — Mi canción" in Path(r["xml"]).read_text(encoding="utf-8")
    assert "Sincronía y beats" in Path(r["informe_html"]).read_text(encoding="utf-8")
