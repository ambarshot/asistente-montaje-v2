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
