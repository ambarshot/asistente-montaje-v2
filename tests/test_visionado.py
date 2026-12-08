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


def test_hoja_rellenada_no_se_pisa(tmp_path):
    """Si apuntaste notas en la hoja y aún no las has traído, volver a crearla no las borra."""
    from asistente.visionado import exportar_hoja
    con = _proyecto(tmp_path)
    primera = exportar_hoja(con, tmp_path, VIDEOS)
    assert exportar_hoja(con, tmp_path, VIDEOS) == primera                  # sin tocar: se rehace la misma
    libro = openpyxl.load_workbook(primera)
    libro.active.cell(2, 9, "buena")
    libro.save(primera)
    segunda = exportar_hoja(con, tmp_path, VIDEOS)
    assert segunda != primera and openpyxl.load_workbook(primera).active.cell(2, 9).value == "buena"
    assert exportar_hoja(con, tmp_path, VIDEOS) == segunda                  # y no una tercera cada vez
    con.close()


def test_archivos_rotos_dan_un_mensaje_claro(tmp_path):
    import pytest
    from asistente.trabajos import ErrorParaUsuario
    con = _proyecto(tmp_path)
    roto = tmp_path / "parte.xlsx"
    roto.write_bytes(b"esto no es un zip")
    with pytest.raises(ErrorParaUsuario, match="no es un Excel válido"):
        revisar_parte(roto, VIDEOS)
    with pytest.raises(ErrorParaUsuario, match="no es un Excel válido"):
        importar_hoja(con, tmp_path, VIDEOS, roto)
    con.close()


def test_texto_unicode_de_excel(tmp_path):
    p = tmp_path / "parte.txt"
    p.write_text("escena\tplano\ttoma\tclip\tvaloracion\n3\t24\t1\tC0341\tbuena\n", encoding="utf-16")
    assert revisar_parte(p, VIDEOS)["emparejadas"]


def test_borrar_tu_nota_desde_la_hoja_se_avisa(tmp_path):
    con = _proyecto(tmp_path)
    hoja = escribir_hoja(tmp_path / "hoja.xlsx", filas_visionado(con, tmp_path, VIDEOS))
    poner_nota(con, tmp_path, VIDEOS[0].ruta, "buena", "")                   # puesta después de exportar
    r = importar_hoja(con, tmp_path, VIDEOS, hoja)
    assert any("He quitado 1" in a for a in r["avisos"])
    con.close()


def test_mismo_nombre_en_dos_camaras_en_la_hoja(tmp_path):
    import dataclasses
    from pathlib import Path
    con = _proyecto(tmp_path)
    a = dataclasses.replace(VIDEOS[0], ruta=tmp_path / "CamA" / "C0001.MP4")
    b = dataclasses.replace(VIDEOS[0], ruta=tmp_path / "CamB" / "C0001.MP4")
    hoja = escribir_hoja(tmp_path / "hoja.xlsx", filas_visionado(con, tmp_path, [a, b]))
    libro = openpyxl.load_workbook(hoja)
    nombres = [libro.active.cell(f, 1).value for f in (2, 3)]
    assert len(set(nombres)) == 2
    libro.active.cell(3, 9, "mala")
    libro.save(hoja)
    importar_hoja(con, tmp_path, [a, b], hoja)
    info = info_parte(con, tmp_path)
    assert len([r for r in info if info[r].nota == "mala"]) == 1
    assert Path                                                              # (importado para el tipo)
    con.close()
