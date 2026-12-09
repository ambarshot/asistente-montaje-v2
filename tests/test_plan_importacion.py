import shutil
from pathlib import Path

import pytest

from ayudas import Ctx, huella_carpeta
from asistente import bd
from asistente.copia import huella_archivo
from asistente.plan_importacion import analizar
from asistente.plantillas import cargar_plantillas
from asistente.proyecto import crear_proyecto
from asistente.trabajos import ErrorParaUsuario


def _proyecto(tmp_path, plantilla="dia_camara"):
    return crear_proyecto(tmp_path / "proyectos", "Corto", "cortometraje", cargar_plantillas()[plantilla])


def _filas(proyecto, importacion):
    con = bd.abrir_bd(proyecto)
    try:
        return {Path(f["origen"]): dict(f) for f in con.execute(
            "SELECT * FROM archivos WHERE importacion_id = ?", (importacion,))}
    finally:
        con.close()


@pytest.fixture
def analizado(rodaje, tmp_path):
    proyecto = _proyecto(tmp_path)
    ctx = Ctx()
    resultado = analizar(ctx, proyecto, [rodaje], "copiar", None)
    return proyecto, resultado, _filas(proyecto, resultado["importacion"]), ctx


def test_destinos_por_dia_y_camara(analizado, rodaje):
    _, resultado, filas, _ = analizado
    destino = {o.relative_to(rodaje).as_posix(): f["destino"] for o, f in filas.items()}
    assert destino["Tarjeta A/PRIVATE/M4ROOT/CLIP/C0001.MP4"] == "Material/2026-11-10/Sony ILME-FX3/C0001.MP4"
    assert destino["Tarjeta A/PRIVATE/M4ROOT/CLIP/C0001M01.XML"] == "Material/2026-11-10/Sony ILME-FX3/C0001M01.XML"
    assert destino["Sonido/ZOOM0001.WAV"] == "Material/2026-11-10/ZOOM F6/ZOOM0001.WAV"
    assert destino["parte de script.xlsx"] == "Documentos/parte de script.xlsx"
    assert destino["Tarjeta A/PRIVATE/M4ROOT/MEDIAPRO.XML"] == \
        f"_asistente/tarjetas/{resultado['importacion']} Tarjeta A/PRIVATE/M4ROOT/MEDIAPRO.XML"
    assert resultado["dias"] == ["2026-11-10", "2026-11-11"]
    assert all(f["estado"] in ("pendiente", "repetido") for f in filas.values())


def test_dos_series_dos_carpetas(analizado, rodaje):
    _, resultado, filas, _ = analizado
    b = filas[rodaje / "Copias/varias/Tarjeta B/PRIVATE/M4ROOT/CLIP/C0001.MP4"]
    assert b["destino"] == "Material/2026-11-11/Sony ILME-FX3 2/C0001.MP4"
    assert {"Sony ILME-FX3", "Sony ILME-FX3 2"} <= set(resultado["camaras"])


def test_ficha_guardada_con_carpeta_de_camara(analizado, rodaje):
    import json
    _, _, filas, _ = analizado
    ficha = json.loads(filas[rodaje / "Copias/varias/Tarjeta B/PRIVATE/M4ROOT/CLIP/C0001.MP4"]["ficha"])
    assert ficha["camara"] == "Sony ILME-FX3 2" and ficha["tipo"] == "video"


def test_repetido_se_copia_una_vez(analizado, rodaje):
    _, resultado, filas, _ = analizado
    copia = filas[rodaje / "Repetido/copia del móvil.MOV"]
    original = filas[rodaje / "Móvil Ana/IMG_0001.MOV"]
    assert copia["estado"] == "repetido" and copia["repetido_de"] == original["id"]
    assert copia["destino"] == original["destino"]
    assert resultado["repetidos"] == 1


def test_mismo_nombre_mismo_dia_y_camara(analizado, rodaje):
    _, _, filas, _ = analizado
    ana, juan = filas[rodaje / "Móvil Ana/IMG_0001.MOV"], filas[rodaje / "Móvil Juan/IMG_0001.MOV"]
    assert {ana["destino"], juan["destino"]} == {"Material/2026-11-10/Apple iPhone 15/IMG_0001.MOV",
                                                 "Material/2026-11-10/Apple iPhone 15/IMG_0001 (2).MOV"}
    assert ana["estado"] == juan["estado"] == "pendiente"


