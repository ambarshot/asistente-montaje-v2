"""Pasos «Sincronizar por sonido» y «Beats» de principio a fin, con clips pequeños de sonido sintético."""

import dataclasses
import os
import shutil
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from ayudas import Ctx, huella_carpeta
from asistente import bd
from asistente.fichas import ficha_desde_ffprobe
from asistente.informe import escribir_informe_preparacion
from asistente.pasos import Entorno, ResultadoPaso, ejecutar_pasos
from asistente.pasos import beats as paso_beats
from asistente.pasos import sincronizar as paso_sincronizar
from asistente.rutas import buscar_herramienta
from asistente.sonda import sondear
from asistente.trabajos import Cancelado
from tests.sonidos import cancion, como_camara, escena, guardar_clip, guardar_wav

HORA = datetime(2026, 11, 10, 21, 0, 0)
SONIDO = {"cfr": {"activo": False}, "proxies": {"activo": False}, "sincronizar": {"activo": True, "compactar": False},
          "beats": {"activo": True, "cada": 1, "tempo": "normal", "desplazar_ms": 0, "primer_tiempo": 1},
          "xml": {"activo": True, "dia": False, "camara": False}}


@pytest.fixture(scope="session")
def material(tmp_path_factory):
    """Un videoclip (canción + tomas) y un evento (grabadora + dos cámaras). Devuelve carpeta y fichas."""
    ffmpeg, ffprobe = buscar_herramienta("ffmpeg"), buscar_herramienta("ffprobe")
    if ffmpeg is None or ffprobe is None:
        pytest.skip("No hay ffmpeg para generar muestras")
    raiz = tmp_path_factory.mktemp("sonido")
    tema = cancion(120, 40)
    guardar_wav(raiz / "videoclip" / "tema.wav", tema)
    guardar_clip(ffmpeg, raiz / "videoclip" / "T1.mp4", como_camara(tema, 0.0, ruido=0.1))
    guardar_clip(ffmpeg, raiz / "videoclip" / "T2.mp4", como_camara(tema, 12.48, ruido=0.1, segundos=15))
    guardar_clip(ffmpeg, raiz / "videoclip" / "T3.mp4", como_camara(tema, -2.0, ruido=0.1, segundos=12))
    guardar_clip(ffmpeg, raiz / "videoclip" / "ajeno.mp4", como_camara(escena(5, 12), 0.0))
    guardar_clip(ffmpeg, raiz / "videoclip" / "mudo.mp4", None, segundos=6)
    sala = escena(11, 60)
    guardar_wav(raiz / "evento" / "ZOOM0001.WAV", como_camara(sala, 0.0, ruido=0.02))
    guardar_clip(ffmpeg, raiz / "evento" / "A001.mp4", como_camara(sala, 5.2, ruido=0.1, segundos=30))
    guardar_clip(ffmpeg, raiz / "evento" / "B001.mp4", como_camara(sala, 20.04, ruido=0.1, segundos=25))
    fichas = {}
    for ruta in sorted(raiz.rglob("*.*")):
        ficha = ficha_desde_ffprobe(sondear(ruta, ffprobe), ruta, ruta.stat().st_mtime)
        camara = "Zoom" if ruta.suffix == ".WAV" else "Cámara B" if ruta.name.startswith("B") else "Cámara A"
        fichas[ruta.relative_to(raiz).as_posix()] = dataclasses.replace(ficha, camara=camara, fecha=HORA)
    return raiz, fichas, ffmpeg, ffprobe


