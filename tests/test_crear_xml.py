import os
import threading
import xml.etree.ElementTree as ET

import pytest

from asistente.crear_xml import crear_xml
from asistente.trabajos import Cancelado, ErrorParaUsuario
from asistente.xmeml import ruta_desde_pathurl


class Ctx:
    def __init__(self, cancelar_tras=None):
        self.pasos, self.avisos = [], []
        self.cancelar_tras = cancelar_tras

    def progreso(self, hecho, total, texto):
        self.pasos.append((hecho, total, texto))

    def incidencia(self, texto):
        self.avisos.append(texto)

    def comprobar_cancelado(self):
        if self.cancelar_tras is not None and len(self.pasos) > self.cancelar_tras:
            raise Cancelado()


def test_xml_de_carpeta_real(muestras, tmp_path):
    ctx = Ctx()
    r = crear_xml(ctx, muestras, tmp_path / "XML")
    assert r["clips"] == 5 and r["audios"] == 1 and r["fotos"] == 1
    assert any("roto.mp4" in a and "dañado" in a for a in ctx.avisos)
    assert "Leyendo 1 de 7" in [p[2] for p in ctx.pasos]  # la foto se cuenta sin leerla
    raiz = ET.parse(r["xml"]).getroot()
    rutas = [ruta_desde_pathurl(e.text) for e in raiz.iter("pathurl")]
    assert len(rutas) == 6 and all(ruta.exists() for ruta in rutas)
    assert ET.parse(r["fcpxml"]).getroot().tag == "fcpxml"
    assert r["carpeta"] == str(tmp_path / "XML")


def test_no_sobrescribe_otro_xml(muestras, tmp_path):
    primero = crear_xml(Ctx(), muestras, tmp_path)
    segundo = crear_xml(Ctx(), muestras, tmp_path)
    assert primero["xml"] != segundo["xml"]
    assert segundo["xml"].endswith("(2).xml")


def test_no_toca_el_origen(muestras, tmp_path):
    antes = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in muestras.rglob("*")}
    crear_xml(Ctx(), muestras, tmp_path)
    despues = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in muestras.rglob("*")}
    assert antes == despues


def test_destino_dentro_del_material(muestras):
    with pytest.raises(ErrorParaUsuario) as error:
        crear_xml(Ctx(), muestras, muestras / "XML")
    assert "dentro de la carpeta del material" in error.value.mensaje
    assert not (muestras / "XML").exists()


def test_sin_videos(tmp_path):
    (tmp_path / "material").mkdir()
    (tmp_path / "material" / "notas.txt").write_text("hola", encoding="utf-8")
    with pytest.raises(ErrorParaUsuario) as error:
        crear_xml(Ctx(), tmp_path / "material", tmp_path / "XML")
    assert error.value.mensaje == "No he encontrado vídeos en esta carpeta."
    assert not (tmp_path / "XML").exists() or not any((tmp_path / "XML").iterdir())


def test_cancelar(muestras, tmp_path):
    with pytest.raises(Cancelado):
        crear_xml(Ctx(cancelar_tras=2), muestras, tmp_path)
    assert not any(tmp_path.glob("*.xml"))


def test_un_fallo_inesperado_en_un_archivo_no_tumba_el_trabajo(muestras, tmp_path, monkeypatch):
    from asistente import crear_xml as modulo
    original = modulo.ficha_desde_ffprobe

    def fallo_en_uno(datos, ruta, mtime):
        if ruta.name == "n2997.mov":
            raise TypeError("dato inesperado")
        return original(datos, ruta, mtime)

    monkeypatch.setattr(modulo, "ficha_desde_ffprobe", fallo_en_uno)
    ctx = Ctx()
    r = crear_xml(ctx, muestras, tmp_path)
    assert r["clips"] == 4
    assert any("n2997.mov" in a for a in ctx.avisos)


def test_fotos_no_pasan_por_ffprobe(tmp_path, muestras):
    material = tmp_path / "material"
    material.mkdir()
    import shutil
    shutil.copy2(muestras / "h25.mp4", material / "h25.mp4")
    (material / "IMG_0001.CR3").write_bytes(b"RAW que ffprobe no entiende" * 10)
    ctx = Ctx()
    r = crear_xml(ctx, material, tmp_path / "XML")
    assert r["fotos"] == 1 and ctx.avisos == []


def test_no_crea_nada_si_el_destino_cae_en_el_material(tmp_path):
    from asistente.salida import carpeta_xml
    documentos = tmp_path / "documentos"
    assert carpeta_xml() == documentos / "Asistente de montaje" / "XML"
    assert not documentos.exists()  # calcular la ruta no crea carpetas
    with pytest.raises(ErrorParaUsuario) as error:
        crear_xml(Ctx(), tmp_path, carpeta_xml())
    assert "subcarpeta" in error.value.mensaje
    assert not documentos.exists()