def test_movil_sin_serie_de_dos_origenes_avisa(analizado):
    _, resultado, _, _ = analizado
    aviso = next(a for a in resultado["avisos"] if "Apple iPhone 15" in a)
    assert "Móvil Ana" in aviso and "Móvil Juan" in aviso and "dos aparatos" in aviso


def test_mp4_solo_audio_va_con_sonido(analizado, rodaje):
    _, _, filas, _ = analizado
    fila = filas[rodaje / "Sonido/solo sonido.mp4"]
    assert fila["clase"] == "audio" and fila["destino"] == "Material/2026-11-10/Sonido/solo sonido.mp4"


def test_roto_y_desconocido_a_revisar(analizado, rodaje):
    _, resultado, filas, ctx = analizado
    assert filas[rodaje / "roto.mp4"]["clase"] == "revisar"
    assert filas[rodaje / "roto.mp4"]["destino"] == "Revisar/Corto desordenado ñ/roto.mp4"
    assert filas[rodaje / "notas"]["destino"] == "Revisar/Corto desordenado ñ/notas"
    assert any("roto.mp4" in i for i in ctx.incidencias)
    assert resultado["revisar"] == 2


def test_espacio_suma_por_unidad(rodaje, tmp_path):
    proyecto = _proyecto(tmp_path)
    resultado = analizar(Ctx(), proyecto, [rodaje], "copiar", tmp_path / "copia")
    filas = _filas(proyecto, resultado["importacion"])
    bytes_ = sum(f["tamano"] for f in filas.values() if f["estado"] == "pendiente")
    assert resultado["bytes_a_copiar"] == bytes_
    assert len(resultado["espacio"]) == 1  # proyecto y copia en la misma unidad: suman
    unidad = resultado["espacio"][0]
    assert unidad["necesario"] == int(bytes_ * 2 * 1.02) and unidad["suficiente"] and unidad["libre"] > 0
    assert any("mismo disco" in a for a in resultado["avisos"])


def test_misma_tarjeta_dos_veces_todo_repetido(rodaje, tmp_path):
    proyecto = _proyecto(tmp_path)
    primera = analizar(Ctx(), proyecto, [rodaje / "Tarjeta A"], "copiar", None)
    con = bd.abrir_bd(proyecto)
    with con:  # como si la primera importación se hubiera copiado y verificado
        for fila in con.execute("SELECT id, origen, destino FROM archivos").fetchall():
            con.execute("UPDATE archivos SET estado='verificado', huella=? WHERE id=?",
                        (huella_archivo(Path(fila["origen"])), fila["id"]))
            (proyecto / fila["destino"]).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(fila["origen"], proyecto / fila["destino"])
        con.execute("UPDATE importaciones SET estado='terminada' WHERE id=?", (primera["importacion"],))
    con.close()
    segunda = analizar(Ctx(), proyecto, [rodaje / "Tarjeta A"], "copiar", None)
    filas = _filas(proyecto, segunda["importacion"])
    medios = [f for f in filas.values() if f["clase"] != "sistema"]
    assert medios and all(f["estado"] == "repetido" for f in medios)
    assert segunda["bytes_a_copiar"] == sum(f["tamano"] for f in filas.values() if f["clase"] == "sistema")


def test_mismo_nombre_mismo_tamano_distinto_contenido_se_copian_los_dos(rodaje, tmp_path):
    origen = tmp_path / "origen"
    for tarjeta in ("Tarjeta 1", "Tarjeta 2"):
        shutil.copytree(rodaje / "Tarjeta A", origen / tarjeta)
    clip = origen / "Tarjeta 2/PRIVATE/M4ROOT/CLIP/C0001.MP4"
    datos = bytearray(clip.read_bytes())
    datos[-1] ^= 0xFF  # mismo tamaño y nombre, un byte distinto
    clip.write_bytes(bytes(datos))
    proyecto = _proyecto(tmp_path)
    resultado = analizar(Ctx(), proyecto, [origen], "copiar", None)
    filas = _filas(proyecto, resultado["importacion"])
    destinos = sorted(f["destino"] for f in filas.values() if f["clase"] in ("video", "auxiliar"))
    assert destinos == ["Material/2026-11-10/Sony ILME-FX3/C0001 (2).MP4",
                        "Material/2026-11-10/Sony ILME-FX3/C0001 (2)M01.XML",
                        "Material/2026-11-10/Sony ILME-FX3/C0001.MP4",
                        "Material/2026-11-10/Sony ILME-FX3/C0001M01.XML"]
    assert resultado["repetidos"] == 0