def _entorno(tmp_path, material, carpeta, cancion_=None, sin=()):
    raiz, fichas, ffmpeg, ffprobe = material
    origen = tmp_path / "material"
    if not origen.exists():
        shutil.copytree(raiz / carpeta, origen)
    proyecto = tmp_path / "proyecto"
    (proyecto / "_asistente").mkdir(parents=True, exist_ok=True)
    mias = [dataclasses.replace(f, ruta=origen / Path(clave).name, fecha=HORA + timedelta(seconds=n))
            for n, (clave, f) in enumerate(fichas.items())
            if clave.startswith(carpeta + "/") and Path(clave).name not in sin]
    return Entorno(proyecto=proyecto, con=bd.abrir_bd(proyecto), ffmpeg=ffmpeg, ffprobe=ffprobe, fichas=mias,
                   carpetas={f.ruta: ("01_VIDEO",) for f in mias}, nombre="Prueba", destino_xml=tmp_path / "XML",
                   tipo="videoclip" if cancion_ else "evento", cancion=origen / cancion_ if cancion_ else None)


def _secuencias(ruta_xml):
    """nombre de secuencia → {clip: (start, in)} con solo los clips de vídeo, y sus marcadores."""
    salida = {}
    for secuencia in ET.parse(ruta_xml).getroot().iter("sequence"):
        clips = {c.findtext("name"): (int(c.findtext("start")), int(c.findtext("in")))
                 for c in secuencia.find("media").find("video").iter("clipitem")}
        salida[secuencia.findtext("name")] = (clips, [m.findtext("name") for m in secuencia.findall("marker")])
    return salida


def test_paso_videoclip_de_principio_a_fin(tmp_path, material):
    entorno = _entorno(tmp_path, material, "videoclip", "tema.wav")
    antes = huella_carpeta(tmp_path / "material")
    ctx = Ctx()
    r = ejecutar_pasos(ctx, entorno, SONIDO)
    datos = r["sincronizar"].datos
    assert datos["modo"] == "cancion" and datos["secuencia"] == "01_Videoclip — tema"
    assert sorted(c["archivo"] for c in datos["colocados"]) == ["T1.mp4", "T2.mp4", "T3.mp4"]
    assert sorted(f["archivo"] for f in datos["fuera"]) == ["ajeno.mp4", "mudo.mp4"]
    assert datos["total"] == 5 and r["sincronizar"].hechos == 3
    assert abs(r["beats"].datos["bpm"] - 120) <= 1 and r["beats"].datos["marcadores"] > 60

    secuencias = _secuencias(r["xml"].datos["xml"])
    clips, marcas = secuencias["01_Videoclip — tema"]
    assert set(clips) == {"T1.mp4", "T2.mp4", "T3.mp4"}
    assert abs(clips["T1.mp4"][0]) <= 1 and clips["T1.mp4"][1] <= 1
    assert abs(clips["T2.mp4"][0] - 312) <= 1                        # 12,48 s a 25 fps
    assert clips["T3.mp4"][0] == 0 and abs(clips["T3.mp4"][1] - 50) <= 1   # empezó 2 s antes: recortada
    assert "Compás 1" in marcas and "Beat" in marcas
    assert set(secuencias["99_Sin sincronizar"][0]) == {"ajeno.mp4"}     # el mudo no: no hay nada que colocar a oído
    assert r["xml"].datos["secuencia"] == "01_Videoclip — tema"

    assert any("mudo.mp4" in t and "no tiene sonido" in t for t in ctx.incidencias)      # Review Focus 2
    assert not any("ajeno.mp4" in t for t in ctx.incidencias)          # tiene su apartado, no se repite
    assert huella_carpeta(tmp_path / "material") == antes               # el original, intacto
    assert not list((entorno.proyecto / "_asistente" / "tmp").glob("*"))


def test_paso_evento_dos_camaras_y_grabadora(tmp_path, material):
    entorno = _entorno(tmp_path, material, "evento")
    r = ejecutar_pasos(Ctx(), entorno, SONIDO)
    datos = r["sincronizar"].datos
    assert datos["modo"] == "directo" and datos["secuencia"] == "01_Multicámara" and datos["fuera"] == []
    assert {c["archivo"]: c["contra"] for c in datos["colocados"]} == {"A001.mp4": "ZOOM0001.WAV",
                                                                      "B001.mp4": "ZOOM0001.WAV"}
    assert "aviso" in r["beats"].datos                                 # sin canción, no hay beats
    clips, _ = _secuencias(r["xml"].datos["xml"])["01_Multicámara"]
    assert abs(clips["A001.mp4"][0] - 130) <= 1 and abs(clips["B001.mp4"][0] - 501) <= 1
    assert "99_Sin sincronizar" not in _secuencias(r["xml"].datos["xml"])


