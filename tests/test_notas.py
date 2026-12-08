"""Notas de cada clip (Fase 8): las del parte se reimportan; las tuyas, puestas a mano, mandan y no se pisan."""

from asistente import bd
from asistente.cruce_parte import Cruce, Emparejada
from asistente.notas import clips_con_parte, guardar_parte, info_parte, notas_efectivas, poner_nota
from asistente.parte import Fila
from test_cruce_parte import SONIDOS, VIDEOS


def _cruce(*filas):
    return Cruce([Emparejada(f, v, s) for f, v, s in filas])


def test_parte_y_nota_manual(tmp_path):
    (tmp_path / "_asistente").mkdir()
    con = bd.abrir_bd(tmp_path)
    c1, c2 = VIDEOS[0], VIDEOS[1]
    guardar_parte(con, tmp_path, _cruce((Fila(2, escena="3", plano="24", toma="1", valoracion="mala",
                                             imagen="buena", audio="mala", notas="ruido"), c1, SONIDOS[0]),
                                       (Fila(3, escena="3", plano="24", toma="2", valoracion="buena"), c2, None)))
    assert notas_efectivas(con, tmp_path) == {c1.ruta: "mala", c2.ruta: "buena"}
    info = info_parte(con, tmp_path)[c1.ruta]
    assert (info.escena, info.plano, info.toma, info.sonido, info.imagen, info.audio) == \
        ("3", "24", "1", SONIDOS[0].ruta, "buena", "mala")
    poner_nota(con, tmp_path, c1.ruta, "buena", "Me vale: el audio lo doblamos")
    guardar_parte(con, tmp_path, _cruce((Fila(2, escena="3", plano="24", toma="1", valoracion="mala"), c1, None)),
                  sustituir=True)
    assert notas_efectivas(con, tmp_path) == {c1.ruta: "buena"}          # la tuya manda y c2 ya no está
    assert info_parte(con, tmp_path)[c1.ruta].comentario == "Me vale: el audio lo doblamos"
    poner_nota(con, tmp_path, c1.ruta, "", "")
    assert notas_efectivas(con, tmp_path) == {c1.ruta: "mala"}           # quitar la tuya vuelve a la del parte
    con.close()


def test_parte_de_otra_jornada_se_anade(tmp_path):
    """Un parte por jornada: importar el del día 2 no borra lo del día 1 (salvo si pides sustituir)."""
    (tmp_path / "_asistente").mkdir()
    con = bd.abrir_bd(tmp_path)
    c1, c5 = VIDEOS[0], VIDEOS[4]
    guardar_parte(con, tmp_path, _cruce((Fila(2, jornada="1", escena="3", plano="24", toma="1",
                                             valoracion="buena"), c1, None)))
    guardar_parte(con, tmp_path, _cruce((Fila(2, jornada="2", escena="5", plano="1", toma="1",
                                             valoracion="mala"), c5, None)))
    assert notas_efectivas(con, tmp_path) == {c1.ruta: "buena", c5.ruta: "mala"}
    assert clips_con_parte(con, tmp_path) == {c1.ruta, c5.ruta}
    con.close()
