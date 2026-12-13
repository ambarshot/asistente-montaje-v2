"""Hallazgos de la revisión independiente de la app bilingüe (cada uno con su caso)."""

import re
from pathlib import Path

import pytest

from asistente import idiomas
from asistente.idiomas import con_idioma, t, t_en

WEB = Path(__file__).parents[1] / "src" / "asistente" / "web"
SRC = Path(__file__).parents[1] / "src" / "asistente"


@pytest.fixture
def ingles(monkeypatch):
    monkeypatch.setattr(idiomas, "idioma_actual", lambda: "en")


def test_ninguna_funcion_de_la_interfaz_tapa_la_funcion_t():
    """`.filter((t) => …)` tapaba `t()` y la pantalla final de Preparar reventaba si fallaba un paso."""
    tapan = []
    for js in WEB.glob("*.js"):
        for n, linea in enumerate(js.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\(\s*t\s*[,)]\s*=>|(?<![\w.])t\s*=>|\bconst t\b|\blet t\b", linea) and js.name != "i18n.js":
                tapan.append(f"{js.name}:{n}")
    assert tapan == []


@pytest.mark.parametrize("idioma", ["es", "en"])
def test_el_aviso_de_paso_fallido_empieza_como_lo_busca_la_pantalla(idioma):
    aviso = t_en(idioma, "pasos.fallo", nombre="Transcribir", error="x")
    assert aviso.startswith(t_en(idioma, "web.preparar.paso-ha-fallado", paso="Transcribir"))
    assert aviso.startswith(t_en(idioma, "informe.paso-fallido", valor="Transcribir"))


def test_en_ingles_el_informe_no_repite_los_clips_fallidos(ingles):
    from asistente.informe import _por_revisar
    fallidos = [{"archivo": "C0001.MP4", "paso": "Proxies", "motivo": "x", "consejo": "y"}]
    incidencias = [t("comun.cita", texto="C0001.MP4") + ": ffmpeg error", "Otra cosa"]
    assert _por_revisar(incidencias, fallidos) == ["Otra cosa"]


def test_las_comillas_de_los_avisos_siguen_el_idioma():
    assert t_en("es", "comun.cita", texto="A") == "«A»"
    assert t_en("en", "comun.cita", texto="A") == "“A”"


def test_ningun_aviso_de_python_lleva_comillas_espanolas_fijas():
    fijas = []
    for py in SRC.rglob("*.py"):
        for n, linea in enumerate(py.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"f[\"'][^\"']*«\{", linea):
                fijas.append(f"{py.relative_to(SRC)}:{n}")
    assert fijas == []


@pytest.mark.parametrize("idioma", ["es", "en"])
def test_sin_camara_y_camara_desconocida_son_carpetas_distintas(idioma):
    assert t_en(idioma, "plantillas.sin-camara").casefold() != t_en(idioma, "plantillas.camara-desconocida").casefold()


def test_el_xml_sale_en_el_idioma_del_proyecto_aunque_la_app_este_en_ingles(ingles, monkeypatch):
    from asistente import crear_xml
    vistos = []

    def construir(*_a, **_k):
        vistos.append(t("carpetas.sin-fecha"))
        raise RuntimeError("basta")

    monkeypatch.setattr(crear_xml, "construir_proyecto", construir)
    with pytest.raises(RuntimeError):
        crear_xml.xml_de_fichas([], "P", Path("."), idioma_archivo="es")
    assert vistos == [t_en("es", "carpetas.sin-fecha")]
    assert t("carpetas.sin-fecha") == t_en("en", "carpetas.sin-fecha")   # fuera, vuelve al de la app


def test_con_idioma_desconocido_no_cambia_nada(ingles):
    with con_idioma(None):
        assert t("carpetas.sin-fecha") == t_en("en", "carpetas.sin-fecha")


def test_la_transcripcion_va_por_defecto_en_el_idioma_del_proyecto(tmp_path):
    from asistente import bd
    from asistente.perfiles import pasos_del_proyecto
    (tmp_path / "_asistente").mkdir()
    con = bd.abrir_bd(tmp_path)
    assert pasos_del_proyecto(con, "entrevista")["transcribir"]["idioma"] == "es"   # proyecto antiguo
    bd.poner_dato(con, "idioma_carpetas", "en")
    assert pasos_del_proyecto(con, "entrevista")["transcribir"]["idioma"] == "en"


def test_la_deteccion_automatica_dudosa_cae_en_el_idioma_dado():
    from asistente.voz import Motor

    class Modelo:
        def detect_language(self, *_a, **_k):
            return "fr", 0.3, []

    motor = Motor.__new__(Motor)
    motor.modelo = Modelo()
    assert motor.idioma_de([], defecto="en") == ("en", 0.3)


def test_los_errores_de_plantilla_nombran_la_clase_en_ingles(ingles):
    from asistente.plantillas import validar
    errores = validar({"nombre": "x", "destinos": {"documento": "../fuera"}})
    assert errores and "documento" not in " ".join(errores)


@pytest.mark.parametrize("langid, esperado", [(0x580A, "es"), (0x0403, "es"), (0x0456, "es"), (0x042D, "es"),
                                              (0x0C0A, "es"), (0x0409, "en"), (0x0809, "en"), (0x040C, "")])
def test_idioma_de_windows_por_idioma_principal(langid, esperado):
    assert idiomas._idioma_de_langid(langid) == esperado


def test_en_ingles_las_fechas_no_son_ambiguas():
    from datetime import datetime
    texto = t_en("en", "fechas.dudosa", nombre="A", fecha=datetime(2026, 4, 3, 10, 0))
    assert "2026-04-03" in texto


def test_el_instalador_propone_ingles_si_windows_no_esta_en_espanol():
    iss = (Path(__file__).parents[1] / "empaquetado" / "instalador.iss").read_text(encoding="utf-8-sig")
    idiomas_iss = re.findall(r'^Name:\s*"(\w+)"', iss.split("[Languages]")[1].split("\n[")[0], re.M)
    assert idiomas_iss[0] == "en"


def test_el_build_no_deja_cache_de_pytest():
    build = (Path(__file__).parents[1] / "scripts" / "build.ps1").read_text(encoding="utf-8-sig")
    assert "no:cacheprovider" in build


def test_la_vista_previa_usa_el_mismo_nombre_de_informes_que_el_proyecto():
    js = (WEB / "proyecto.js").read_text(encoding="utf-8")
    assert "web.proyecto.informes-propia" in js


def test_todas_las_claves_que_usa_la_interfaz_le_llegan():
    """El servidor solo manda a la pantalla las claves «web.*»: cualquier otra saldría como texto crudo."""
    catalogo = idiomas.textos("es")
    usadas = set()
    for js in WEB.glob("*.js"):
        usadas |= set(re.findall(r"\bt\(\s*\"([^\"]+)\"", js.read_text(encoding="utf-8")))
    assert usadas and {c for c in usadas if not c.startswith("web.") or c not in catalogo} == set()