def test_donde_esta_no_copia(rodaje, tmp_path):
    proyecto = _proyecto(tmp_path)
    ctx = Ctx()
    resultado = analizar(ctx, proyecto, [rodaje], "donde_esta", None)
    filas = _filas(proyecto, resultado["importacion"])
    assert all(f["destino"] == str(o) for o, f in filas.items())
    roto = next(i for i in ctx.incidencias if "roto.mp4" in i)
    assert "copio" not in roto and "Se queda donde está" in roto
    assert resultado["bytes_a_copiar"] == 0 and resultado["espacio"] == []
    assert any("no muevas ni renombres" in a for a in resultado["avisos"])


def test_nombre_de_camara_raro(tmp_path, monkeypatch):
    origen = tmp_path / "origen"
    origen.mkdir()
    (origen / "x.mp4").write_bytes(b"1234")
    datos = {"streams": [{"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080,
                          "r_frame_rate": "25/1", "avg_frame_rate": "25/1", "duration": "2", "nb_frames": "50"}],
             "format": {"format_name": "mov,mp4", "duration": "2",
                        "tags": {"make": "Ca:non", "model": "EOS R5?", "creation_time": "2026-11-10T10:00:00Z"}}}
    monkeypatch.setattr("asistente.plan_importacion.sondear", lambda ruta, ffprobe: datos)
    proyecto = _proyecto(tmp_path)
    resultado = analizar(Ctx(), proyecto, [origen], "copiar", None)
    fila = next(iter(_filas(proyecto, resultado["importacion"]).values()))
    assert fila["destino"] == "Material/2026-11-10/Ca non EOS R5/x.mp4"


def test_ruta_muy_larga_avisa(rodaje, tmp_path):
    padre = tmp_path / ("p" * 150)
    proyecto = crear_proyecto(padre, "Corto", "reel", cargar_plantillas()["dia_camara"])
    resultado = analizar(Ctx(), proyecto, [rodaje / "Tarjeta A"], "copiar", None)
    assert any("rutas muy largas" in a for a in resultado["avisos"])


def test_plantilla_reel_cambia_destinos(rodaje, tmp_path):
    proyecto = _proyecto(tmp_path, "reel")
    resultado = analizar(Ctx(), proyecto, [rodaje], "copiar", None)
    destino = {o.relative_to(rodaje).as_posix(): f["destino"] for o, f in _filas(proyecto, resultado["importacion"]).items()}
    assert destino["Tarjeta A/PRIVATE/M4ROOT/CLIP/C0001.MP4"] == "01_VIDEO/2026-11-10/Sony ILME-FX3/C0001.MP4"
    assert destino["parte de script.xlsx"] == "04_DOCUMENTOS/parte de script.xlsx"


def test_proyecto_dentro_del_origen(tmp_path):
    origen = tmp_path / "Rodaje"
    origen.mkdir()
    with pytest.raises(ErrorParaUsuario):
        analizar(Ctx(), origen / "P", [origen], "copiar", None)
    assert not (origen / "P").exists()


def test_volver_a_analizar_sustituye(rodaje, tmp_path):
    proyecto = _proyecto(tmp_path)
    primera = analizar(Ctx(), proyecto, [rodaje / "Tarjeta A"], "copiar", None)
    segunda = analizar(Ctx(), proyecto, [rodaje / "Tarjeta A"], "copiar", None)
    con = bd.abrir_bd(proyecto)
    ids = [f[0] for f in con.execute("SELECT id FROM importaciones")]
    con.close()
    assert ids == [segunda["importacion"]]  # la analizada sin empezar se sustituye
    assert len(_filas(proyecto, segunda["importacion"])) == len(_filas(proyecto, primera["importacion"])) or \
        primera["importacion"] == segunda["importacion"]


def test_cancelar_no_deja_nada(rodaje, tmp_path):
    from asistente.trabajos import Cancelado
    proyecto = _proyecto(tmp_path)
    with pytest.raises(Cancelado):
        analizar(Ctx(cancelar_tras=3), proyecto, [rodaje], "copiar", None)
    con = bd.abrir_bd(proyecto)
    assert con.execute("SELECT COUNT(*) FROM importaciones").fetchone()[0] == 0
    con.close()


