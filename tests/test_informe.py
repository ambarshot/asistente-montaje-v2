import csv
import json

from asistente import bd
from asistente.informe import escribir_informe
from asistente.plantillas import cargar_plantillas
from asistente.proyecto import crear_proyecto


def _proyecto_con_importacion(tmp_path):
    proyecto = crear_proyecto(tmp_path, "Corto", "cortometraje", cargar_plantillas()["dia_camara"])
    resumen = {"videos": 2, "audios": 1, "fotos": 0, "documentos": 1, "revisar": 1, "repetidos": 1,
               "camaras": ["Sony ILME-FX3"], "dias": ["2026-11-10"], "bytes_a_copiar": 3000,
               "avisos": ["En la carpeta «Apple iPhone 15» hay clips de «Móvil Ana», «Móvil Juan»."],
               "espacio": [], "segundos": 75}
    con = bd.abrir_bd(proyecto)
    with con:
        imp = con.execute("INSERT INTO importaciones(creada, origenes, modo, estado, resumen) "
                          "VALUES ('2026-11-11T10:00:00', ?, 'copiar', 'terminada', ?)",
                          (json.dumps(["D:/Rodaje"]), json.dumps(resumen, ensure_ascii=False))).lastrowid
        filas = [
            ("D:/Rodaje/A/C0001.MP4", 1000, "video", "Material/2026-11-10/Sony ILME-FX3/C0001.MP4", "abc", "verificado", None, None),
            ("D:/Rodaje/B/C0001.MP4", 1000, "video", "Material/2026-11-10/Sony ILME-FX3/C0001 (2).MP4", "def", "verificado", None, None),
            ("D:/Rodaje/Copia/C0001.MP4", 1000, "video", "Material/2026-11-10/Sony ILME-FX3/C0001.MP4", "abc", "repetido", 1, None),
            ("D:/Rodaje/<b>&raro\".mov", 10, "revisar", "Revisar/Rodaje/<b>&raro\".mov", None, "error", None,
             "No he podido leerlo <script>"),
            ("D:/Rodaje/ZOOM.WAV", 500, "audio", "Material/2026-11-10/ZOOM F6/ZOOM.WAV", "123", "verificado", None, None),
        ]
        for origen, tamano, clase, destino, huella, estado, rep, inc in filas:
            con.execute("INSERT INTO archivos(importacion_id, origen, tamano, mtime_ns, clase, destino, huella, "
                        "estado, repetido_de, incidencia, tarjeta) VALUES (?,?,?,?,?,?,?,?,?,?,'t')",
                        (imp, origen, tamano, 0, clase, destino, huella, estado, rep, inc))
    con.close()
    return proyecto, imp


def test_html_y_csv_existen(tmp_path):
    proyecto, imp = _proyecto_con_importacion(tmp_path)
    html, csv_ = escribir_informe(proyecto, imp, ["Una incidencia suelta"])
    assert html.parent == csv_.parent == proyecto / "Informes"
    assert html.name.startswith(f"Importación {imp} — ") and html.suffix == ".html" and csv_.suffix == ".csv"
    texto = html.read_text(encoding="utf-8")
    assert "El material original no se ha modificado" in texto
    assert "Móvil Ana" in texto and "Una incidencia suelta" in texto and "Por día y cámara" in texto
    assert not list((proyecto / "Informes").glob("*.parte"))


def test_no_sobrescribe(tmp_path):
    proyecto, imp = _proyecto_con_importacion(tmp_path)
    primero = escribir_informe(proyecto, imp, [])
    segundo = escribir_informe(proyecto, imp, [])
    assert primero[0] != segundo[0] and primero[0].exists() and segundo[0].exists()


def test_csv_abre_en_excel(tmp_path):
    proyecto, imp = _proyecto_con_importacion(tmp_path)
    _, ruta = escribir_informe(proyecto, imp, [])
    datos = ruta.read_bytes()
    assert datos.startswith(b"\xef\xbb\xbf")
    filas = list(csv.reader(datos.decode("utf-8-sig").splitlines(), delimiter=";"))
    assert filas[0] == ["Original", "Copia", "Clase", "Tamaño (bytes)", "Huella xxh64", "Estado", "Incidencia"]
    assert len(filas) == 6
    assert filas[4][0] == "D:/Rodaje/<b>&raro\".mov"


def test_nombres_raros_escapados_en_html(tmp_path):
    proyecto, imp = _proyecto_con_importacion(tmp_path)
    html, _ = escribir_informe(proyecto, imp, ["<script>alert(1)</script>"])
    texto = html.read_text(encoding="utf-8")
    assert "<script>" not in texto and "&lt;script&gt;" in texto and "&lt;b&gt;&amp;raro" in texto


def test_cuentas_cuadran(tmp_path):
    proyecto, imp = _proyecto_con_importacion(tmp_path)
    html, _ = escribir_informe(proyecto, imp, [])
    texto = html.read_text(encoding="utf-8")
    assert "3 archivos copiados y verificados" in texto
    assert "1 repetido" in texto and "1 con errores" in texto
    assert "D:/Rodaje/Copia/C0001.MP4" in texto  # el repetido se lista con su copia buena
