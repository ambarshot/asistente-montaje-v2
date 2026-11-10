"""Comprobaciones de los archivos de empaquetado y estilos."""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def test_instalador_borra_la_version_anterior_al_actualizar():
    iss = (RAIZ / "empaquetado" / "instalador.iss").read_text(encoding="utf-8")
    seccion = iss.split("[InstallDelete]", 1)
    assert len(seccion) == 2, "Falta la sección [InstallDelete]"
    assert re.search(r'Type:\s*filesandordirs;\s*Name:\s*"\{app\}\\_internal"', seccion[1])


def test_css_de_la_app_sin_px_sueltos():
    css = (RAIZ / "src" / "asistente" / "web" / "app.css").read_text(encoding="utf-8")
    assert re.findall(r"(?<![\w-])\d+(?:\.\d+)?px", css) == []
