"""Visionado (Fase 8): lista de clips con notas, y hoja Excel de ida y vuelta."""

import openpyxl

from asistente import bd
from asistente.notas import info_parte, poner_nota
from asistente.visionado import escribir_hoja, filas_visionado, importar_hoja, revisar_parte, usar_parte
from test_cruce_parte import SONIDOS, VIDEOS


def _proyecto(tmp_path):
    (tmp_path / "_asistente").mkdir(parents=True, exist_ok=True)
    return bd.abrir_bd(tmp_path)


def test_filas_y_hoja_de_ida_y_vuelta(tmp_path):
    con = _proyecto(tmp_path)
    poner_nota(con, tmp_path, VIDEOS[0].ruta, "buena", "La mejor")
    filas = filas_visionado(con, tmp_path, VIDEOS + SONIDOS)
    assert [f["nombre"] for f in filas][:2] == ["C0341.MP4", "C0342.MP4"] and len(filas) == 7   # solo vídeos
    assert filas[0]["nota"] == "buena" and filas[0]["comentario"] == "La mejor" and filas[0]["de"] == "tuya"
    hoja = escribir_hoja(tmp_path / "hoja.xlsx", filas)
    libro = openpyxl.load_workbook(hoja)
    h = libro.active
    cabecera = [c.value for c in h[1]]
    col = {n: cabecera.index(n) + 1 for n in ("Clip", "Mi nota", "Comentario")}
    h.cell(3, col["Mi nota"], "MALA")
    h.cell(3, col["Comentario"], "Fuera de foco")
    h.cell(4, col["Mi nota"], "quizá")                  # no válida: se avisa
    h.append(["NOEXISTE.MP4"])
    libro.save(hoja)
    r = importar_hoja(con, tmp_path, VIDEOS + SONIDOS, hoja)
    assert r["cambiadas"] == 1 and r["desconocidos"] == ["NOEXISTE.MP4"]
    assert any("quizá" in a for a in r["avisos"])
    info = info_parte(con, tmp_path)
    assert info[VIDEOS[1].ruta].nota == "mala" and info[VIDEOS[1].ruta].comentario == "Fuera de foco"
    assert info[VIDEOS[0].ruta].nota == "buena"         # lo que no se toca en la hoja, se queda
    con.close()


def test_revisar_y_usar_el_parte(tmp_path):
    con = _proyecto(tmp_path)
    tabla = tmp_path / "parte.csv"
    tabla.write_text("escena;plano;toma;clip;sonido;valoracion\n3;24;1;C0341;MONO-080101-002;mala\n"
                     "↓;↓;2;C0342;Mono 03;BUENA\n5;1;1;C0999;;buena\n", encoding="utf-8")
    r = revisar_parte(tabla, VIDEOS + SONIDOS)
    assert r["emparejadas"][1]["clip"] == "C0342.MP4" and r["emparejadas"][1]["sonido"] == "080101-003.wav"
    assert r["ignoradas"] == 1 and not r["graves"]
    assert info_parte(con, tmp_path) == {}               # revisar no guarda nada
    u = usar_parte(con, tmp_path, tabla, VIDEOS + SONIDOS)
    assert u["guardadas"] == 2 and (tmp_path / "Documentos" / "Partes" / "parte.csv").is_file()
    assert info_parte(con, tmp_path)[VIDEOS[1].ruta].nota == "buena"
    con.close()


def test_dudosos_de_otros_clips_no_se_avisan(tmp_path):
    tabla = tmp_path / "parte.csv"
    tabla.write_text("clip;valoracion;dudoso\nC0342;buena;toma corregida\nC0999;mala;no se lee el sonido\n",
                     encoding="utf-8")
    textos = [a["texto"] for a in revisar_parte(tabla, VIDEOS + SONIDOS)["avisos"]]
    assert any("toma corregida" in t for t in textos) and not any("no se lee el sonido" in t for t in textos)
