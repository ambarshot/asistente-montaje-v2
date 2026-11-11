import json
from pathlib import PurePosixPath

import pytest

from asistente import plantillas as P


def test_por_defecto_destinos():
    p = P.cargar_plantillas()[P.PLANTILLA_POR_DEFECTO]
    assert p.de_serie
    assert p.carpeta_para("video", "2026-11-10", "Sony ILME-FX3", "Tarjeta A") == \
        PurePosixPath("Material/2026-11-10/Sony ILME-FX3")
    assert p.carpeta_para("audio", "2026-11-10", "Zoom F6", "X") == PurePosixPath("Material/2026-11-10/Zoom F6")
    assert p.carpeta_para("documento", "2026-11-10", "c", "t") == PurePosixPath("Documentos")
    assert p.carpeta_para("revisar", "2026-11-10", "c", "Tarjeta A") == PurePosixPath("Revisar/Tarjeta A")
    assert p.carpetas_a_crear() == ["Documentos", "Material"]


def test_seis_de_serie_cargan():
    todas = P.cargar_plantillas()
    assert set(todas) == {"dia_camara", "ficcion", "reel", "videoclip", "evento", "entrevista"}
    for p in todas.values():
        assert P.validar(p.a_dict()) == []
        assert set(p.destinos) == set(P.CLASES_PLANTILLA)


def test_carpeta_para_limpia_nombres():
    p = P.cargar_plantillas()[P.PLANTILLA_POR_DEFECTO]
    assert p.carpeta_para("video", "2026-11-10", "Sony: FX3?", "t") == PurePosixPath("Material/2026-11-10/Sony FX3")
    assert p.carpeta_para("video", "", "", "t") == PurePosixPath("Material/Sin fecha/Sin cámara")


def test_clase_sin_destino_usa_revisar():
    p = P.Plantilla(id="x", nombre="X", descripcion="", destinos={"revisar": "Otros"}, carpetas=[])
    assert p.carpeta_para("foto", "d", "c", "t") == PurePosixPath("Otros")


@pytest.mark.parametrize("cambio, error", [
    ({"nombre": ""}, "nombre"),
    ({"destinos": {"video": "C:/Material"}}, "absoluta"),
    ({"destinos": {"video": "/Material"}}, "absoluta"),
    ({"destinos": {"video": "Material/../.."}}, ".."),
    ({"destinos": {"video": "Material/{fecha}"}}, "{fecha}"),
    ({"destinos": {"video": "XML/{dia}"}}, "XML"),
    ({"destinos": {"audio": "_asistente"}}, "_asistente"),
    ({"carpetas": ["Informes"]}, "Informes"),
])
def test_validar_errores(cambio, error):
    datos = P.cargar_plantillas()["reel"].a_dict()
    datos.update({k: v for k, v in cambio.items() if k != "destinos"})
    datos["destinos"].update(cambio.get("destinos", {}))
    errores = P.validar(datos)
    assert errores and any(error in e for e in errores), errores


def test_destino_vacio_se_rellena():
    p = P.guardar_plantilla({"nombre": "Mía", "destinos": {"video": "Brutos/{camara}", "audio": ""}, "carpetas": []})
    assert p.destinos["audio"] == "Material/{dia}/{camara}"
    assert p.destinos["video"] == "Brutos/{camara}"


def test_guardar_y_cargar_propia(datos_temporales):
    p = P.guardar_plantilla({"nombre": "Mi corto ñ", "descripcion": "d",
                             "destinos": {"video": "BRUTOS/{dia}/{camara}"}, "carpetas": ["GUION"]})
    assert not p.de_serie
    assert (datos_temporales / "plantillas" / f"{p.id}.json").is_file()
    cargada = P.cargar_plantillas()[p.id]
    assert cargada.nombre == "Mi corto ñ" and cargada.carpetas == ["GUION"]
    # «Revisar» solo se crea si algo va dentro; los destinos vacíos toman los de la plantilla por defecto.
    assert cargada.carpetas_a_crear() == ["BRUTOS", "Documentos", "GUION", "Material"]


def test_guardar_invalida_lanza():
    with pytest.raises(P.PlantillaNoValida) as e:
        P.guardar_plantilla({"nombre": "", "destinos": {}})
    assert e.value.errores


def test_editar_de_serie_crea_copia():
    datos = P.cargar_plantillas()["reel"].a_dict()
    datos["destinos"]["video"] = "VIDEO/{camara}"
    p = P.guardar_plantilla(datos)
    assert p.id != "reel"
    assert P.cargar_plantillas()["reel"].destinos["video"] == "01_VIDEO/{dia}/{camara}"


def test_guardar_otra_vez_la_propia_la_actualiza():
    p = P.guardar_plantilla({"nombre": "Mía", "destinos": {}})
    datos = p.a_dict()
    datos["destinos"]["video"] = "Otra/{camara}"
    p2 = P.guardar_plantilla(datos)
    assert p2.id == p.id
    assert P.cargar_plantillas()[p.id].destinos["video"] == "Otra/{camara}"


def test_plantilla_rota_se_salta(datos_temporales):
    carpeta = datos_temporales / "plantillas"
    carpeta.mkdir(parents=True)
    (carpeta / "rota.json").write_text("{no es json", encoding="utf-8")
    (carpeta / "mala.json").write_text(json.dumps({"id": "mala", "nombre": "", "destinos": {}}), encoding="utf-8")
    todas = P.cargar_plantillas()
    assert "rota" not in todas and "mala" not in todas and "reel" in todas


def test_borrar_solo_propias():
    p = P.guardar_plantilla({"nombre": "Para borrar", "destinos": {}})
    P.borrar_plantilla(p.id)
    assert p.id not in P.cargar_plantillas()
    with pytest.raises(P.PlantillaNoValida):
        P.borrar_plantilla("reel")


def test_plantilla_por_tipo():
    from asistente.proyecto import TIPOS_TRABAJO
    assert set(P.PLANTILLA_POR_TIPO) == set(TIPOS_TRABAJO)
    serie = P.cargar_plantillas()
    assert all(id_ in serie for id_ in P.PLANTILLA_POR_TIPO.values())
    assert P.PLANTILLA_POR_TIPO["cortometraje"] == "ficcion"
    assert P.PLANTILLA_POR_TIPO["reel"] == "reel"


def test_bins_fijos_de_la_plantilla():
    ficcion = P.cargar_plantillas()["ficcion"]
    bins = ficcion.bins_fijos()
    for esperado in [("01_BRUTOS",), ("02_SONIDO", "DIRECTO"), ("03_FOTOS",), ("05_DOCUMENTOS",),
                     ("02_SONIDO", "MUSICA"), ("06_PROYECTOS",)]:
        assert esperado in bins
    assert not any(b[0] == "99_OTROS" for b in bins)  # «revisar» no es un bin de montaje
    assert ("Material",) in P.cargar_plantillas()["dia_camara"].bins_fijos()
