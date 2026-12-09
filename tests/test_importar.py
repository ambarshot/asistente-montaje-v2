import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote

import pytest

from ayudas import Ctx, huella_carpeta
from asistente import bd, importar as modulo
from asistente.copia import DiscoLleno, FalloCopia
from asistente.importar import importar
from asistente.plan_importacion import analizar
from asistente.plantillas import cargar_plantillas
from asistente.proyecto import abrir_proyecto, crear_proyecto
from asistente.trabajos import Cancelado, ErrorParaUsuario


def _preparar(rodaje, tmp_path, modo="copiar", copia=None, origen=None):
    proyecto = crear_proyecto(tmp_path / "proyectos", "Corto", "cortometraje", cargar_plantillas()["dia_camara"])
    resultado = analizar(Ctx(), proyecto, [origen or rodaje], modo, copia)
    return proyecto, resultado["importacion"]


def _filas(proyecto, importacion):
    con = bd.abrir_bd(proyecto)
    try:
        return [dict(f) for f in con.execute("SELECT * FROM archivos WHERE importacion_id = ? ORDER BY id",
                                             (importacion,))]
    finally:
        con.close()


def _estado(proyecto, importacion):
    con = bd.abrir_bd(proyecto)
    try:
        return con.execute("SELECT estado FROM importaciones WHERE id = ?", (importacion,)).fetchone()[0]
    finally:
        con.close()


def _pathurls(ruta_xml: Path) -> list[Path]:
    raiz = ET.parse(ruta_xml).getroot()
    return [Path(unquote(p.text.removeprefix("file://localhost/"))) for p in raiz.iter("pathurl")]


def test_importa_y_verifica_todo(rodaje, tmp_path):
    proyecto, imp = _preparar(rodaje, tmp_path)
    resultado = importar(Ctx(), proyecto, imp)
    filas = _filas(proyecto, imp)
    copiadas = [f for f in filas if f["estado"] == "verificado"]
    assert copiadas and all(f["estado"] in ("verificado", "repetido") for f in filas)
    for f in copiadas:
        assert (proyecto / f["destino"]).read_bytes() == Path(f["origen"]).read_bytes()
        assert f["huella"]
    assert (proyecto / "Material/2026-11-10/Sony ILME-FX3/C0001M01.XML").is_file()
    assert (proyecto / "Revisar/Corto desordenado ñ/roto.mp4").is_file()
    assert resultado["verificados"] == len(copiadas) and resultado["errores"] == 0 and resultado["repetidos"] == 1
    assert Path(resultado["informe_html"]).is_file() and Path(resultado["informe_csv"]).is_file()
    assert _estado(proyecto, imp) == "terminada"
    assert abrir_proyecto(proyecto)["pendiente"] is None
    assert not list(proyecto.rglob("*.parte"))


def test_xml_apunta_a_las_copias(rodaje, tmp_path):
    proyecto, imp = _preparar(rodaje, tmp_path)
    resultado = importar(Ctx(), proyecto, imp)
    xml = Path(resultado["xml"])
    assert xml.parent == proyecto / "XML" and xml.name == "Corto — rápido para empezar — Premiere y DaVinci.xml"
    assert Path(resultado["fcpxml"]).is_file()
    rutas = _pathurls(xml)
    assert rutas and all(r.is_file() for r in rutas)
    assert all(str(r).startswith(str(proyecto / "Material")) for r in rutas)
    texto = xml.read_text(encoding="utf-8")
    assert "Sony ILME-FX3 2" in texto  # bins con el nombre de la carpeta de cámara


def test_cancelar_y_continuar(rodaje, tmp_path, monkeypatch):
    proyecto, imp = _preparar(rodaje, tmp_path)
    real = modulo.copiar_verificado
    llamadas, cancelar = [], [True]

    def espia(origen, destinos, avance, cancelado, **kw):
        llamadas.append(Path(origen))
        if len(llamadas) == 3 and cancelar[0]:
            cancelar[0] = False
            raise Cancelado()
        return real(origen, destinos, avance, cancelado, **kw)

    monkeypatch.setattr(modulo, "copiar_verificado", espia)
    with pytest.raises(Cancelado):
        importar(Ctx(), proyecto, imp)
    assert _estado(proyecto, imp) == "cancelada" and abrir_proyecto(proyecto)["pendiente"] == imp
    hechos = {Path(f["origen"]) for f in _filas(proyecto, imp) if f["estado"] == "verificado"}
    assert len(hechos) == 2
    llamadas.clear()
    importar(Ctx(), proyecto, imp)
    assert not hechos & set(llamadas)  # lo verificado no se vuelve a copiar
    assert all(f["estado"] in ("verificado", "repetido") for f in _filas(proyecto, imp))


