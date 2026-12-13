"""Lo que se publica en GitHub: licencia, plantillas válidas, enlaces que existen en el repositorio
y ningún dato personal en los archivos con seguimiento."""

import re
import subprocess
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

import yaml

RAIZ = Path(__file__).resolve().parents[1]
PLANTILLAS = RAIZ / ".github" / "ISSUE_TEMPLATE"

# Texto que nunca debe publicarse (expresiones partidas para que este archivo no se delate a sí mismo).
PROHIBIDO = [
    re.compile("amb" + "_8", re.I),
    re.compile(r"[a-z]:[\\/]+" + "users" + r"[\\/]+", re.I),
    re.compile("@" + r"gmail\.com", re.I),
    re.compile(r"\bPlan" + r" Y\b"), re.compile("plan" + "y", re.I),
    re.compile(r"\bDA" + r"GA\b"), re.compile("ubicate" + " lila", re.I),
    re.compile(r"(?<!San[_ ])joaqu" + "[ií]n", re.I), re.compile("joa" + "kin", re.I), re.compile("montg" + "arr?i", re.I),
    re.compile(r"\bandr" + r"[eé]s\b", re.I),
]
# Excepciones con su motivo: (archivo, patrón)
PERMITIDO = {
    ("tests/test_xmeml.py", PROHIBIDO[1].pattern),  # ruta inventada de prueba («Ana María»)
    # El diseño y el plan de la publicación nombran estos textos como lo que hay que buscar.
    ("docs/superpowers/plans/2026-12-13-publicar-en-github.md", PROHIBIDO[1].pattern),
    ("docs/superpowers/plans/2026-12-13-publicar-en-github.md", PROHIBIDO[2].pattern),
    ("docs/superpowers/specs/2026-12-13-publicar-en-github-design.md", PROHIBIDO[1].pattern),
}


def _publicados() -> list[str]:
    salida = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout
    return [a for a in salida.splitlines() if a]


def prohibido_en(texto: str) -> list[str]:
    return [p.pattern for p in PROHIBIDO if p.search(texto)]


def enlaces_rotos(texto: str, publicados: list[str]) -> list[str]:
    """Destinos relativos que no existen en git tal cual (GitHub distingue mayúsculas)."""
    existentes = set(publicados)
    for archivo in publicados:
        existentes.update(str(p) for p in PurePosixPath(archivo).parents if str(p) != ".")
    destinos = [d.strip("<>") for d in re.findall(r"\]\(([^)]+)\)", texto)]
    destinos += re.findall(r'(?:src|href)="([^"]+)"', texto)
    rotos = []
    for destino in destinos:
        ruta = unquote(destino.split("#")[0]).rstrip("/")
        if not ruta or destino.startswith(("http://", "https://", "mailto:", "../")):
            continue
        if ruta not in existentes:
            rotos.append(destino)
    return rotos


def test_detecta_variantes_de_lo_prohibido():
    assert prohibido_en(r'ruta = "c:\\users\\x\\video"') and prohibido_en("JOA" + "QUIN") and prohibido_en("D:/Pla" + "nY/")
    assert prohibido_en("Montg" + "ari") and not prohibido_en("el plan y la arquitectura")
    assert prohibido_en("decisión de AND" + "RES") and prohibido_en("Andr" + "és")


def test_enlaces_rotos_distingue_mayusculas_y_espacios():
    publicados = ["docs/Guia-de-instalacion.md", "docs/imagenes/a b.gif", "LICENSE"]
    assert enlaces_rotos("[g](docs/guia-de-instalacion.md)", publicados) == ["docs/guia-de-instalacion.md"]
    assert enlaces_rotos('[g](docs/Guia-de-instalacion.md#paso) <img src="docs/imagenes/a%20b.gif"> [d](docs/)',
                         publicados) == []
    assert enlaces_rotos('<a href="NOEXISTE.md">x</a> [l](<docs/imagenes/a b.gif>)', publicados) == ["NOEXISTE.md"]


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
    assert all(e["url"].startswith("https://") and e["url"].isascii() for e in config["contact_links"])


def test_enlaces_de_la_portada_y_la_guia_existen():
    publicados = _publicados()
    for documento in ("README.md", "CONTRIBUTING.md"):
        texto = (RAIZ / documento).read_text(encoding="utf-8")
        assert re.search(r"\]\((?!http)", texto), documento
        assert enlaces_rotos(texto, publicados) == [], documento


def test_sin_datos_personales():
    encontrados = []
    for archivo in _publicados():
        if archivo == "tests/test_publicacion.py":  # sus ejemplos inventados de lo que hay que detectar
            continue
        ruta = RAIZ / archivo
        if ruta.suffix.lower() in {".ico", ".jpg", ".png", ".gif", ".pdf"} or not ruta.is_file():
            continue
        try:
            texto = ruta.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        encontrados += [f"{archivo}: {p}" for p in prohibido_en(texto) if (archivo, p) not in PERMITIDO]
    assert not encontrados, encontrados
