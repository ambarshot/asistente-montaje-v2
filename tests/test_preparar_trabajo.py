import threading
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote

import pytest

from ayudas import Ctx, huella_carpeta
from asistente import bd, preparar as modulo
from asistente.importar import importar
from asistente.perfiles import pasos_del_proyecto
from asistente.plan_importacion import analizar
from asistente.plantillas import cargar_plantillas
from asistente.preparar import codificador_previsto, preparar
from asistente.proyecto import crear_proyecto
from asistente.trabajos import ErrorParaUsuario


@pytest.fixture(autouse=True)
def solo_cpu(monkeypatch):
    monkeypatch.setenv("ASISTENTE_SIN_GPU", "1")
    monkeypatch.setattr(modulo, "detectar", lambda ffmpeg: {})


TODO = {"cfr": {"activo": True}, "proxies": {"activo": True, "solo_pesados": False},
        "xml": {"activo": True, "dia": True, "camara": True}}


def _proyecto(tmp_path, origen, tipo="cortometraje"):
    proyecto = crear_proyecto(tmp_path / "proyectos", "Corto", tipo, cargar_plantillas()["dia_camara"])
    plan = analizar(Ctx(), proyecto, [origen], "copiar", None)
    importar(Ctx(), proyecto, plan["importacion"])
    return proyecto


def _pathurls(ruta_xml):
    raiz = ET.parse(ruta_xml).getroot()
    return [Path(unquote(p.text.removeprefix("file://localhost/"))) for p in raiz.iter("pathurl")]


def test_preparar_completo_con_rodaje(tmp_path, moviles_vfr):
    proyecto = _proyecto(tmp_path, moviles_vfr)
    ctx = Ctx()
    r = preparar(ctx, proyecto, TODO)
    assert r["pasos"]["cfr"] == {"hechos": 2, "saltados": 0, "errores": []}
    assert r["pasos"]["proxies"]["hechos"] == 2
    assert r["pasos"]["xml"]["hechos"] == 1
    assert "preparado" in Path(r["xml"]).name and Path(r["fcpxml"]).exists()
    rutas = _pathurls(r["xml"])
    assert rutas and all("Convertidos" in p.parts for p in rutas if p.suffix.upper() == ".MOV")
    informe = Path(r["informe_html"]).read_text(encoding="utf-8")
    assert "Adjuntar proxies" in informe and "Vincular material" in informe and "IMG_0001.MOV" in informe
    assert "antes de adjuntar sus proxies" in informe
    assert "primero los proxies de los clips que no están en esa tabla" in informe   # si no, Premiere busca por todo el disco
    assert r["codificador"]["texto"]
    assert [(p["id"], p["estado"]) for p in ctx.detalles["pasos"]] == [
        ("cfr", "hecho"), ("proxies", "hecho"), ("sincronizar", "hecho"), ("beats", "apagado"), ("transcribir", "hecho"), ("analizar", "hecho"), ("xml", "hecho")]
    assert r["sincronizar"]["aviso"].startswith("No hay nada que sincronizar")


def test_preparar_dos_veces_no_repite(tmp_path, moviles_vfr):
    proyecto = _proyecto(tmp_path, moviles_vfr)
    preparar(Ctx(), proyecto, TODO)
    r = preparar(Ctx(), proyecto, TODO)
    assert r["pasos"]["cfr"]["hechos"] == 0 and r["pasos"]["cfr"]["saltados"] == 2
    assert r["pasos"]["proxies"]["hechos"] == 0 and r["pasos"]["proxies"]["saltados"] == 2


def test_original_intacto(tmp_path, moviles_vfr):
    proyecto = _proyecto(tmp_path, moviles_vfr)
    antes_proyecto = huella_carpeta(proyecto / "01_BRUTOS")
    antes_origen = huella_carpeta(moviles_vfr)
    preparar(Ctx(), proyecto, TODO)
    assert huella_carpeta(proyecto / "01_BRUTOS") == antes_proyecto
    assert huella_carpeta(moviles_vfr) == antes_origen


