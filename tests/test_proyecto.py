import ctypes
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from asistente import bd, proyecto as pr
from asistente.plantillas import cargar_plantillas
from asistente.trabajos import ErrorParaUsuario


def _plantilla(id_="dia_camara"):
    return cargar_plantillas()[id_]


def test_esquema_version(tmp_path):
    (tmp_path / "_asistente").mkdir()
    con = bd.abrir_bd(tmp_path)
    assert bd.leer_dato(con, "version_esquema") == str(bd.VERSION_ESQUEMA)
    tablas = {f[0] for f in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"datos", "importaciones", "archivos", "camaras"} <= tablas
    con.close()
    con = bd.abrir_bd(tmp_path)  # abrir otra vez no rompe nada
    bd.poner_dato(con, "x", "ñ")
    assert bd.leer_dato(con, "x") == "ñ" and bd.leer_dato(con, "nada") is None
    con.close()


def test_lectura_acepta_ruta_unc_sin_acceder_a_red(monkeypatch):
    recibidas = []

    def conectar(base, **_):
        recibidas.append(base)
        return SimpleNamespace()

    monkeypatch.setattr(Path, "is_file", lambda _: False)
    monkeypatch.setattr(Path, "resolve", lambda ruta: ruta)
    monkeypatch.setattr(bd.sqlite3, "connect", conectar)
    bd.abrir_bd_lectura(Path(r"\\servidor\compartida\Mi proyecto"))
    assert recibidas == ["file:////servidor/compartida/Mi%20proyecto/_asistente/proyecto.db?mode=ro&immutable=1"]


def test_lectura_recupera_cambios_del_wal_sin_crear_archivos(tmp_path):
    origen = tmp_path / "origen"
    copia = tmp_path / "copia"
    for raiz in (origen, copia):
        bd.ruta_bd(raiz).parent.mkdir(parents=True)
    ruta_origen = bd.ruta_bd(origen)
    ruta_copia = bd.ruta_bd(copia)

    con = bd.abrir_bd(origen)
    try:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        bd.poner_dato(con, "pendiente", "conservado")
        shutil.copyfile(ruta_origen, ruta_copia)
        shutil.copyfile(ruta_origen.with_suffix(".db-wal"), ruta_copia.with_suffix(".db-wal"))
    finally:
        con.close()

    antes = {archivo.name: archivo.read_bytes() for archivo in ruta_copia.parent.iterdir()}
    lectura = bd.abrir_bd_lectura(copia)
    try:
        assert bd.leer_dato(lectura, "pendiente") == "conservado"
    finally:
        lectura.close()
    assert {archivo.name: archivo.read_bytes() for archivo in ruta_copia.parent.iterdir()} == antes


def test_crear_estructura(tmp_path):
    ruta = pr.crear_proyecto(tmp_path, "Mi corto", "cortometraje", _plantilla())
    assert ruta == tmp_path / "Mi corto"
    for carpeta in ("XML", "Informes", "_asistente", "Material", "Documentos"):
        assert (ruta / carpeta).is_dir(), carpeta
    assert not (ruta / "Revisar").exists()
    datos = pr.abrir_proyecto(ruta)
    assert datos["nombre"] == "Mi corto" and datos["tipo"] == "cortometraje"
    assert datos["plantilla"] == "Por día y cámara"
    assert datos["importaciones"] == [] and datos["pendiente"] is None


def test_plantilla_ficcion_crea_sus_carpetas(tmp_path):
    ruta = pr.crear_proyecto(tmp_path, "Corto", "cortometraje", _plantilla("ficcion"))
    assert (ruta / "05_DOCUMENTOS" / "GUION").is_dir() and (ruta / "01_BRUTOS").is_dir()


def test_asistente_oculta(tmp_path):
    ruta = pr.crear_proyecto(tmp_path, "P", "reel", _plantilla())
    atributos = ctypes.windll.kernel32.GetFileAttributesW(str(ruta / "_asistente"))
    assert atributos & 0x2


def test_nombre_con_tildes(tmp_path):
    ruta = pr.crear_proyecto(tmp_path, "Año 2º: el corto?", "reel", _plantilla())
    assert ruta.name == "Año 2º el corto"
    assert pr.abrir_proyecto(ruta)["nombre"] == "Año 2º el corto"


def test_tipo_desconocido(tmp_path):
    with pytest.raises(ErrorParaUsuario):
        pr.crear_proyecto(tmp_path, "P", "boda", _plantilla())


def test_carpeta_existente_no_proyecto(tmp_path):
    (tmp_path / "Ya está").mkdir()
    with pytest.raises(ErrorParaUsuario, match="Ya existe una carpeta"):
        pr.crear_proyecto(tmp_path, "Ya está", "reel", _plantilla())


def test_crear_sobre_proyecto_existente_lo_abre(tmp_path):
    ruta = pr.crear_proyecto(tmp_path, "P", "reel", _plantilla())
    assert pr.crear_proyecto(tmp_path, "P", "evento", _plantilla()) == ruta
    assert pr.abrir_proyecto(ruta)["tipo"] == "reel"


def test_abrir_no_proyecto(tmp_path):
    with pytest.raises(ErrorParaUsuario, match="no es un proyecto"):
        pr.abrir_proyecto(tmp_path)


def test_plantilla_queda_guardada_en_el_proyecto(tmp_path):
    from asistente.plantillas import guardar_plantilla
    mia = guardar_plantilla({"nombre": "Mía", "destinos": {"video": "BRUTOS/{camara}"}})
    ruta = pr.crear_proyecto(tmp_path, "P", "reel", mia)
    datos = mia.a_dict()
    datos["destinos"]["video"] = "OTRA/{camara}"
    guardar_plantilla(datos)
    con = bd.abrir_bd(ruta)
    assert pr.plantilla_del_proyecto(con).destinos["video"] == "BRUTOS/{camara}"
    con.close()


def test_importacion_interrumpida_es_pendiente(tmp_path):
    ruta = pr.crear_proyecto(tmp_path, "P", "reel", _plantilla())
    con = bd.abrir_bd(ruta)
    with con:
        con.execute("INSERT INTO importaciones(creada, origenes, modo, estado) VALUES ('x', '[]', 'copiar', 'terminada')")
        con.execute("INSERT INTO importaciones(creada, origenes, modo, estado) VALUES ('y', '[]', 'copiar', 'interrumpida')")
    con.close()
    datos = pr.abrir_proyecto(ruta)
    assert len(datos["importaciones"]) == 2 and datos["pendiente"] == 2


def test_recientes_max_10_y_sin_borrados(tmp_path, datos_temporales):
    rutas = [pr.crear_proyecto(tmp_path, f"P{n}", "reel", _plantilla()) for n in range(12)]
    for ruta in rutas:
        pr.anotar_reciente(ruta)
    pr.anotar_reciente(rutas[3])  # vuelve arriba sin repetirse
    lista = pr.recientes()
    assert len(lista) == 10 and lista[0]["ruta"] == str(rutas[3]) and lista[0]["nombre"] == "P3"
    assert len({r["ruta"] for r in lista}) == 10
    import shutil
    shutil.rmtree(rutas[3])
    assert all(r["ruta"] != str(rutas[3]) for r in pr.recientes())


def test_recientes_roto_no_rompe(datos_temporales):
    datos_temporales.mkdir(parents=True, exist_ok=True)
    (datos_temporales / "recientes.json").write_text("{roto", encoding="utf-8")
    assert pr.recientes() == []
    json.dumps(pr.recientes())
