"""Comprobaciones de los archivos de empaquetado y estilos."""

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent


def test_instalador_borra_la_version_anterior_al_actualizar():
    iss = (RAIZ / "empaquetado" / "instalador.iss").read_text(encoding="utf-8")
    seccion = iss.split("[InstallDelete]", 1)
    assert len(seccion) == 2, "Falta la sección [InstallDelete]"
    assert re.search(r'Type:\s*filesandordirs;\s*Name:\s*"\{app\}\\_internal"', seccion[1])


def test_css_de_la_app_sin_px_sueltos():
    css = (RAIZ / "src" / "asistente" / "web" / "app.css").read_text(encoding="utf-8")
    assert re.findall(r"(?<![\w-])\d+(?:\.\d+)?px", css) == []


def test_una_sola_instalacion_que_se_actualiza():
    """1.0.1: siempre el mismo AppId (una entrada en «Aplicaciones instaladas», con su versión) y, si hay una
    instalación antigua con otro AppId, se ofrece desinstalarla antes. Los proyectos y el material no se tocan."""
    iss = (RAIZ / "empaquetado" / "instalador.iss").read_text(encoding="utf-8-sig")
    assert "AppId={{6B0F2B7E-4C1D-4E8A-9A57-3D2C0E8F1A42}" in iss          # el de siempre: nunca cambiarlo
    assert "UninstallDisplayName={#AppName} {#AppVersion}" in iss
    assert "function InitializeSetup" in iss and "OtrasInstalaciones" in iss
    assert all(raiz in iss for raiz in ("HKCU", "HKLM64", "HKLM32"))     # por usuario y para todos
    assert "/VERYSILENT" in iss and "6B0F2B7E-4C1D-4E8A-9A57-3D2C0E8F1A42}_is1" in iss
    assert "no se tocan" in iss                                            # el aviso lo dice
    assert "ChangesAssociations=yes" in iss                               # refresca los iconos de Windows


def test_version_110():
    from asistente import __version__
    assert __version__ == "1.1.0"
    assert 'version = "1.1.0"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")


def test_desinstalar_otra_solo_si_es_la_nuestra_y_nunca_en_silencio():
    """Revisión 1.0.1: en una instalación silenciosa no se desinstala nada sin preguntar, y solo se ofrece
    si en su carpeta está nuestro .exe."""
    iss = (RAIZ / "empaquetado" / "instalador.iss").read_text(encoding="utf-8-sig")
    assert "MB_YESNO, IDNO) = IDYES" in iss and "FileExists(AddBackslash(Carpeta) + '{#AppExe}')" in iss


def test_instalador_y_guia_en_ingles():
    iss = (RAIZ / "empaquetado" / "instalador.iss").read_text(encoding="utf-8-sig")
    assert 'Name: "en"; MessagesFile: "compiler:Default.isl"' in iss
    for mensaje in ("AccesoEscritorio", "AbrirApp", "OtraInstalacion", "FaltaWebView", "Desinstalada"):
        assert f"en.{mensaje}=" in iss and f"es.{mensaje}=" in iss
    guia = RAIZ / "docs" / "Installation-guide.md"
    assert "Apply language" in guia.read_text(encoding="utf-8")
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "docs/Installation-guide.md" in readme and "coming soon" not in readme.lower()


def test_build_sin_internet_no_descarga_si_falta_cache(tmp_path, monkeypatch):
    from scripts import preparar_herramientas as herramientas

    def red_prohibida(*args, **kwargs):
        pytest.fail("La build sin internet intentó abrir una URL.")

    monkeypatch.setattr(herramientas.urllib.request, "urlopen", red_prohibida)
    with pytest.raises(OSError, match="caché"):
        herramientas.descargar("https://example.invalid", tmp_path / "ausente.zip", "0" * 64, sin_internet=True)