def test_segunda_vez_no_vuelve_a_escuchar(tmp_path, material, monkeypatch):
    entorno = _entorno(tmp_path, material, "evento")
    primera = ejecutar_pasos(Ctx(), entorno, SONIDO)["sincronizar"].datos
    assert primera["escuchados"] == 3

    def prohibido(*a, **k):
        raise AssertionError("no tenía que volver a escuchar nada")

    monkeypatch.setattr(paso_sincronizar, "sacar_mono", prohibido)
    segunda = ejecutar_pasos(Ctx(), _entorno(tmp_path, material, "evento"), SONIDO)["sincronizar"].datos
    assert segunda["escuchados"] == 0 and segunda["reutilizados"] == 2
    assert segunda["colocados"] == primera["colocados"]


def test_clip_mudo_no_se_vuelve_a_escuchar(tmp_path, material, monkeypatch):
    entorno = _entorno(tmp_path, material, "videoclip", "tema.wav", sin=("T1.mp4", "T2.mp4", "ajeno.mp4"))
    ejecutar_pasos(Ctx(), entorno, SONIDO)
    monkeypatch.setattr(paso_sincronizar, "sacar_mono", lambda *a, **k: pytest.fail("no tenía que escuchar"))
    monkeypatch.setattr(paso_beats, "sacar_mono", lambda *a, **k: pytest.fail("no tenía que escuchar"))
    otra = _entorno(tmp_path, material, "videoclip", "tema.wav", sin=("T1.mp4", "T2.mp4", "ajeno.mp4"))
    datos = ejecutar_pasos(Ctx(), otra, SONIDO)["sincronizar"].datos
    assert [f["archivo"] for f in datos["fuera"] if f["sin_sonido"]] == ["mudo.mp4"]


def test_archivo_cambiado_se_repite(tmp_path, material):
    entorno = _entorno(tmp_path, material, "evento")
    ejecutar_pasos(Ctx(), entorno, SONIDO)
    cambiado = tmp_path / "material" / "A001.mp4"
    os.utime(cambiado, ns=(cambiado.stat().st_atime_ns, cambiado.stat().st_mtime_ns + 5_000_000_000))
    datos = ejecutar_pasos(Ctx(), _entorno(tmp_path, material, "evento"), SONIDO)["sincronizar"].datos
    assert datos["reutilizados"] == 1 and datos["escuchados"] == 2      # A001 y la grabadora otra vez; B001 no


def test_cancelar_a_mitad_sin_temporales(tmp_path, material):
    entorno = _entorno(tmp_path, material, "videoclip", "tema.wav")
    antes = huella_carpeta(tmp_path / "material")
    ctx = Ctx(cancelar_tras=6)
    with pytest.raises(Cancelado):
        ejecutar_pasos(ctx, entorno, SONIDO)
    assert not list((entorno.proyecto / "_asistente" / "tmp").glob("*"))
    assert huella_carpeta(tmp_path / "material") == antes
    assert not (tmp_path / "XML").exists()


def test_nada_que_sincronizar_se_salta_rapido(tmp_path, material, monkeypatch):
    monkeypatch.setattr(paso_sincronizar, "sacar_mono", lambda *a, **k: pytest.fail("no había nada que escuchar"))
    entorno = _entorno(tmp_path, material, "evento", sin=("ZOOM0001.WAV", "B001.mp4"))
    r = ejecutar_pasos(Ctx(), entorno, SONIDO)
    assert r["sincronizar"].saltados == 1 and "No hay nada que sincronizar" in r["sincronizar"].datos["aviso"]
    assert _secuencias(r["xml"].datos["xml"]).keys() == {"Todo el material"}


