import os

import pytest

from asistente import inventario
from asistente.trabajos import Cancelado


class CtxFalso:
    def __init__(self, cancelar_en=None):
        self.avisos = []
        self.pasos = []
        self.cancelar_en = cancelar_en

    def progreso(self, hecho, total, texto):
        self.pasos.append((hecho, total, texto))

    def comprobar_cancelado(self):
        if self.cancelar_en is not None and len(self.pasos) >= self.cancelar_en:
            raise Cancelado()

    def incidencia(self, texto):
        self.avisos.append(texto)


@pytest.fixture
def tarjeta(tmp_path):
    raiz = tmp_path / "Tarjeta Año 2º"
    (raiz / "PRIVATE" / "M4ROOT" / "CLIP").mkdir(parents=True)
    (raiz / "PRIVATE" / "M4ROOT" / "CLIP" / "C0001.MP4").write_bytes(b"v" * 100)
    (raiz / "PRIVATE" / "M4ROOT" / "CLIP" / "C0002.mov").write_bytes(b"v" * 50)
    (raiz / "ZOOM0001.WAV").write_bytes(b"a" * 30)
    (raiz / "foto ñ.JPG").write_bytes(b"f" * 7)
    (raiz / "notas.txt").write_bytes(b"t" * 3)
    return raiz


def test_cuenta_por_tipo(tarjeta):
    ctx = CtxFalso()
    r = inventario.revisar_carpeta(ctx, tarjeta)
    assert r["archivos"] == 5
    assert r["bytes"] == 190
    assert r["por_tipo"] == {
        "video": {"archivos": 2, "bytes": 150},
        "audio": {"archivos": 1, "bytes": 30},
        "foto": {"archivos": 1, "bytes": 7},
        "otros": {"archivos": 1, "bytes": 3},
    }
    assert ctx.pasos[0] == (0, None, "Buscando archivos…")
    assert ctx.pasos[-1] == (5, 5, "Revisando 5 de 5")


def test_no_modifica_nada(tarjeta):
    antes = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tarjeta.rglob("*") if p.is_file()}
    inventario.revisar_carpeta(CtxFalso(), tarjeta)
    despues = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tarjeta.rglob("*") if p.is_file()}
    assert antes == despues


def test_subcarpeta_sin_permiso_es_incidencia(tarjeta, monkeypatch):
    real = os.scandir

    def scandir(ruta):
        if str(ruta).endswith("M4ROOT"):
            raise PermissionError(13, "Acceso denegado", str(ruta))
        return real(ruta)

    monkeypatch.setattr(inventario.os, "scandir", scandir)
    ctx = CtxFalso()
    r = inventario.revisar_carpeta(ctx, tarjeta)
    assert r["archivos"] == 3
    assert len(ctx.avisos) == 1
    assert ctx.avisos[0].startswith("No he podido leer la carpeta")
    assert "M4ROOT" in ctx.avisos[0]


def test_se_puede_cancelar(tarjeta):
    with pytest.raises(Cancelado):
        inventario.revisar_carpeta(CtxFalso(cancelar_en=2), tarjeta)


def test_union_ntfs_en_bucle_es_incidencia(tmp_path):
    """Una «unión» NTFS que apunta a su carpeta padre no debe tumbar la revisión."""
    _winapi = pytest.importorskip("_winapi")
    raiz = tmp_path / "Tarjeta"
    (raiz / "DCIM").mkdir(parents=True)
    (raiz / "DCIM" / "C0001.MP4").write_bytes(b"v" * 10)
    _winapi.CreateJunction(str(raiz), str(raiz / "DCIM" / "bucle"))
    ctx = CtxFalso()
    resultado = inventario.revisar_carpeta(ctx, raiz)
    assert resultado["por_tipo"]["video"]["archivos"] == 1
    assert any("bucle" in aviso for aviso in ctx.avisos)


@pytest.mark.parametrize("nombre", ["00001.MTS", "C0001.MXF", "a.MOV", "a.mp4", "a.M4V", "a.mpg", "a.mpeg",
                                    "a.3gp", "a.m2ts", "a.webm", "a.wmv", "a.MOD", "a.ts"])
def test_formatos_de_video_reconocidos(nombre):
    assert inventario.tipo_de(nombre) == "video"
