import dataclasses
from pathlib import Path

import pytest

from asistente import pasos as motor
from asistente.pasos import Entorno, Paso, ResultadoPaso, ejecutar_pasos
from asistente.pasos.xml import PASO_XML
from asistente.trabajos import Cancelado

from test_montaje import ficha


class Ctx:
    def __init__(self, cancelar_en=None):
        self.incidencias, self.estados, self.cancelar_en, self.llamadas = [], [], cancelar_en, 0

    def progreso(self, hecho, total, texto):
        pass

    def incidencia(self, texto):
        self.incidencias.append(texto)

    def detalle(self, **campos):
        self.estados.append(campos["pasos"])

    def comprobar_cancelado(self):
        self.llamadas += 1
        if self.cancelar_en is not None and self.llamadas > self.cancelar_en:
            raise Cancelado()


def _entorno(tmp_path, fichas=None):
    fichas = fichas or [ficha("IMG_0001.MOV", "2026-11-10 10:00", camara="Apple iPhone 15", vfr=True),
                        ficha("C0001.MP4", "2026-11-10 10:05")]
    carpetas = {f.ruta: ("01_BRUTOS", "2026-11-10", f.camara) for f in fichas}
    return Entorno(proyecto=tmp_path, con=None, ffmpeg=None, ffprobe=None, fichas=fichas, carpetas=carpetas,
                   nombre="Boda", destino_xml=tmp_path / "XML")


def _paso(id_, hace=None, depende_de=()):
    def ejecutar(ctx, entorno, ajustes):
        if hace:
            return hace(entorno, ajustes)
        return ResultadoPaso(hechos=1)
    return Paso(id_, id_.upper(), "", depende_de, ejecutar)


def test_pasos_en_orden_y_solo_los_activos(tmp_path, monkeypatch):
    orden = []
    monkeypatch.setattr(motor, "PASOS", [
        _paso(n, lambda e, a, n=n: orden.append(n) or ResultadoPaso(hechos=1)) for n in ("a", "b", "c")])
    ctx = Ctx()
    resultados = ejecutar_pasos(ctx, _entorno(tmp_path), {"c": {"activo": True}, "a": {"activo": True},
                                                          "b": {"activo": False}})
    assert orden == ["a", "c"]
    assert set(resultados) == {"a", "c"}
    final = {p["id"]: p["estado"] for p in ctx.estados[-1]}
    assert final == {"a": "hecho", "b": "apagado", "c": "hecho"}


def test_paso_que_revienta_no_para_los_demas(tmp_path, monkeypatch):
    def revienta(e, a):
        raise RuntimeError("roto")
    monkeypatch.setattr(motor, "PASOS", [_paso("a", revienta), _paso("b")])
    ctx = Ctx()
    resultados = ejecutar_pasos(ctx, _entorno(tmp_path), {"a": {"activo": True}, "b": {"activo": True}})
    assert resultados["b"].hechos == 1
    assert resultados["a"].errores and "A" in ctx.incidencias[0]
    fallido = resultados["a"].datos["fallidos"][0]
    assert fallido["archivo"] is None and fallido["paso"] == "A" and "roto" in fallido["motivo"]
    assert "Empezar" in fallido["consejo"]
    assert {p["id"]: p["estado"] for p in ctx.estados[-1]} == {"a": "error", "b": "hecho"}


def test_dependencia_apagada_avisa(tmp_path, monkeypatch):
    monkeypatch.setattr(motor, "PASOS", [_paso("a"), _paso("b", depende_de=("a",))])
    ctx = Ctx()
    resultados = ejecutar_pasos(ctx, _entorno(tmp_path), {"a": {"activo": False}, "b": {"activo": True}})
    assert "b" not in resultados
    assert any("«B»" in i and "«A»" in i for i in ctx.incidencias)


def test_cancelar_entre_pasos(tmp_path, monkeypatch):
    hechos = []
    monkeypatch.setattr(motor, "PASOS", [_paso(n, lambda e, a, n=n: hechos.append(n) or ResultadoPaso())
                                         for n in ("a", "b")])
    with pytest.raises(Cancelado):
        ejecutar_pasos(Ctx(cancelar_en=1), _entorno(tmp_path), {"a": {"activo": True}, "b": {"activo": True}})
    assert hechos == ["a"]


def _convertir(entorno, ajustes):
    original = entorno.fichas[0]
    nueva = dataclasses.replace(original, ruta=entorno.proyecto / "Convertidos" / original.ruta.name, vfr=False)
    return ResultadoPaso(hechos=1, sustituciones={original.ruta: nueva})


def test_paso_xml_usa_sustituciones(tmp_path, monkeypatch):
    monkeypatch.setattr(motor, "PASOS", [_paso("cfr", _convertir), PASO_XML])
    entorno = _entorno(tmp_path)
    original = entorno.fichas[0].ruta
    resultados = ejecutar_pasos(Ctx(), entorno, {"cfr": {"activo": True}, "xml": {"activo": True}})
    xml = Path(resultados["xml"].datos["xml"])
    assert xml.name == "Boda — preparado — Premiere y DaVinci.xml"
    texto = xml.read_text(encoding="utf-8")
    assert "Convertidos/IMG_0001.MOV" in texto and str(original.as_posix()) not in texto
    nueva = entorno.fichas[0].ruta
    assert entorno.carpetas[nueva] == ("01_BRUTOS", "2026-11-10", "Apple iPhone 15")   # mismo bin
    assert entorno.sustituciones == {original: entorno.fichas[0]}


def test_paso_xml_respeta_stringouts_apagados(tmp_path, monkeypatch):
    monkeypatch.setattr(motor, "PASOS", [PASO_XML])
    r = ejecutar_pasos(Ctx(), _entorno(tmp_path), {"xml": {"activo": True, "dia": False, "camara": True}})
    assert r["xml"].datos["stringouts"] == 2      # un solo día: solo «Por cámara» (2 cámaras)


def test_paso_xml_sin_cambios_no_escribe_otro(tmp_path, monkeypatch):
    monkeypatch.setattr(motor, "PASOS", [PASO_XML])
    (tmp_path / "XML").mkdir()
    (tmp_path / "XML" / "Boda — rápido para empezar — Premiere y DaVinci.xml").write_text("x", encoding="utf-8")
    r = ejecutar_pasos(Ctx(), _entorno(tmp_path), {"xml": {"activo": True}})
    assert r["xml"].saltados == 1 and r["xml"].datos["xml"] is None
    assert "rápido" in r["xml"].datos["aviso"]
    assert len(list((tmp_path / "XML").iterdir())) == 1


def test_paso_xml_dos_veces_un_solo_preparado(tmp_path, monkeypatch):
    """Volver a preparar (p. ej. solo para proxies) no deja «preparado (2)», «(3)»…: importar dos duplica clips."""
    monkeypatch.setattr(motor, "PASOS", [_paso("cfr", _convertir), PASO_XML])
    for _ in range(2):
        resultados = ejecutar_pasos(Ctx(), _entorno(tmp_path), {"cfr": {"activo": True}, "xml": {"activo": True}})
    carpeta = Path(resultados["xml"].datos["xml"]).parent
    assert sorted(p.name for p in carpeta.iterdir() if "preparado" in p.name) == [
        "Boda — preparado — Final Cut y DaVinci.fcpxml", "Boda — preparado — Premiere y DaVinci.xml"]