def test_no_toca_el_origen(rodaje, tmp_path):
    antes = huella_carpeta(rodaje)
    analizar(Ctx(), _proyecto(tmp_path), [rodaje], "copiar", tmp_path / "copia")
    assert huella_carpeta(rodaje) == antes


def _importar_todo(proyecto, rodaje):
    from asistente.importar import importar
    resultado = analizar(Ctx(), proyecto, [rodaje], "copiar", None)
    importar(Ctx(), proyecto, resultado["importacion"], crear_xml=False)


def test_repetido_de_copia_borrada_se_vuelve_a_copiar(rodaje, tmp_path):
    proyecto = _proyecto(tmp_path)
    _importar_todo(proyecto, rodaje)
    borrado = proyecto / "Material/2026-11-10/Sony ILME-FX3/C0001.MP4"
    borrado.unlink()
    resultado = analizar(Ctx(), proyecto, [rodaje / "Tarjeta A"], "copiar", None)
    fila = _filas(proyecto, resultado["importacion"])[rodaje / "Tarjeta A/PRIVATE/M4ROOT/CLIP/C0001.MP4"]
    assert fila["estado"] == "pendiente"


def test_nombre_ocupado_en_la_copia_de_seguridad(rodaje, tmp_path):
    proyecto = _proyecto(tmp_path)
    copia = tmp_path / "Copias"
    ajeno = copia / proyecto.name / "Material/2026-11-10/Sony ILME-FX3/C0001.MP4"
    ajeno.parent.mkdir(parents=True)
    ajeno.write_bytes(b"de otro proyecto con el mismo nombre")
    resultado = analizar(Ctx(), proyecto, [rodaje / "Tarjeta A"], "copiar", copia)
    fila = _filas(proyecto, resultado["importacion"])[rodaje / "Tarjeta A/PRIVATE/M4ROOT/CLIP/C0001.MP4"]
    assert fila["destino"] == "Material/2026-11-10/Sony ILME-FX3/C0001 (2).MP4"


def test_archivo_ilegible_no_tumba_el_analisis(rodaje, tmp_path, monkeypatch):
    from asistente import plan_importacion
    real = plan_importacion.huella_archivo

    def ilegible(ruta, *a, **kw):
        if Path(ruta).name == "copia del móvil.MOV":
            raise OSError(23, "Error de datos (comprobación de redundancia cíclica)")
        return real(ruta, *a, **kw)

    monkeypatch.setattr(plan_importacion, "huella_archivo", ilegible)
    proyecto = _proyecto(tmp_path)
    ctx = Ctx()
    resultado = analizar(ctx, proyecto, [rodaje], "copiar", None)
    fila = _filas(proyecto, resultado["importacion"])[rodaje / "Repetido/copia del móvil.MOV"]
    assert fila["estado"] == "pendiente"
    assert any("copia del móvil.MOV" in i for i in ctx.incidencias)


# --- 1.0.1: lo que salió con Faro (Sony ZV-E10 + Zoom H4n sin la fecha puesta) ---

_VIDEO = {"streams": [{"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080,
                       "r_frame_rate": "25/1", "avg_frame_rate": "25/1", "duration": "2", "nb_frames": "50"}],
          "format": {"format_name": "mov,mp4", "duration": "2",
                     "tags": {"make": "Sony", "model": "ZV-E10", "creation_time": "2026-04-22T13:57:34Z"}}}
_DERIVADO = {"streams": _VIDEO["streams"],
             "format": {"format_name": "mov,mp4", "duration": "2", "tags": {"creation_time": "2026-05-02T09:00:00Z"}}}
_ZOOM = {"streams": [{"codec_type": "audio", "codec_name": "pcm_s16le", "channels": 2, "sample_rate": "44100",
                      "duration": "2"}],
         "format": {"format_name": "wav", "duration": "2",
                    "tags": {"encoded_by": "ZOOM Handy Recorder H4n", "date": "2008-01-01", "creation_time": "00:19:59"}}}


