"""Parte de script (Fase 8): leer la tabla que devuelve la IA del montador, normalizarla y validarla."""

import openpyxl

from asistente.parte import COLUMNAS, leer_tabla, normalizar_valoracion, validar
from asistente.plantilla_parte import PROMPT, plantilla_csv, plantilla_xlsx


def _csv(tmp_path, texto, nombre="parte.csv", bom=False):
    ruta = tmp_path / nombre
    ruta.write_text(("﻿" if bom else "") + texto, encoding="utf-8")
    return ruta


def test_formato_exacto_con_punto_y_coma():
    assert COLUMNAS == ["jornada", "fecha", "escena", "plano", "toma", "camara", "clip", "sonido", "tc",
                        "valoracion", "imagen", "audio", "notas", "dudoso"]


def test_cabeceras_sinonimas_comas_y_bom(tmp_path):
    ruta = _csv(tmp_path, "Escena,Pl,T,Archivo,WAV,Valoración,Notas\n3,24,1,C0341,MONO-080101-002,MALA,ruido\n",
                bom=True)
    f = leer_tabla(ruta)[0]
    assert (f.escena, f.plano, f.toma, f.clip, f.sonido, f.valoracion, f.notas) == \
        ("3", "24", "1", "C0341", "MONO-080101-002", "mala", "ruido")
    assert f.numero == 2


def test_lo_mismo_que_arriba_solo_donde_toca(tmp_path):
    ruta = _csv(tmp_path, "escena;plano;toma;camara;clip;valoracion\n"
                          "3;24;1;A;C0341;✓\n"
                          "↓;'';2;〃;C0342;↓\n"
                          "—;-;3;id.;;\n"
                          "\n")
    filas = leer_tabla(ruta)
    assert len(filas) == 3                                     # la vacía no cuenta
    assert [(f.escena, f.plano, f.camara) for f in filas] == [("3", "24", "A")] * 3
    assert filas[1].valoracion == ""                           # la valoración nunca se copia
    assert filas[2].clip == ""


def test_valoraciones_de_muchas_formas():
    assert [normalizar_valoracion(x) for x in ["BUENA", "ok", "✓", "✔", "Sí", "MALA", "✗", "x", "NG", "?",
                                               "dudosa", "", "  "]] == \
        ["buena"] * 5 + ["mala"] * 4 + ["dudosa"] * 2 + [""] * 2


def test_video_bien_audio_mal(tmp_path):
    ruta = _csv(tmp_path, "clip;valoracion;notas\nC0341;;vídeo ✓ audio ✗\n")
    f = leer_tabla(ruta)[0]
    assert (f.imagen, f.audio, f.valoracion) == ("buena", "mala", "mala")


def test_xlsx(tmp_path):
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.append(["escena", "plano", "toma", "clip", "valoracion"])
    hoja.append([3, 25, 4, "C0346", "BUENA"])
    libro.save(tmp_path / "p.xlsx")
    f = leer_tabla(tmp_path / "p.xlsx")[0]
    assert (f.escena, f.plano, f.toma, f.clip, f.valoracion) == ("3", "25", "4", "C0346", "buena")


def test_validar_avisa_de_dudosos_huecos_y_repetidas(tmp_path):
    ruta = _csv(tmp_path, "escena;plano;toma;clip;tc;valoracion;dudoso\n"
                          "3;24;1;C0341;;mala;\n"
                          "3;24;1;C0342;;buena;la toma puede ser 2\n"
                          "3;25;1;;;buena;\n")
    avisos = validar(leer_tabla(ruta))
    textos = [(a.fila, a.grave, a.texto) for a in avisos]
    assert any(f == 3 and not g and "puede ser 2" in t for f, g, t in textos)
    assert any(f == 3 and "repetida" in t for f, g, t in textos)
    assert any(f == 4 and g and "ni clip ni timecode" in t for f, g, t in textos)


def test_tabla_sin_columnas_reconocibles(tmp_path):
    avisos = validar(leer_tabla(_csv(tmp_path, "foo;bar\n1;2\n")))
    assert avisos and avisos[0].grave and "columna" in avisos[0].texto