def test_guarda_lo_elegido(tmp_path, moviles_vfr):
    proyecto = _proyecto(tmp_path, moviles_vfr, tipo="reel")
    preparar(Ctx(), proyecto, {"cfr": {"activo": False}, "proxies": {"activo": False}, "xml": {"activo": False},
                               "sincronizar": {"activo": False}, "beats": {"activo": False},
                               "transcribir": {"activo": False}, "analizar": {"activo": False}})
    con = bd.abrir_bd(proyecto)
    try:
        assert not any(p["activo"] for p in pasos_del_proyecto(con, "reel").values())
    finally:
        con.close()


def test_sin_material_lo_dice(tmp_path):
    proyecto = crear_proyecto(tmp_path / "proyectos", "Vacío", "reel", cargar_plantillas()["dia_camara"])
    with pytest.raises(ErrorParaUsuario) as error:
        preparar(Ctx(), proyecto, TODO)
    assert "Importa" in error.value.mensaje


def test_dos_a_la_vez_rechaza(tmp_path, moviles_vfr, monkeypatch):
    proyecto = _proyecto(tmp_path, moviles_vfr)
    dentro, soltar = threading.Event(), threading.Event()

    def lento(ctx, entorno, pasos):
        dentro.set()
        soltar.wait(5)
        return {}

    monkeypatch.setattr(modulo, "ejecutar_pasos", lento)
    hilo = threading.Thread(target=preparar, args=(Ctx(), proyecto, TODO))
    hilo.start()
    assert dentro.wait(5)
    with pytest.raises(ErrorParaUsuario) as error:
        preparar(Ctx(), proyecto, TODO)
    assert "en marcha" in error.value.mensaje
    soltar.set()
    hilo.join(5)
    preparar(Ctx(), proyecto, TODO)   # al acabar, se puede volver a preparar


@pytest.mark.parametrize("disponibles, texto", [
    ({}, "procesador"), ({"h264_nvenc": {"8": True}, "hevc_nvenc": {"8": True, "10": True}}, "NVIDIA"),
    ({"h264_qsv": {"8": True}}, "Intel"), ({"h264_amf": {"8": True}}, "AMD"),
])
def test_codificador_previsto(disponibles, texto, monkeypatch):
    monkeypatch.delenv("ASISTENTE_SIN_GPU")
    assert texto in codificador_previsto(disponibles)["texto"]


def test_errores_con_consejo_arriba(tmp_path, moviles_vfr, monkeypatch):
    from asistente.pasos import ResultadoPaso
    proyecto = _proyecto(tmp_path, moviles_vfr)
    fallido = {"archivo": "ROTO.MOV", "paso": "Proxies", "motivo": "no se puede leer", "consejo": "Cópialo otra vez."}
    monkeypatch.setattr(modulo, "ejecutar_pasos", lambda ctx, entorno, pasos: {
        "cfr": ResultadoPaso(hechos=1), "proxies": ResultadoPaso(errores=["x"], datos={"fallidos": [fallido]})})
    r = preparar(Ctx(), proyecto, TODO)
    assert r["fallidos"] == [fallido]
    r = preparar(Ctx(), proyecto, TODO)
    informe = Path(r["informe_html"]).read_text(encoding="utf-8")
    assert informe.index("1 clip con error") < informe.index("Convertir a fps fijos")
    assert "Cópialo otra vez." in informe


def test_proyecto_movido_no_repite(tmp_path, moviles_vfr):
    """Un SSD externo que hoy es E: y mañana F:, o la carpeta movida: lo hecho sigue valiendo."""
    proyecto = _proyecto(tmp_path, moviles_vfr)
    preparar(Ctx(), proyecto, TODO)
    movido = tmp_path / "otro disco" / "Corto"
    movido.parent.mkdir()
    proyecto.rename(movido)
    r = preparar(Ctx(), movido, TODO)
    assert r["pasos"]["cfr"] == {"hechos": 0, "saltados": 2, "errores": []}
    assert r["pasos"]["proxies"]["saltados"] == 2
    assert not [p for p in movido.rglob("*(2)*") if p.suffix.lower() in (".mov", ".mp4")]
