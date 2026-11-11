import builtins
import errno
import os
from pathlib import Path

import pytest

from ayudas import huella_carpeta
from asistente import copia
from asistente.copia import DiscoLleno, FalloCopia, copiar_verificado, huella_archivo, leer_sin_cache
from asistente.trabajos import Cancelado


@pytest.fixture
def origen(tmp_path):
    ruta = tmp_path / "origen" / "Tarjeta ñ" / "C0001.MP4"
    ruta.parent.mkdir(parents=True)
    ruta.write_bytes(os.urandom(1024 * 1024 + 3))
    os.utime(ruta, ns=(1_700_000_000_000_000_000, 1_700_000_000_123_456_700))
    return ruta


def _sin_partes(carpeta: Path):
    return not list(carpeta.rglob("*.parte"))


def test_copia_identica_y_fecha(origen, tmp_path):
    destino = tmp_path / "proyecto" / "Material" / "C0001.MP4"
    avances = []
    huella = copiar_verificado(origen, [destino], avances.append, lambda: False)
    assert destino.read_bytes() == origen.read_bytes()
    assert destino.stat().st_mtime_ns == origen.stat().st_mtime_ns
    assert huella == huella_archivo(origen) and sum(avances) == origen.stat().st_size
    assert _sin_partes(tmp_path)


def test_dos_destinos_lectura_unica(origen, tmp_path, monkeypatch):
    aperturas = []
    abrir = builtins.open

    def espia(ruta, modo="r", *a, **k):
        aperturas.append((Path(ruta), modo))
        return abrir(ruta, modo, *a, **k)

    monkeypatch.setattr(copia, "open", espia, raising=False)
    destinos = [tmp_path / "proyecto" / "C0001.MP4", tmp_path / "copia" / "C0001.MP4"]
    copiar_verificado(origen, destinos, lambda n: None, lambda: False)
    assert [m for r, m in aperturas if r == origen] == ["rb"]
    assert all(d.read_bytes() == origen.read_bytes() for d in destinos)


def test_verificacion_falla(origen, tmp_path, monkeypatch):
    monkeypatch.setattr(copia, "leer_sin_cache", lambda ruta, *a: "0" * 16)
    destino = tmp_path / "proyecto" / "C0001.MP4"
    with pytest.raises(FalloCopia) as error:
        copiar_verificado(origen, [destino], lambda n: None, lambda: False)
    assert error.value.fase == "verificacion"
    assert not destino.exists() and _sin_partes(tmp_path)


def test_disco_lleno(origen, tmp_path, monkeypatch):
    abrir = builtins.open

    class Lleno:
        def __init__(self, f):
            self.f = f

        def write(self, datos):
            raise OSError(errno.ENOSPC, "No space left on device")

        def __getattr__(self, nombre):
            return getattr(self.f, nombre)

    def falso(ruta, modo="r", *a, **k):
        f = abrir(ruta, modo, *a, **k)
        return Lleno(f) if "w" in modo else f

    monkeypatch.setattr(copia, "open", falso, raising=False)
    destino = tmp_path / "proyecto" / "C0001.MP4"
    with pytest.raises(DiscoLleno):
        copiar_verificado(origen, [destino], lambda n: None, lambda: False)
    assert not destino.exists() and _sin_partes(tmp_path)


def test_cancelar_limpia(origen, tmp_path):
    destino = tmp_path / "proyecto" / "C0001.MP4"
    with pytest.raises(Cancelado):
        copiar_verificado(origen, [destino], lambda n: None, lambda: True)
    assert not destino.exists() and _sin_partes(tmp_path)


def test_sin_cache_igual_que_normal(tmp_path):
    ruta = tmp_path / "grande.bin"
    ruta.write_bytes(os.urandom(20 * 1024 * 1024 + 3))
    assert leer_sin_cache(ruta) == huella_archivo(ruta) == huella_archivo(ruta, sin_cache=True)


def test_sin_cache_archivo_vacio(tmp_path):
    ruta = tmp_path / "vacio.bin"
    ruta.write_bytes(b"")
    assert leer_sin_cache(ruta) == huella_archivo(ruta)


def test_destino_existente_no_se_pisa(origen, tmp_path):
    destino = tmp_path / "proyecto" / "C0001.MP4"
    destino.parent.mkdir(parents=True)
    destino.write_bytes(b"otro clip")
    with pytest.raises(FalloCopia) as error:
        copiar_verificado(origen, [destino], lambda n: None, lambda: False)
    assert error.value.fase == "escritura" and destino.read_bytes() == b"otro clip"


def test_error_de_lectura(tmp_path):
    with pytest.raises(FalloCopia) as error:
        copiar_verificado(tmp_path / "no existe.MP4", [tmp_path / "d.MP4"], lambda n: None, lambda: False)
    assert error.value.fase == "lectura" and _sin_partes(tmp_path)


def test_origen_intacto(origen, tmp_path):
    antes = huella_carpeta(origen.parent)
    copiar_verificado(origen, [tmp_path / "p" / "a.MP4", tmp_path / "c" / "a.MP4"], lambda n: None, lambda: False)
    assert huella_carpeta(origen.parent) == antes


@pytest.mark.skipif(os.name != "nt", reason="solo Windows")
def test_lectura_sin_cache_de_windows_funciona(tmp_path):
    ruta = tmp_path / "grande.bin"
    ruta.write_bytes(os.urandom(9 * 1024 * 1024 + 511))
    assert copia._huella_sin_cache_windows(ruta) == huella_archivo(ruta)


def test_avisa_de_la_fase(origen, tmp_path):
    fases = []
    copiar_verificado(origen, [tmp_path / "d" / "C0001.MP4"], lambda n: None, lambda: False, fase=fases.append)
    assert fases == ["copiando", "verificando"]


@pytest.mark.parametrize("sin_cache", [False, True])
def test_huella_se_puede_cancelar(origen, sin_cache):
    with pytest.raises(Cancelado):
        huella_archivo(origen, sin_cache=sin_cache, cancelado=lambda: True)
    assert huella_archivo(origen, sin_cache=sin_cache, cancelado=lambda: False) == huella_archivo(origen)