def test_plantillas_y_prompt(tmp_path):
    plantilla_csv(tmp_path / "p.csv")
    assert (tmp_path / "p.csv").read_text(encoding="utf-8-sig").splitlines()[0] == ";".join(COLUMNAS)
    plantilla_xlsx(tmp_path / "p.xlsx")
    assert [c.value for c in openpyxl.load_workbook(tmp_path / "p.xlsx").active[1]] == COLUMNAS
    assert leer_tabla(tmp_path / "p.csv") and leer_tabla(tmp_path / "p.xlsx")
    for palabra in [";".join(COLUMNAS), "dudoso", "No inventes", "jornada", "↓"]:
        assert palabra in PROMPT


# --- Revisión independiente de la Fase 8: tablas como las que devuelve una IA o Excel ---
import openpyxl  # noqa: E402
from pathlib import Path  # noqa: E402
from asistente.cruce_parte import cruzar  # noqa: E402
from test_cruce_parte import SONIDOS, VIDEOS, ficha  # noqa: E402


def test_csv_excel_espanol_cp1252(tmp_path):
    p = tmp_path / "parte.csv"
    p.write_bytes("Escena;Plano;Toma;Cámara;Clip;Valoración\n3;24;1;A;C0341;buena\n".encode("cp1252"))
    f = leer_tabla(p)[0]
    assert f.valoracion == "buena" and f.camara == "A"


def test_cabecera_n_clip(tmp_path):
    p = tmp_path / "parte.csv"
    p.write_text("Escena;Nº plano;Nº toma;Nº clip;Valoración\n3;24;1;C0341;buena\n", encoding="utf-8")
    f = leer_tabla(p)[0]
    assert f.clip == "C0341" and f.plano == "24"


def test_titulo_antes_de_cabecera_xlsx(tmp_path):
    p = tmp_path / "parte.xlsx"
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["Parte de script - Faro"]); ws.append([])
    ws.append(["escena", "plano", "toma", "clip", "valoracion"]); ws.append([3, 24, 1, "C0341", "buena"])
    wb.save(p)
    filas = leer_tabla(p)
    assert filas and filas[0].clip == "C0341"


def test_fence_markdown(tmp_path):
    p = tmp_path / "parte.csv"
    p.write_text("```csv\nescena;plano;toma;clip;valoracion\n3;24;1;C0341;buena\n```\n", encoding="utf-8")
    filas = leer_tabla(p)
    assert filas and filas[0].clip == "C0341"


def test_celdas_combinadas_xlsx(tmp_path):
    p = tmp_path / "parte.xlsx"
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["escena", "plano", "toma", "clip", "valoracion"])
    ws.append([3, 24, 1, "C0341", "mala"]); ws.append([None, None, 2, "C0342", "buena"])
    ws.merge_cells("A2:A3"); ws.merge_cells("B2:B3")
    wb.save(p)
    filas = leer_tabla(p)
    assert filas[1].escena == "3" and filas[1].plano == "24"


def test_columna_audio_con_nombre_de_archivo(tmp_path):
    p = tmp_path / "parte.csv"
    p.write_text("Escena;Plano;Toma;Video;Audio;Valoración\n3;24;1;C0341;MONO-080101-002;buena\n", encoding="utf-8")
    f = leer_tabla(p)[0]
    assert f.sonido


def test_numeros_csv_24_0(tmp_path):
    p = tmp_path / "parte.csv"
    p.write_text("escena;plano;toma;clip;valoracion\n3.0;24.0;1.0;C0341;buena\n", encoding="utf-8")
    f = leer_tabla(p)[0]
    assert f.plano == "24"


def test_fecha_y_tc_excel(tmp_path):
    import datetime
    p = tmp_path / "parte.xlsx"
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["fecha", "escena", "plano", "toma", "tc", "valoracion"])
    ws.append([datetime.datetime(2026, 4, 22), 3, 24, 1, datetime.time(10, 3, 0), "buena"])
    wb.save(p)
    f = leer_tabla(p)[0]
    c = cruzar([f], VIDEOS + SONIDOS)
    assert c.emparejadas


def test_tc_de_otra_jornada_casa(tmp_path):
    from asistente.parte import Fila
    # fila de otra jornada (otro día) con tc de hora del día que cae dentro de C0343 de este proyecto
    f = Fila(numero=2, jornada="2", fecha="23/04/2026", escena="9", plano="1", toma="1", tc="10:03:10:00", valoracion="buena")
    c = cruzar([f], VIDEOS + SONIDOS)
    assert not c.emparejadas