def test_interrumpida_por_cierre(rodaje, tmp_path):
    proyecto, imp = _preparar(rodaje, tmp_path)
    con = bd.abrir_bd(proyecto)
    with con:
        con.execute("UPDATE importaciones SET estado = 'en_marcha' WHERE id = ?", (imp,))
    con.close()
    resto = proyecto / "Material/2026-11-10/Sony ILME-FX3/C0001.MP4.parte"
    resto.parent.mkdir(parents=True)
    resto.write_bytes(b"a medias")
    importar(Ctx(), proyecto, imp)
    assert not resto.exists() and (proyecto / "Material/2026-11-10/Sony ILME-FX3/C0001.MP4").is_file()
    assert _estado(proyecto, imp) == "terminada"


def test_destino_ya_copiado_se_verifica_sin_copiar(rodaje, tmp_path, monkeypatch):
    proyecto, imp = _preparar(rodaje, tmp_path)
    clip = proyecto / "Material/2026-11-10/Sony ILME-FX3/C0001.MP4"
    clip.parent.mkdir(parents=True)
    shutil.copy2(rodaje / "Tarjeta A/PRIVATE/M4ROOT/CLIP/C0001.MP4", clip)  # p. ej. copiado antes de un apagón
    llamadas = []
    real = modulo.copiar_verificado
    monkeypatch.setattr(modulo, "copiar_verificado",
                        lambda o, d, a, c, **kw: llamadas.append(Path(o)) or real(o, d, a, c, **kw))
    importar(Ctx(), proyecto, imp)
    assert rodaje / "Tarjeta A/PRIVATE/M4ROOT/CLIP/C0001.MP4" not in llamadas


def test_disco_lleno_para_y_reanuda(rodaje, tmp_path, monkeypatch):
    proyecto, imp = _preparar(rodaje, tmp_path)
    real = modulo.copiar_verificado
    llamadas = []

    def lleno_al_cuarto(origen, destinos, avance, cancelado, **kw):
        llamadas.append(origen)
        if len(llamadas) == 4:
            raise DiscoLleno("No space left on device")
        return real(origen, destinos, avance, cancelado, **kw)

    monkeypatch.setattr(modulo, "copiar_verificado", lleno_al_cuarto)
    with pytest.raises(ErrorParaUsuario, match="No queda espacio"):
        importar(Ctx(), proyecto, imp)
    filas = _filas(proyecto, imp)
    assert sum(f["estado"] == "verificado" for f in filas) == 3
    assert _estado(proyecto, imp) == "interrumpida"
    monkeypatch.setattr(modulo, "copiar_verificado", real)
    importar(Ctx(), proyecto, imp)
    assert _estado(proyecto, imp) == "terminada"


def test_error_de_lectura_sigue(rodaje, tmp_path, monkeypatch):
    proyecto, imp = _preparar(rodaje, tmp_path)
    real = modulo.copiar_verificado

    def falla_el_wav(origen, destinos, avance, cancelado, **kw):
        if Path(origen).suffix == ".WAV":
            raise FalloCopia("lectura", "sector dañado")
        return real(origen, destinos, avance, cancelado, **kw)

    monkeypatch.setattr(modulo, "copiar_verificado", falla_el_wav)
    ctx = Ctx()
    resultado = importar(ctx, proyecto, imp)
    wav = next(f for f in _filas(proyecto, imp) if f["origen"].endswith(".WAV"))
    assert wav["estado"] == "error" and "leer" in wav["incidencia"]
    assert resultado["errores"] == 1 and resultado["verificados"] > 5
    assert any("ZOOM0001.WAV" in i for i in ctx.incidencias)


