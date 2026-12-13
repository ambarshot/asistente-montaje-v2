import csv

from asistente import bd, documentos, idiomas, informe, proyecto
from asistente.crear_xml import xml_de_fichas
from asistente.parte import leer_tabla
from asistente.plantilla_parte import plantilla_csv
from asistente.plantillas import cargar_plantillas
from test_montaje import ficha


def _crear(tmp_path):
    plantilla = cargar_plantillas()["dia_camara"]
    return proyecto.crear_proyecto(tmp_path, "Sample", "cortometraje", plantilla)


def test_proyecto_nuevo_y_salidas_en_ingles(tmp_path):
    idiomas.cambiar_idioma("en")
    ruta = _crear(tmp_path)
    assert {"XML", "_asistente", "Reports", "Footage", "Documents"} == {
        p.name for p in ruta.iterdir() if p.is_dir()
    }
    fichas = [ficha("SAMPLE.MP4", "2026-11-10 10:00")]
    xml, fcpxml, _ = xml_de_fichas(fichas, ruta.name, ruta / "XML")
    for archivo in (xml, fcpxml):
        assert "All media" in archivo.read_text(encoding="utf-8")
    doc, _ = documentos.escribir_transcripcion(ruta, ruta.name, [])
    assert doc.parent == ruta / "Documents"
    assert doc.read_text(encoding="utf-8-sig").startswith("TRANSCRIPT")
    html = informe.escribir_informe_preparacion(ruta, {}, {"texto": "CPU"}, [])
    assert html.parent == ruta / "Reports"
    assert 'lang="en"' in html.read_text(encoding="utf-8")
    assert "Preparation report" in html.read_text(encoding="utf-8")


def test_abrir_proyecto_es_anterior_respeta_sus_carpetas(tmp_path):
    ruta = _crear(tmp_path)
    con = bd.abrir_bd(ruta)
    try:
        with con:
            con.execute("DELETE FROM datos WHERE clave = 'idioma_carpetas'")
    finally:
        con.close()
    antes = {p.relative_to(ruta) for p in ruta.rglob("*")}
    idiomas.cambiar_idioma("en")
    assert proyecto.abrir_proyecto(ruta)["idioma_carpetas"] == "es"
    assert {p.relative_to(ruta) for p in ruta.rglob("*")} == antes
    escrito, _ = documentos.escribir_transcripcion(ruta, ruta.name, [])
    assert escrito.parent == ruta / "Documentos"
    assert not (ruta / "Documents").exists()


def test_plantilla_en_y_lectura_en_ambos_idiomas(tmp_path):
    idiomas.cambiar_idioma("en")
    ruta = plantilla_csv(tmp_path / "report.csv")
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        assert {"date", "shot", "uncertain", "image"}.issubset(next(csv.reader(archivo, delimiter=";")))
    idiomas.cambiar_idioma("es")
    filas = leer_tabla(ruta)
    assert (filas[0].plano, filas[0].imagen, filas[0].audio) == ("24", "buena", "mala")
    antiguo = tmp_path / "parte.csv"
    antiguo.write_text("clip;escena;plano;valoracion\nA;3;24;dudosa\n", encoding="utf-8")
    idiomas.cambiar_idioma("en")
    assert leer_tabla(antiguo)[0].valoracion == "dudosa"