def test_dos_camaras_mismo_nombre():
    from asistente.parte import Fila
    from dataclasses import replace
    a = ficha("C0001.MP4"); b = replace(ficha("C0001.MP4"), ruta=Path("C:/corto/CamB/C0001.MP4"), camara="B")
    f = Fila(numero=2, camara="B", clip="C0001", escena="1", plano="1", toma="1", valoracion="buena")
    c = cruzar([f], [a, b])
    assert c.emparejadas[0].video.ruta == b.ruta


def test_sonido_de_otro_dia_casa_por_ultimo_numero():
    from asistente.parte import Fila
    f = Fila(numero=2, clip="C0341", sonido="MONO-080102-002", valoracion="buena")
    c = cruzar([f], VIDEOS + SONIDOS)
    assert c.emparejadas[0].sonido is None


# --- Punto 7 (1.0.1): la IA devuelve texto en vez de Excel → se pega en un cuadro ---

TABLA_MARKDOWN = """Aquí tienes la tabla:

| jornada | fecha | escena | plano | toma | camara | clip | sonido | tc | valoracion | imagen | audio | notas | dudoso |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 22/04/2026 | 3 | 24 | 1 | A | C0341 | 080101-002 |  | mala | buena | mala | Ruido de avión |  |
| 1 | 22/04/2026 | 3 | 24 | 2 | A | C0342 | 080101-003 |  | buena | buena | buena |  | toma 2 o 7 |
"""

TABLA_CSV = """```csv
jornada;fecha;escena;plano;toma;camara;clip;sonido;tc;valoracion;imagen;audio;notas;dudoso
1;22/04/2026;3;24;1;A;C0341;080101-002;;mala;buena;mala;Ruido de avión;
1;22/04/2026;3;24;2;A;C0342;080101-003;;buena;buena;buena;;toma 2 o 7
```"""


def _dos_filas_bien(filas):
    assert [(f.escena, f.plano, f.toma, f.clip, f.sonido, f.valoracion) for f in filas] == [
        ("3", "24", "1", "C0341", "080101-002", "mala"), ("3", "24", "2", "C0342", "080101-003", "buena")]
    assert (filas[0].imagen, filas[0].audio, filas[0].notas) == ("buena", "mala", "Ruido de avión")
    assert filas[1].dudoso == "toma 2 o 7"
    assert any("toma 2 o 7" in a.texto for a in validar(filas))


def test_pegar_tabla_markdown(tmp_path):
    from asistente.parte import guardar_texto_pegado
    ruta = guardar_texto_pegado(TABLA_MARKDOWN, tmp_path)
    assert ruta.parent == tmp_path and ruta.suffix == ".csv"
    _dos_filas_bien(leer_tabla(ruta))


def test_pegar_tabla_csv_en_bloque(tmp_path):
    from asistente.parte import guardar_texto_pegado
    _dos_filas_bien(leer_tabla(guardar_texto_pegado(TABLA_CSV, tmp_path)))


def test_pegar_nunca_pisa_y_texto_vacio(tmp_path):
    import pytest
    from asistente.parte import TablaIlegible, guardar_texto_pegado
    a, b = guardar_texto_pegado(TABLA_CSV, tmp_path), guardar_texto_pegado(TABLA_CSV, tmp_path)
    assert a != b and a.exists() and b.exists()
    with pytest.raises(TablaIlegible):
        guardar_texto_pegado("   \n", tmp_path)


def test_prompt_pide_archivo_xlsx_o_csv_en_bloque():
    texto = PROMPT.lower()
    assert ".xlsx" in texto and "descargable" in texto and "hoja" in texto and "«parte»" in texto
    assert "sin código" in texto or "no escribas código" in texto
    assert "si no puedes crear archivos" in texto and "punto y coma" in texto and "único bloque" in texto
    assert ";".join(COLUMNAS) in PROMPT


def test_texto_de_la_ia_despues_de_la_tabla_no_es_una_fila(tmp_path):
    from asistente.parte import guardar_texto_pegado
    csv_suelto = TABLA_CSV.replace("```csv\n", "").replace("```", "") + "\nSi necesitas algo más, dímelo.\n"
    _dos_filas_bien(leer_tabla(guardar_texto_pegado(csv_suelto, tmp_path)))
    con_bloque = "Aquí tienes:\n" + TABLA_CSV + "\nSi necesitas algo más, dímelo.\n"
    _dos_filas_bien(leer_tabla(guardar_texto_pegado(con_bloque, tmp_path)))
    md = TABLA_MARKDOWN + "\nEspero que te sirva.\n"
    _dos_filas_bien(leer_tabla(guardar_texto_pegado(md, tmp_path)))
