"""Lo que se publica en GitHub: licencia, plantillas válidas, portada sin enlaces rotos
y ningún dato personal en los archivos con seguimiento."""

import re
import subprocess
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
PLANTILLAS = RAIZ / ".github" / "ISSUE_TEMPLATE"

# Texto que nunca debe publicarse. Se escribe partido para que este archivo no se delate a sí mismo.
PROHIBIDO = ["amb" + "_8", "C:\\" + "Users\\", "C:/" + "Users/", "@" + "gmail.com",
             "Plan" + " Y", "PLAN" + "Y", "DA" + "GA", "Joaqu" + "ín", "Montg" + "arri"]
# Excepciones con su motivo: (archivo, texto)
PERMITIDO = {
    ("tests/test_xmeml.py", "C:/" + "Users/"),  # ruta inventada de prueba («Ana María»)
    # El diseño y el plan de la publicación nombran estos textos como lo que hay que buscar.
    ("docs/superpowers/plans/2026-12-13-publicar-en-github.md", "C:\\" + "Users\\"),
    ("docs/superpowers/plans/2026-12-13-publicar-en-github.md", "C:/" + "Users/"),
    ("docs/superpowers/plans/2026-12-13-publicar-en-github.md", "@" + "gmail.com"),
    ("docs/superpowers/specs/2026-12-13-publicar-en-github-design.md", "C:\\" + "Users\\"),
}


def _archivos_publicados() -> list[str]:
    salida = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout
    return [a for a in salida.splitlines() if a]


def test_licencia_gpl3():
    texto = (RAIZ / "LICENSE").read_text(encoding="utf-8")
    assert "GNU GENERAL PUBLIC LICENSE" in texto and "Version 3" in texto


def test_plantillas_yaml_validas():
    for nombre in ("fallo.yml", "idea.yml"):
        datos = yaml.safe_load((PLANTILLAS / nombre).read_text(encoding="utf-8"))
        assert datos["name"] and datos["description"] and datos["body"], nombre
        for campo in datos["body"]:
            assert campo["type"] in {"markdown", "textarea", "input", "dropdown", "checkboxes"}
            if campo["type"] != "markdown":
                assert campo["id"] and campo["attributes"]["label"]
    config = yaml.safe_load((PLANTILLAS / "config.yml").read_text(encoding="utf-8"))
    assert config["blank_issues_enabled"] is False
    assert all(e["url"].startswith("https://") for e in config["contact_links"])


def test_enlaces_locales_del_readme_existen():
    texto = (RAIZ / "README.md").read_text(encoding="utf-8")
    destinos = re.findall(r"\]\(([^)\s]+)\)", texto) + re.findall(r'src="([^"]+)"', texto)
    locales = [d.split("#")[0] for d in destinos if not d.startswith(("http", "#", "mailto:"))]
    assert locales, "la portada debería enlazar imágenes y documentos del repositorio"
    for destino in locales:
        assert (RAIZ / destino).exists(), destino


def test_sin_datos_personales():
    encontrados = []
    for archivo in _archivos_publicados():
        ruta = RAIZ / archivo
        if ruta.suffix.lower() in {".ico", ".jpg", ".png", ".gif", ".pdf"} or not ruta.is_file():
            continue
        try:
            texto = ruta.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for p in PROHIBIDO:
            if p in texto and (archivo, p) not in PERMITIDO:
                encontrados.append(f"{archivo}: {p}")
    assert not encontrados, encontrados
