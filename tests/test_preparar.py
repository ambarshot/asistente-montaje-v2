import hashlib
import importlib.util
import zipfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("preparar", RAIZ / "scripts" / "preparar_herramientas.py")
preparar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preparar)


def test_sha256_de(tmp_path):
    f = tmp_path / "a.bin"
    f.write_bytes(b"hola")
    assert preparar.sha256_de(f) == hashlib.sha256(b"hola").hexdigest()


def test_descarga_en_cache_no_vuelve_a_bajar(tmp_path, monkeypatch):
    f = tmp_path / "a.bin"
    f.write_bytes(b"hola")
    monkeypatch.setattr(preparar.urllib.request, "urlopen", lambda *a, **k: pytest.fail("no debía descargar"))
    assert preparar.descargar("http://x", f, hashlib.sha256(b"hola").hexdigest()) == f


def test_descarga_con_huella_mala_para(tmp_path, monkeypatch):
    class Resp:
        def __init__(self):
            self.datos = [b"malo", b""]

        def read(self, n):
            return self.datos.pop(0)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(preparar.urllib.request, "urlopen", lambda *a, **k: Resp())
    destino = tmp_path / "a.bin"
    with pytest.raises(preparar.HuellaIncorrecta):
        preparar.descargar("http://x", destino, "0" * 64)
    assert not destino.exists()


def test_extraer_ffmpeg(tmp_path):
    z = tmp_path / "ff.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("ffmpeg-x/bin/ffmpeg.exe", b"F")
        zf.writestr("ffmpeg-x/bin/ffprobe.exe", b"P")
        zf.writestr("ffmpeg-x/bin/ffplay.exe", b"N")
        zf.writestr("ffmpeg-x/bin/avcodec-62.dll", b"D")
        zf.writestr("ffmpeg-x/LICENSE.txt", b"GNU GENERAL PUBLIC LICENSE")
        zf.writestr("ffmpeg-x/include/x.h", b"")
    tools, licencias = tmp_path / "tools", tmp_path / "licencias"
    preparar.extraer_ffmpeg(z, tools, licencias)
    assert sorted(p.name for p in tools.iterdir()) == ["avcodec-62.dll", "ffmpeg.exe", "ffprobe.exe"]
    assert (licencias / "GPL-3.0.txt").read_bytes() == b"GNU GENERAL PUBLIC LICENSE"