def test_tarjeta_desconectada(rodaje, tmp_path):
    origen = tmp_path / "Tarjeta"
    shutil.copytree(rodaje / "Tarjeta A", origen)
    proyecto, imp = _preparar(rodaje, tmp_path, origen=origen)
    shutil.rmtree(origen)
    with pytest.raises(ErrorParaUsuario, match="No encuentro"):
        importar(Ctx(), proyecto, imp)
    assert _estado(proyecto, imp) == "interrumpida"


def test_copia_de_seguridad_identica(rodaje, tmp_path):
    copia = tmp_path / "Disco de copia"
    proyecto, imp = _preparar(rodaje, tmp_path, copia=copia)
    importar(Ctx(), proyecto, imp)
    for f in _filas(proyecto, imp):
        if f["estado"] == "verificado":
            assert (copia / "Corto" / f["destino"]).read_bytes() == (proyecto / f["destino"]).read_bytes()


def test_donde_esta_solo_xml(rodaje, tmp_path):
    proyecto, imp = _preparar(rodaje, tmp_path, modo="donde_esta")
    resultado = importar(Ctx(), proyecto, imp)
    assert not (proyecto / "Material").exists() or not any((proyecto / "Material").iterdir())
    rutas = _pathurls(Path(resultado["xml"]))
    assert rutas and all(str(r).startswith(str(rodaje)) for r in rutas)
    assert _estado(proyecto, imp) == "terminada"
    assert "no muevas ni renombres" in Path(resultado["informe_html"]).read_text(encoding="utf-8")


def test_segunda_importacion_xml_con_todo(rodaje, tmp_path):
    proyecto = crear_proyecto(tmp_path / "p", "Corto", "reel", cargar_plantillas()["dia_camara"])
    primera = analizar(Ctx(), proyecto, [rodaje / "Tarjeta A"], "copiar", None)["importacion"]
    importar(Ctx(), proyecto, primera)
    segunda = analizar(Ctx(), proyecto, [rodaje / "Móvil Ana"], "copiar", None)["importacion"]
    resultado = importar(Ctx(), proyecto, segunda)
    nombres = {r.name for r in _pathurls(Path(resultado["xml"]))}
    assert {"C0001.MP4", "IMG_0001.MOV"} <= nombres
    assert Path(resultado["xml"]).name == "Corto — rápido para empezar — Premiere y DaVinci (2).xml"


def test_sin_crear_xml(rodaje, tmp_path):
    proyecto, imp = _preparar(rodaje, tmp_path)
    resultado = importar(Ctx(), proyecto, imp, crear_xml=False)
    assert resultado["xml"] is None and not list((proyecto / "XML").iterdir())


def test_no_toca_el_origen(rodaje, tmp_path):
    antes = huella_carpeta(rodaje)
    proyecto, imp = _preparar(rodaje, tmp_path, copia=tmp_path / "copia")
    importar(Ctx(), proyecto, imp)
    assert huella_carpeta(rodaje) == antes


def test_informe_lleva_lo_visto_al_analizar(rodaje, tmp_path):
    proyecto, imp = _preparar(rodaje, tmp_path)
    texto = Path(importar(Ctx(), proyecto, imp)["informe_html"]).read_text(encoding="utf-8")
    assert "archivos del sistema que no son material" in texto
    assert texto.count("roto.mp4") >= 2  # en «Cosas a revisar» y en la tabla


def test_progreso_dice_archivo_y_fase(rodaje, tmp_path):
    proyecto, imp = _preparar(rodaje, tmp_path)
    ctx = Ctx()
    importar(ctx, proyecto, imp)
    assert any(t.startswith("Copiando «C0001.MP4»") for t in ctx.textos)
    assert any(t.startswith("Verificando «C0001.MP4»") for t in ctx.textos)
    assert any("Archivo 1 de " in t for t in ctx.textos)