def _plan_y(tmp_path, monkeypatch, con_original=True):
    origen = tmp_path / "Faro"
    (origen / "video" / "SIN ESTABILIZAR").mkdir(parents=True)
    (origen / "sonido").mkdir()
    if con_original:
        (origen / "video" / "C0363.MP4").write_bytes(b"1")
    (origen / "video" / "SIN ESTABILIZAR" / "C0363_stabilized.mp4").write_bytes(b"22")
    (origen / "sonido" / "080101-002.wav").write_bytes(b"333")
    datos = {"C0363.MP4": _VIDEO, "C0363_stabilized.mp4": _DERIVADO, "080101-002.wav": _ZOOM}
    monkeypatch.setattr("asistente.plan_importacion.sondear", lambda ruta, ffprobe: datos[ruta.name])
    proyecto = _proyecto(tmp_path)
    ctx = Ctx()
    resultado = analizar(ctx, proyecto, [origen], "copiar", None)
    filas = {r.name: f for r, f in _filas(proyecto, resultado["importacion"]).items()}
    return resultado, filas, ctx


def test_derivado_va_con_la_camara_del_original(tmp_path, monkeypatch):
    resultado, filas, _ = _plan_y(tmp_path, monkeypatch)
    assert filas["C0363_stabilized.mp4"]["destino"] == "Material/2026-04-22/Sony ZV-E10/C0363_stabilized.mp4"
    assert "SIN ESTABILIZAR" not in resultado["camaras"]


def test_derivado_sin_original_a_camara_desconocida_con_aviso(tmp_path, monkeypatch):
    resultado, filas, _ = _plan_y(tmp_path, monkeypatch, con_original=False)
    assert "/Cámara desconocida/" in filas["C0363_stabilized.mp4"]["destino"]
    assert "SIN ESTABILIZAR" not in resultado["camaras"]
    assert any("C0363_stabilized.mp4" in i for i in resultado["incidencias"])


def test_grabadora_sin_fecha_puesta_va_a_sin_fecha_fiable(tmp_path, monkeypatch):
    resultado, filas, _ = _plan_y(tmp_path, monkeypatch)
    destino = filas["080101-002.wav"]["destino"]
    assert "Sin fecha fiable" in destino and "2007" not in destino and "2008" not in destino
    assert resultado["dias"] == ["2026-04-22"]
    assert any("080101-002.wav" in i and "fecha" in i for i in resultado["incidencias"])


def test_derivado_con_xml_sony_de_serie_no_crea_otra_camara(tmp_path, monkeypatch):
    """Revisión 1.0.1: la ZV-E10 escribe su número de serie en el XML; el derivado va a la MISMA carpeta."""
    monkeypatch.setattr("asistente.plan_importacion.sony.leer_xml",
                        lambda ruta: {"modelo": "Sony ZV-E10", "serie": "123"})
    origen = tmp_path / "Faro" / "video"
    (origen / "SIN ESTABILIZAR").mkdir(parents=True)
    (origen / "C0363.MP4").write_bytes(b"1")
    (origen / "C0363M01.XML").write_bytes(b"<x/>")
    (origen / "SIN ESTABILIZAR" / "C0363_stabilized.mp4").write_bytes(b"22")
    datos = {"C0363.MP4": _VIDEO, "C0363_stabilized.mp4": _DERIVADO}
    monkeypatch.setattr("asistente.plan_importacion.sondear", lambda ruta, ffprobe: datos[ruta.name])
    proyecto = _proyecto(tmp_path)
    resultado = analizar(Ctx(), proyecto, [origen.parent], "copiar", None)
    filas = {r.name: f for r, f in _filas(proyecto, resultado["importacion"]).items()}
    assert filas["C0363_stabilized.mp4"]["destino"].rsplit("/", 1)[0] == filas["C0363.MP4"]["destino"].rsplit("/", 1)[0]
    assert resultado["camaras"] == ["Sony ZV-E10"]


def test_un_solo_aviso_para_muchos_wav_sin_fecha(tmp_path, monkeypatch):
    origen = tmp_path / "Zoom"
    origen.mkdir()
    for n in range(4):
        (origen / f"080101-00{n}.wav").write_bytes(b"x" * (n + 1))
    monkeypatch.setattr("asistente.plan_importacion.sondear", lambda ruta, ffprobe: _ZOOM)
    proyecto = _proyecto(tmp_path)
    resultado = analizar(Ctx(), proyecto, [origen], "copiar", None)
    de_fecha = [i for i in resultado["incidencias"] if "Sin fecha fiable" in i]
    assert len(de_fecha) == 1 and "4 archivos" in de_fecha[0] and "080101-003.wav" in de_fecha[0]
