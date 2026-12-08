"""Descargas de la primera vez (modelo de voz, DLL de NVIDIA): reanudables y comprobadas."""

import hashlib
import http.server
import threading
import zipfile
from functools import partial

import pytest

from ayudas import Ctx
from asistente.descargas import Archivo, ErrorDescarga, descargar, descargar_varios, extraer
from asistente.trabajos import Cancelado

DATOS = bytes(range(256)) * 20000  # ~5 MB


class _Manejador(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        datos = DATOS
        rango = self.headers.get("Range")
        if rango:
            desde = int(rango.split("=")[1].rstrip("-"))
            if desde >= len(datos):
                self.send_response(416)
                self.end_headers()
                return
            self.send_response(206)
            datos = datos[desde:]
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)


@pytest.fixture(scope="module")
def url():
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(_Manejador))
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}/modelo.bin"
    servidor.shutdown()


def _huella(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def test_descarga_y_huella(tmp_path, url):
    vistos = []
    ruta = descargar(Ctx(), Archivo(url, tmp_path / "m" / "modelo.bin", len(DATOS), _huella(DATOS)),
                     lambda n, t: vistos.append((n, t)))
    assert ruta.read_bytes() == DATOS and vistos[-1] == (len(DATOS), len(DATOS))
    assert not list(tmp_path.rglob("*.parte"))


def test_reanuda_con_range(tmp_path, url):
    destino = tmp_path / "modelo.bin"
    (tmp_path / "modelo.bin.parte").write_bytes(DATOS[:1000])
    vistos = []
    descargar(Ctx(), Archivo(url, destino, len(DATOS), _huella(DATOS)), lambda n, t: vistos.append(n))
    assert destino.read_bytes() == DATOS and vistos[0] > 1000


def test_huella_mala_borra_y_avisa(tmp_path, url):
    with pytest.raises(ErrorDescarga, match="dañado"):
        descargar(Ctx(), Archivo(url, tmp_path / "modelo.bin", len(DATOS), "0" * 64))
    assert not list(tmp_path.iterdir())


def test_sin_conexion_mensaje_claro(tmp_path):
    with pytest.raises(ErrorDescarga, match="internet"):
        descargar(Ctx(), Archivo("http://127.0.0.1:9/nada", tmp_path / "x.bin", 10))


def test_cancelar_deja_parte_para_seguir(tmp_path, url):
    destino = tmp_path / "modelo.bin"
    with pytest.raises(Cancelado):
        descargar(Ctx(cancelar_tras=2), Archivo(url, destino, len(DATOS), _huella(DATOS)))
    assert not destino.exists() and (tmp_path / "modelo.bin.parte").exists()
    descargar(Ctx(), Archivo(url, destino, len(DATOS), _huella(DATOS)))
    assert destino.read_bytes() == DATOS


def test_varios_una_barra(tmp_path, url):
    vistos = []
    descargar_varios(Ctx(), [Archivo(url, tmp_path / "a.bin", len(DATOS)), Archivo(url, tmp_path / "b.bin", len(DATOS))],
                     lambda n, t: vistos.append((n, t)))
    assert vistos[-1] == (2 * len(DATOS), 2 * len(DATOS))


def test_extraer_solo_lo_filtrado(tmp_path):
    zip_ = tmp_path / "p.whl"
    with zipfile.ZipFile(zip_, "w") as z:
        z.writestr("nvidia/cublas/bin/cublas64_12.dll", b"dll")
        z.writestr("nvidia/cublas/include/x.h", b"h")
    sacados = extraer(zip_, tmp_path / "cuda", lambda n: n.endswith(".dll") and "/bin/" in n)
    assert [p.name for p in sacados] == ["cublas64_12.dll"] and (tmp_path / "cuda" / "cublas64_12.dll").read_bytes() == b"dll"