def test_beats_sin_cancion_avisa(tmp_path, material):
    entorno = _entorno(tmp_path, material, "evento")
    r = paso_beats.ejecutar(Ctx(), entorno, SONIDO["beats"])
    assert r.saltados == 1 and "No hay canción" in r.datos["aviso"] and entorno.beats == []


def test_cambiar_ajuste_de_beats_rehace_solo_el_xml(tmp_path, material, monkeypatch):
    entorno = _entorno(tmp_path, material, "videoclip", "tema.wav")
    primera = ejecutar_pasos(Ctx(), entorno, SONIDO)
    todos = _secuencias(primera["xml"].datos["xml"])["01_Videoclip — tema"][1]
    monkeypatch.setattr(paso_sincronizar, "sacar_mono", lambda *a, **k: pytest.fail("no tenía que escuchar"))
    monkeypatch.setattr(paso_beats, "sacar_mono", lambda *a, **k: pytest.fail("no tenía que escuchar"))
    ajustes = {**SONIDO, "beats": {**SONIDO["beats"], "cada": 4, "tempo": "raro", "desplazar_ms": "x"}}
    segunda = ejecutar_pasos(Ctx(), _entorno(tmp_path, material, "videoclip", "tema.wav"), ajustes)
    assert segunda["beats"].saltados == 1 and segunda["beats"].hechos == 0
    compases = _secuencias(segunda["xml"].datos["xml"])["01_Videoclip — tema"][1]
    assert "Beat" not in compases and 0 < len(compases) <= len(todos) // 4 + 1
    assert segunda["xml"].datos["xml"] == primera["xml"].datos["xml"]     # el mismo archivo, reescrito


def test_beats_van_tambien_en_el_clip_de_la_cancion(tmp_path, material):
    entorno = _entorno(tmp_path, material, "videoclip", "tema.wav")
    r = ejecutar_pasos(Ctx(), entorno, {**SONIDO, "sincronizar": {"activo": False}})
    raiz = ET.parse(r["xml"].datos["xml"]).getroot()
    (tema,) = [c for c in raiz.iter("clip") if c.findtext("name") == "tema.wav"]
    assert len(tema.findall("marker")) == r["beats"].datos["marcadores"]
    assert _secuencias(r["xml"].datos["xml"]).keys() == {"Todo el material"}     # sin sincronizar no hay «Videoclip»


def test_xml_preparado_si_hay_sincronia(tmp_path, material):
    """Aunque exista el XML «rápido» y no haya convertidos, con secuencia sincronizada se escribe el preparado."""
    entorno = _entorno(tmp_path, material, "evento")
    (tmp_path / "XML").mkdir()
    (tmp_path / "XML" / "Prueba — rápido para empezar — Premiere y DaVinci.xml").write_text("x", encoding="utf-8")
    r = ejecutar_pasos(Ctx(), entorno, SONIDO)
    assert "preparado" in Path(r["xml"].datos["xml"]).name
    solo = _entorno(tmp_path, material, "evento", sin=("ZOOM0001.WAV", "B001.mp4"))
    assert ejecutar_pasos(Ctx(), solo, SONIDO)["xml"].datos["xml"] is None      # nada nuevo: vale el rápido


def test_informe_dice_lo_que_quedo_fuera_y_donde_iria(tmp_path, material):
    entorno = _entorno(tmp_path, material, "videoclip", "tema.wav")
    resultados = ejecutar_pasos(Ctx(), entorno, SONIDO)
    entorno.con.close()
    html = escribir_informe_preparacion(entorno.proyecto, resultados, {"texto": "el procesador"}, []).read_text("utf-8")
    assert "Sincronía y beats" in html and "Colocados 3 de 5" in html
    assert "01_Videoclip — tema" in html and "Sin sincronizar: colócalos a mano" in html
    assert "ajeno.mp4" in html and "No coincide con la canción" in html
    assert "mudo.mp4" in html and "BPM" in html


