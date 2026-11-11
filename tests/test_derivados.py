import os
import sqlite3

import pytest

from asistente import bd
from asistente.derivados import apuntar, limpiar_partes, ya_hecho


@pytest.fixture
def proyecto(tmp_path):
    (tmp_path / "_asistente").mkdir()
    return tmp_path


def test_esquema_nuevo_es_v2(proyecto):
    con = bd.abrir_bd(proyecto)
    assert bd.VERSION_ESQUEMA == 2
    assert bd.leer_dato(con, "version_esquema") == "2"
    con.execute("SELECT origen, paso, ajustes, salida, tamano, mtime_ns, codificador, estado, incidencia "
                "FROM derivados")


def test_migracion_v1_a_v2_conserva_importaciones(proyecto):
    # Una base de datos tal como la dejaba la Fase 3.
    con = sqlite3.connect(bd.ruta_bd(proyecto))
    con.executescript("""
        CREATE TABLE datos (clave TEXT PRIMARY KEY, valor TEXT);
        CREATE TABLE importaciones (id INTEGER PRIMARY KEY, creada TEXT NOT NULL, origenes TEXT NOT NULL,
            modo TEXT NOT NULL, copia_seguridad TEXT, estado TEXT NOT NULL, resumen TEXT);
        INSERT INTO datos VALUES ('version_esquema', '1'), ('nombre', 'Boda');
        INSERT INTO importaciones VALUES (1, '2026-11-10', '[]', 'copiar', NULL, 'terminada', NULL);
    """)
    con.commit()
    con.close()
    con = bd.abrir_bd(proyecto)
    assert bd.leer_dato(con, "version_esquema") == "2"
    assert bd.leer_dato(con, "nombre") == "Boda"
    assert con.execute("SELECT estado FROM importaciones WHERE id = 1").fetchone()[0] == "terminada"
    assert con.execute("SELECT COUNT(*) FROM derivados").fetchone()[0] == 0


def _hecho(proyecto, con, nombre="IMG_0001.MOV", ajustes=None):
    origen = proyecto / "Material" / nombre
    origen.parent.mkdir(parents=True, exist_ok=True)
    origen.write_bytes(b"original")
    salida = proyecto / "Convertidos" / nombre
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_bytes(b"convertido")
    apuntar(con, proyecto, origen, "cfr", ajustes or {"fps": "30"}, salida, "hevc_nvenc", "hecho")
    return origen, salida


def test_ya_hecho_devuelve_la_salida(proyecto):
    con = bd.abrir_bd(proyecto)
    origen, salida = _hecho(proyecto, con)
    assert ya_hecho(con, proyecto, origen, "cfr", {"fps": "30"}) == salida
    fila = con.execute("SELECT salida, codificador, estado FROM derivados").fetchone()
    assert tuple(fila) == ("Convertidos/IMG_0001.MOV", "hevc_nvenc", "hecho")


@pytest.mark.parametrize("cambio", ["origen_cambiado", "ajustes_distintos", "salida_borrada", "salida_a_medias",
                                    "otro_paso", "con_error"])
def test_ya_hecho_tabla(proyecto, cambio):
    con = bd.abrir_bd(proyecto)
    origen, salida = _hecho(proyecto, con)
    ajustes, paso = {"fps": "30"}, "cfr"
    if cambio == "origen_cambiado":
        os.utime(origen, ns=(1, 1))
    elif cambio == "ajustes_distintos":
        ajustes = {"fps": "25"}
    elif cambio == "salida_borrada":
        salida.unlink()
    elif cambio == "salida_a_medias":
        salida.write_bytes(b"conv")
    elif cambio == "otro_paso":
        paso = "proxy"
    elif cambio == "con_error":
        apuntar(con, proyecto, origen, "cfr", ajustes, salida, "hevc_nvenc", "error", "falló")
    assert ya_hecho(con, proyecto, origen, paso, ajustes) is None


def test_apuntar_otra_vez_sustituye(proyecto):
    con = bd.abrir_bd(proyecto)
    origen, salida = _hecho(proyecto, con)
    apuntar(con, proyecto, origen, "cfr", {"fps": "30"}, salida, "libx264", "hecho")
    assert con.execute("SELECT COUNT(*), MAX(codificador) FROM derivados").fetchone()[:] == (1, "libx264")


def test_limpiar_partes(tmp_path):
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "IMG.MOV.parte").write_bytes(b"x")
    (tmp_path / "a" / "IMG.MOV").write_bytes(b"x")
    limpiar_partes(tmp_path)
    limpiar_partes(tmp_path / "no-existe")
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == ["IMG.MOV"]
