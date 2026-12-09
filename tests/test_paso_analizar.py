"""Paso «Analizar» de principio a fin con clips generados (Fase 7)."""

import dataclasses
import shutil
import subprocess
from datetime import datetime, timedelta

import pytest

from ayudas import Ctx, huella_carpeta
from asistente import bd, medir
from asistente.fichas import ficha_desde_ffprobe
from asistente.informe import apartado_analisis
from asistente.pasos import Entorno, ejecutar_pasos
from asistente.rutas import buscar_herramienta
from asistente.sonda import sondear

APAGADOS = {"cfr": {"activo": False}, "proxies": {"activo": False}, "sincronizar": {"activo": False},
            "beats": {"activo": False}, "transcribir": {"activo": False}}
SOLO_ANALISIS = {**APAGADOS, "analizar": {"activo": True, "nota_minima": 70}, "xml": {"activo": False}}
CON_XML = {**APAGADOS, "analizar": {"activo": True, "nota_minima": 70}, "xml": {"activo": True}}
HORA = datetime(2026, 11, 10, 10, 0, 0)


@pytest.fixture(scope="session")
def clips(tmp_path_factory):
    ffmpeg, ffprobe = buscar_herramienta("ffmpeg"), buscar_herramienta("ffprobe")
    if ffmpeg is None or ffprobe is None:
        pytest.skip("Sin ffmpeg")
    raiz = tmp_path_factory.mktemp("analisis")
    base = [str(ffmpeg), "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:duration=6",
            "-f", "lavfi", "-i", "sine=frequency=300:duration=6", "-shortest", "-c:v", "libx264",
            "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    subprocess.run(base + [str(raiz / "A001.mp4")], check=True)
    subprocess.run(base + ["-vf", "gblur=sigma=12:enable='between(t,2,4)'", str(raiz / "A002.mp4")], check=True)
    (raiz / "roto.mp4").write_bytes(b"esto no es un video" * 100)
    return raiz, ffmpeg, ffprobe


def _entorno(tmp_path, clips):
    raiz, ffmpeg, ffprobe = clips
    origen = tmp_path / "material"
    if not origen.exists():
        shutil.copytree(raiz, origen)
    proyecto = tmp_path / "proyecto"
    (proyecto / "_asistente").mkdir(parents=True, exist_ok=True)
    fichas = []
    for n, nombre in enumerate(["A001.mp4", "A002.mp4"]):
        ruta = origen / nombre
        f = ficha_desde_ffprobe(sondear(ruta, ffprobe), ruta, ruta.stat().st_mtime)
        fichas.append(dataclasses.replace(f, fecha=HORA + timedelta(minutes=n), camara="Cámara A"))
    roto = dataclasses.replace(fichas[0], ruta=origen / "roto.mp4", fecha=HORA + timedelta(minutes=5))
    fichas.append(roto)
    return Entorno(proyecto=proyecto, con=bd.abrir_bd(proyecto), ffmpeg=ffmpeg, ffprobe=ffprobe, fichas=fichas,
                   carpetas={f.ruta: ("01",) for f in fichas}, nombre="Faro", tipo="cortometraje",
                   destino_xml=tmp_path / "xml")


def test_mide_avisa_y_sigue_con_un_clip_roto(tmp_path, clips):
    entorno = _entorno(tmp_path, clips)
    antes = huella_carpeta(tmp_path / "material")
    ctx = Ctx()
    r = ejecutar_pasos(ctx, entorno, SOLO_ANALISIS)["analizar"]
    assert r.hechos == 2 and r.datos["no_medibles"] == ["roto.mp4"]
    avisos = {a["archivo"]: a["avisos"] for a in r.datos["avisos"]}
    assert not [x for x in avisos.get("A001.mp4", []) if not x.startswith("Barrido")]   # el patrón se desplaza
    assert any(t.startswith("Desenfocado") or t.startswith("Borroso") for t in avisos["A002.mp4"])
    assert r.datos["selects"] >= 2 and r.datos["nota_minima"] == 70
    assert huella_carpeta(tmp_path / "material") == antes
    assert not list((entorno.proyecto / "_asistente" / "tmp").glob("*"))
    assert any("roto.mp4" in texto for texto in ctx.incidencias)


def test_segunda_vez_no_vuelve_a_leer_los_videos(tmp_path, clips, monkeypatch):
    ejecutar_pasos(Ctx(), _entorno(tmp_path, clips), SOLO_ANALISIS)

    def prohibido(ctx, ffmpeg, ficha, tmp, al_avanzar=None):
        if ficha.ruta.name == "roto.mp4":          # lo roto se reintenta: puede que lo hayan arreglado
            raise medir.NoMedible("roto")
        raise AssertionError("ha vuelto a leer un vídeo")

    monkeypatch.setattr(medir, "medir", prohibido)
    ajustes = {**SOLO_ANALISIS, "analizar": {"activo": True, "nota_minima": 101}}
    r = ejecutar_pasos(Ctx(), _entorno(tmp_path, clips), ajustes)["analizar"]
    assert r.hechos == 0 and r.saltados == 2 and r.datos["selects"] == 0


def test_xml_con_selects_y_avisos(tmp_path, clips):
    entorno = _entorno(tmp_path, clips)
    resultados = ejecutar_pasos(Ctx(), entorno, CON_XML)
    xml = (tmp_path / "xml").glob("*preparado*Premiere*.xml")
    texto = next(xml).read_text(encoding="utf-8")
    assert "<name>02_Selects</name>" in texto and "Nota " in texto and "Aviso del análisis" in texto
    html = "".join(apartado_analisis(resultados["analizar"]))
    assert "Análisis y selects" in html and "A002.mp4" in html


def test_sin_nada_bueno_el_informe_lo_explica(tmp_path, clips):
    entorno = _entorno(tmp_path, clips)
    ajustes = {**CON_XML, "analizar": {"activo": True, "nota_minima": 101}}
    resultados = ejecutar_pasos(Ctx(), entorno, ajustes)
    assert "Ningún tramo llega a la nota mínima (101)" in "".join(apartado_analisis(resultados["analizar"]))


def test_la_cancion_no_se_avisa_como_saturada():
    from asistente.analisis import Evento
    from asistente.pasos.analizar import avisos_utiles
    evs = [Evento("saturado", 1.0, 2.0), Evento("silencio", 5.0, 10.0)]
    assert [e.tipo for e in avisos_utiles(evs, es_cancion=True, con_voz=True)] == ["silencio"]
    assert [e.tipo for e in avisos_utiles(evs, es_cancion=False, con_voz=True)] == ["saturado", "silencio"]
    # Un silencio solo es un aviso en un clip con voz (en un recurso o en la grabadora es normal)
    assert [e.tipo for e in avisos_utiles(evs, es_cancion=False, con_voz=False)] == ["saturado"]


def test_no_poder_guardar_las_medidas_no_para_el_paso(tmp_path, clips, monkeypatch):
    from asistente.analisis import Medidas

    def sin_sitio(self, ruta):
        raise OSError("disco lleno")

    monkeypatch.setattr(Medidas, "guardar", sin_sitio)
    r = ejecutar_pasos(Ctx(), _entorno(tmp_path, clips), SOLO_ANALISIS)["analizar"]
    assert r.datos["videos"] == 2


def test_restos_de_un_cierre_brusco_se_borran(tmp_path, clips):
    entorno = _entorno(tmp_path, clips)
    carpeta = entorno.proyecto / "_asistente" / "analisis"
    carpeta.mkdir(parents=True)
    (carpeta / "viejo.npz.tmp").write_bytes(b"x")
    ejecutar_pasos(Ctx(), entorno, SOLO_ANALISIS)
    assert not (carpeta / "viejo.npz.tmp").exists()


def test_informe_resume_los_avisos_repetidos():
    from asistente.pasos.base import ResultadoPaso
    avisos = [f"Barrido intencionado del 0:{s:02d} al 0:{s + 1:02d}" for s in range(0, 40, 4)]
    r = ResultadoPaso(datos={"medidos": 1, "ya_estaban": 0, "no_medibles": [], "selects": 1, "nota_minima": 70,
                             "videos": 1, "avisos": [{"archivo": "A.mp4", "avisos": avisos +
                                                      ["Desenfocado del 0:50 al 0:52"]}]})
    html = "".join(apartado_analisis(r))
    assert "Barrido intencionado: 10 veces" in html and "Desenfocado del 0:50 al 0:52" in html
    assert "0:04 al 0:05" not in html


def test_progreso_dentro_de_un_clip(tmp_path, clips):
    """Con un vídeo de 2 h la barra no puede quedarse quieta: se ve el % del clip que se está midiendo."""
    ctx = Ctx()
    ejecutar_pasos(ctx, _entorno(tmp_path, clips), SOLO_ANALISIS)
    assert any("Analizando A001.mp4" in m and "%" in m for m in ctx.textos)
