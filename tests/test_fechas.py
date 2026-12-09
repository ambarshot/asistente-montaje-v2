"""1.0.1: fechas que no son de fiar (grabadora sin la fecha puesta) no crean carpetas ni días falsos."""

import dataclasses
from datetime import datetime

from asistente.fechas import CARPETA_SIN_FECHA, carpeta_del_dia, fechas_dudosas
from test_cruce_parte import SONIDOS, VIDEOS


def _con_fecha(f, fecha):
    return dataclasses.replace(f, fecha=fecha)


def test_2008_o_antes_es_dudosa_aunque_no_haya_videos():
    zoom = _con_fecha(SONIDOS[0], datetime(2008, 1, 1, 0, 19, 59))
    assert fechas_dudosas([zoom]) == {zoom.ruta}
    assert carpeta_del_dia(zoom.fecha, True) == CARPETA_SIN_FECHA == "Sin fecha fiable"
    assert carpeta_del_dia(zoom.fecha, False) == "2007-12-31"        # (la regla de las 5:00: por eso salía así)


def test_grabadora_muy_lejos_de_los_videos_es_dudosa():
    videos = [_con_fecha(v, datetime(2026, 4, 22, 15)) for v in VIDEOS[:2]]
    lejos = _con_fecha(SONIDOS[0], datetime(2025, 3, 1, 12))
    cerca = _con_fecha(SONIDOS[1], datetime(2026, 4, 25, 12))
    assert fechas_dudosas(videos + [lejos, cerca]) == {lejos.ruta}


def test_videos_con_fecha_normal_no_son_dudosos():
    videos = [_con_fecha(VIDEOS[0], datetime(2026, 4, 22, 15)), _con_fecha(VIDEOS[1], datetime(2024, 1, 2, 9))]
    assert fechas_dudosas(videos) == set()


def test_xml_sin_dia_falso_ni_hora_de_grupo_falsa(tmp_path):
    from asistente.crear_xml import xml_de_fichas
    from asistente.montaje import construir_proyecto
    from asistente.plan_sincronia import Colocacion, Resultado
    v0, v1 = (_con_fecha(v, datetime(2026, 4, 22, 15, 57)) for v in VIDEOS[:2])
    zoom = _con_fecha(SONIDOS[0], datetime(2008, 1, 1, 0, 19))
    p = construir_proyecto([v0, v1, zoom], "Faro")
    assert [b.nombre for b in p.bins] == ["Día 1 — 22 abr 2026", "Sin fecha fiable"]
    otro_dia = _con_fecha(VIDEOS[2], datetime(2026, 4, 23, 11))
    dias = [s.nombre for s in construir_proyecto([v0, otro_dia, zoom], "Faro").secuencias if "Por día" in s.carpeta]
    assert dias == ["Día 1 — 22 abr 2026", "Día 2 — 23 abr 2026"]
    # El marcador de cada grupo lleva la hora del vídeo, no la de una grabadora sin la fecha puesta
    r = Resultado("directo", [Colocacion(zoom, 0, 0.0), Colocacion(v0, 0, 1.0),
                              Colocacion(_con_fecha(SONIDOS[1], datetime(2008, 1, 1, 0, 30)), 1, 0.0),
                              Colocacion(v1, 1, 0.0)], [], 2)
    xml, _f, _n = xml_de_fichas([v0, v1, zoom, r.colocadas[2].ficha], "Faro", tmp_path, sincronia=r)
    texto = xml.read_text(encoding="utf-8")
    assert "Grupo 1 — 15:57" in texto and "00:19" not in texto


def test_crear_xml_rapido_aplica_derivados(tmp_path):
    from asistente.camaras import ajustar_derivados
    from asistente import crear_xml
    assert crear_xml.ajustar_derivados is ajustar_derivados