def test_fallidos_con_consejo(rodaje, tmp_path, monkeypatch):
    proyecto, imp = _preparar(rodaje, tmp_path)
    real = modulo.copiar_verificado

    def falla_el_wav(origen, destinos, avance, cancelado, **kw):
        if Path(origen).suffix == ".WAV":
            raise FalloCopia("lectura", "sector dañado")
        return real(origen, destinos, avance, cancelado, **kw)

    monkeypatch.setattr(modulo, "copiar_verificado", falla_el_wav)
    resultado = importar(Ctx(), proyecto, imp)
    [fallo] = resultado["fallidos"]
    assert fallo["archivo"] == "ZOOM0001.WAV"
    assert fallo["original"].endswith("ZOOM0001.WAV") and "sector dañado" in fallo["motivo"]
    assert "No formatees" in fallo["consejo"] and "ZOOM0001.WAV" in fallo["consejo"]
    assert "No formatees la tarjeta" in Path(resultado["informe_html"]).read_text(encoding="utf-8")


def test_sin_fallidos_lista_vacia(rodaje, tmp_path):
    proyecto, imp = _preparar(rodaje, tmp_path)
    assert importar(Ctx(), proyecto, imp)["fallidos"] == []


def test_si_falla_el_original_se_copia_su_repetido(rodaje, tmp_path, monkeypatch):
    proyecto, imp = _preparar(rodaje, tmp_path)
    filas = _filas(proyecto, imp)
    repetido = next(f for f in filas if f["estado"] == "repetido" and f["clase"] != "auxiliar"
                    and any(o["id"] == f["repetido_de"] for o in filas))
    original = next(o for o in filas if o["id"] == repetido["repetido_de"])
    real = modulo.copiar_verificado

    def falla_el_original(origen, destinos, avance, cancelado, **kw):
        if str(origen) == original["origen"]:
            raise FalloCopia("lectura", "sector dañado")
        return real(origen, destinos, avance, cancelado, **kw)

    monkeypatch.setattr(modulo, "copiar_verificado", falla_el_original)
    resultado = importar(Ctx(), proyecto, imp)
    assert resultado["fallidos"] == []
    assert (proyecto / original["destino"]).is_file()
    despues = {f["id"]: f for f in _filas(proyecto, imp)}
    assert despues[repetido["id"]]["estado"] == "verificado"
    assert despues[original["id"]]["estado"] == "repetido"
    assert "copia idéntica" in despues[original["id"]]["incidencia"]


def _bin(raiz, *nombres):
    actual = raiz.find("project/children")
    for nombre in nombres:
        actual = next(b for b in actual.findall("bin") if b.findtext("name") == nombre).find("children")
    return actual


def test_bins_del_xml_siguen_la_plantilla(rodaje, tmp_path):
    proyecto = crear_proyecto(tmp_path / "proyectos", "Corto", "cortometraje", cargar_plantillas()["ficcion"])
    imp = analizar(Ctx(), proyecto, [rodaje], "copiar", None)["importacion"]
    resultado = importar(Ctx(), proyecto, imp)
    raiz = ET.parse(resultado["xml"]).getroot()
    nombres = [b.findtext("name") for b in raiz.find("project/children").findall("bin")]
    assert nombres[-1] == "Secuencias"
    assert {"01_BRUTOS", "02_SONIDO", "03_FOTOS", "05_DOCUMENTOS", "06_PROYECTOS"} <= set(nombres)
    assert _bin(raiz, "01_BRUTOS", "2026-11-10", "Sony ILME-FX3").find("clip") is not None
    assert _bin(raiz, "02_SONIDO", "DIRECTO", "2026-11-10").find("bin") is not None
    assert [s.findtext("name") for s in _bin(raiz, "02_SONIDO", "MUSICA")] == ["(vacío) MUSICA, puedes borrarla"]
    assert _bin(raiz, "Secuencias", "00_Stringouts").find("sequence") is not None


def test_bins_donde_esta_siguen_la_plantilla(rodaje, tmp_path):
    proyecto = crear_proyecto(tmp_path / "proyectos", "Corto", "cortometraje", cargar_plantillas()["ficcion"])
    imp = analizar(Ctx(), proyecto, [rodaje], "donde_esta", None)["importacion"]
    raiz = ET.parse(importar(Ctx(), proyecto, imp)["xml"]).getroot()
    assert _bin(raiz, "01_BRUTOS", "2026-11-10", "Sony ILME-FX3").find("clip") is not None
