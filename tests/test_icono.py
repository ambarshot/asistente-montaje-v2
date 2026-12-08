import importlib.util
import struct
import zlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("icono", RAIZ / "scripts" / "icono.py")
ic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ic)


def _png_a_lado(datos: bytes) -> int:
    assert datos[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">I", datos[16:20])[0]


def test_el_ico_trae_los_seis_tamanos(tmp_path):
    datos = ic.crear_ico(tmp_path / "logo.ico").read_bytes()
    reservado, tipo, cuantos = struct.unpack("<HHH", datos[:6])
    assert (reservado, tipo, cuantos) == (0, 1, 6)
    lados = []
    for n in range(cuantos):
        ancho, _alto, _c, _r, _p, _b, largo, desde = struct.unpack("<BBBBHHII", datos[6 + 16 * n:22 + 16 * n])
        lado = _png_a_lado(datos[desde:desde + largo])
        assert lado == (ancho or 256)
        lados.append(lado)
    assert lados == [16, 32, 48, 64, 128, 256]


def test_los_colores_son_los_del_logo():
    im = ic.dibujar(ic.LOGO, 100, muestreo=2)
    assert tuple(im[5, 50]) == (0x0B, 0x18, 0x38, 255)          # fondo azul marino
    assert tuple(im[50, 38]) == (0x5C, 0xC8, 0xF5, 255)         # «play» azul claro
    assert tuple(im[47, 62]) == (0xF5, 0xA5, 0x24, 255)         # el corte, naranja
    assert im[0, 0, 3] == 0                                     # esquina redondeada: transparente


def test_a_16_px_el_corte_solo_se_ve_con_la_version_pequena():
    colores = ic.colores_de(ic.LOGO)
    assert ic.colores_de(ic.LOGO_PEQUENO) == colores            # mismos colores, solo cambia el dibujo
    assert not ic.se_ve_el_corte(ic.dibujar(ic.LOGO, 16), colores)
    assert ic.se_ve_el_corte(ic.dibujar(ic.LOGO_PEQUENO, 16), colores)
    for tam in (32, 48):
        assert ic.se_ve_el_corte(ic.dibujar(ic.LOGO, tam), colores)


def test_el_ico_del_repositorio_esta_al_dia(tmp_path):
    """Si alguien cambia el logo, el .ico guardado tiene que regenerarse."""
    assert (RAIZ / "assets" / "logo.ico").read_bytes() == ic.crear_ico(tmp_path / "x.ico").read_bytes()


def test_icono_y_logo_conectados_en_la_app():
    import re
    from asistente.rutas import ID_BARRA_DE_TAREAS, icono_app
    assert icono_app().is_file()
    iss = (RAIZ / "empaquetado" / "instalador.iss").read_text(encoding="utf-8-sig")
    assert r"SetupIconFile=..\assets\logo.ico" in iss and iss.count(ID_BARRA_DE_TAREAS) == 2
    assert 'icon=str(RAIZ / "assets" / "logo.ico")' in (RAIZ / "empaquetado" / "asistente.spec").read_text(encoding="utf-8")
    # La cabecera dibuja el mismo logo, con los colores sacados de los tokens.
    html = (RAIZ / "src" / "asistente" / "web" / "index.html").read_text(encoding="utf-8")
    logo = (RAIZ / "assets" / "logo.svg").read_text(encoding="utf-8")
    assert re.findall(r'points="([^"]+)"', html) == re.findall(r'points="([^"]+)"', logo)
    tokens = (RAIZ / "src" / "asistente" / "web" / "tokens.css").read_text(encoding="utf-8")
    assert "--color-marca-naranja" in tokens and "--alto-logo: 28px" in tokens