def test_informe_con_candidato_dudoso(tmp_path):
    (tmp_path / "_asistente").mkdir()
    datos = {"modo": "directo", "cancion": None, "secuencia": "01_Multicámara", "grupos": 2, "total": 3,
             "colocados": [{"archivo": "B001.MP4", "contra": "ZOOM0001.WAV", "tc": "00:00:40:00", "grupo": 1,
                            "confianza": 90, "deriva": 0.5}],
             "fuera": [{"archivo": "B007.MP4", "motivo": "Suena igual en más de un sitio y no sé cuál es el bueno.",
                        "sin_sonido": False, "tc": "00:01:01:00", "contra": "ZOOM0001.WAV", "confianza": 45,
                        "otro_tc": "00:02:31:10"},
                       {"archivo": "B009.MP4", "motivo": "No coincide con ningún otro clip.", "sin_sonido": False,
                        "tc": "00:05:27:00", "contra": "A002.MP4", "confianza": 30, "otro_tc": None}]}
    html = escribir_informe_preparacion(tmp_path, {"sincronizar": ResultadoPaso(hechos=1, datos=datos)},
                                        {"texto": "el procesador"}, []).read_text("utf-8")
    assert "00:01:01:00 de «01_Multicámara», comparado con ZOOM0001.WAV" in html
    assert "Hay otro sitio casi igual de probable en 00:02:31:10" in html and "poco seguro: 45 %" in html
    assert "00:05:27:00" in html and "poco seguro: 30 %" in html           # los «sin encaje» también dicen dónde
    assert "seguro: 90 %" in html and "0,50 s por hora" in html
    assert "Multicámara → Habilitar" in html and "2 momentos distintos" in html


def test_informe_sin_colocados_no_menciona_sin_sincronizar(tmp_path):
    """Revisión de la Fase 5: si no se colocó nada no hay secuencia «Sin sincronizar»; el informe no la nombra."""
    (tmp_path / "_asistente").mkdir()
    datos = {"modo": "cancion", "cancion": "tema.wav", "secuencia": None, "grupos": 0, "total": 2, "colocados": [],
             "fuera": [{"archivo": f"T{n}.MP4", "motivo": "No coincide con la canción.", "sin_sonido": False,
                        "tc": None, "contra": None, "confianza": None, "otro_tc": None} for n in (1, 2)]}
    html = escribir_informe_preparacion(tmp_path, {"sincronizar": ResultadoPaso(datos=datos)},
                                        {"texto": "el procesador"}, []).read_text("utf-8")
    assert "Sin sincronizar»" not in html and "Secuencias › Sin sincronizar" not in html
    assert "Ninguna toma suena a la canción" in html


def test_fallo_pasajero_de_ffmpeg_no_se_guarda_como_mudo(tmp_path, material, monkeypatch):
    """Revisión de la Fase 5: si ffmpeg falla una vez (disco lento, USB), la próxima vez se vuelve a escuchar."""
    from asistente.sonido import SinSonido
    real = paso_sincronizar.sacar_mono

    def falla_con_a001(ctx, ffmpeg, ficha, tmp):
        if ficha.ruta.name == "A001.mp4":
            raise SinSonido("No he podido leer su sonido.", pasajero=True)
        return real(ctx, ffmpeg, ficha, tmp)

    monkeypatch.setattr(paso_sincronizar, "sacar_mono", falla_con_a001)
    ejecutar_pasos(Ctx(), _entorno(tmp_path, material, "evento"), SONIDO)
    monkeypatch.setattr(paso_sincronizar, "sacar_mono", real)
    datos = ejecutar_pasos(Ctx(), _entorno(tmp_path, material, "evento"), SONIDO)["sincronizar"].datos
    assert "A001.mp4" in [c["archivo"] for c in datos["colocados"]]
