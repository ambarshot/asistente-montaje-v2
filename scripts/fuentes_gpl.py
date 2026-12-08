"""Código fuente de cada biblioteca que lleva nuestro ffmpeg (GPL completa; decisión de el autor,
2026-11-10). La receta de BtbN que ya está fijada en `empaquetado/herramientas.json` dice qué
bibliotecas entran en `win64-gpl-shared` (versión 9.0) y el commit o revisión exactos de cada una.

- .herramientas/fuentes-gpl/     un archivo por código fuente (caché; no va a git)
- empaquetado/fuentes-gpl.json   la lista: etapa, origen, versión, archivo y SHA-256 (sí va a git)

Uso:
  .venv\\Scripts\\python scripts\\fuentes_gpl.py descargar   lee la receta, baja lo que falte, escribe la lista
  .venv\\Scripts\\python scripts\\fuentes_gpl.py comprobar   la build: falla si falta algo o no cuadra su huella

Necesita Git for Windows (bash y git) solo para `descargar`.
"""

import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / ".herramientas" / "fuentes-gpl"
MANIFIESTO = RAIZ / "empaquetado" / "fuentes-gpl.json"
HERRAMIENTAS = RAIZ / "empaquetado" / "herramientas.json"
DESCARGAS = RAIZ / ".herramientas" / "descargas"
OBJETIVO, VARIANTE, ADDIN = "win64", "gpl-shared", "9.0"


class OrdenDesconocida(Exception):
    pass


@dataclass(frozen=True)
class Fuente:
    tipo: str       # "git" o "svn"
    origen: str     # URL del repositorio
    version: str    # commit (git) o revisión (svn)


_MINI = re.compile(r'git-mini-clone\s+"([^"]+)"\s+"([^"]+)"')
_CLONE = re.compile(r"git clone[^'\"]*['\"]([^'\"]+)['\"]")
_CHECKOUT = re.compile(r'checkout\s+"([^"]+)"')


def fuentes_de(orden: str) -> list[Fuente]:
    """Qué repos (y en qué versión) baja una orden de descarga de BtbN, en su orden."""
    hallados = [(m.start(), Fuente("git", m[1], m[2])) for m in _MINI.finditer(orden)]
    clones = [(m.start(), m[1]) for m in _CLONE.finditer(orden)]
    checkouts = [(m.start(), m[1]) for m in _CHECKOUT.finditer(orden)]
    for pos, repo in clones:
        siguiente = next((c for p, c in checkouts if p > pos), None)
        if siguiente is None:
            raise OrdenDesconocida(f"git clone sin checkout: {orden}")
        hallados.append((pos, Fuente("git", repo, siguiente)))
    for m in re.finditer(r"'(https?://[^'@]+)@(\d+)'", orden):
        if "svn " in orden[:m.start()]:
            hallados.append((m.start(), Fuente("svn", m[1], m[2])))
    if not hallados:
        raise OrdenDesconocida(f"No sé de dónde baja esto: {orden}")
    return [f for _, f in sorted(hallados, key=lambda x: x[0])]


def nombre_archivo(etapa: str, fuente: Fuente) -> str:
    base = re.sub(r"\.git$", "", fuente.origen.rstrip("/").rsplit("/", 1)[-1])
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    if fuente.tipo == "svn":
        return f"{etapa.replace('/', '-')}__{base}-r{fuente.version}.zip"
    version = fuente.version[:12] if re.fullmatch(r"[0-9a-f]{40}", fuente.version) else fuente.version
    return f"{etapa.replace('/', '-')}__{base}-{re.sub(r'[^A-Za-z0-9._-]', '_', version)}.tar.gz"


def sha256_de(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def faltan(manifiesto: dict, carpeta: Path) -> list[str]:
    malos = []
    for b in manifiesto["bibliotecas"]:
        ruta = carpeta / b["archivo"]
        if not ruta.is_file() or sha256_de(ruta) != b["sha256"]:
            malos.append(f"{b['etapa']} ({b['archivo']})")
    return malos


# --- descargas ---------------------------------------------------------------------------------

def _git(*args, cwd=None) -> None:
    subprocess.run(["git", "-c", "advice.detachedHead=false", *args], cwd=cwd, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _descargar_git(fuente: Fuente, tmp: Path) -> None:
    gh = re.match(r"https://github\.com/([^/]+)/([^/]+?)(?:\.git)?/?$", fuente.origen)
    if gh and re.fullmatch(r"[0-9a-f]{40}", fuente.version):
        url = f"https://github.com/{gh[1]}/{gh[2]}/archive/{fuente.version}.tar.gz"
        with urllib.request.urlopen(url, timeout=300) as r, open(tmp, "wb") as f:
            shutil.copyfileobj(r, f)
        return
    with tempfile.TemporaryDirectory() as d:
        _git("init", "-q", d)
        _git("remote", "add", "origin", fuente.origen, cwd=d)
        try:
            _git("fetch", "-q", "--depth=1", "origin", fuente.version, cwd=d)
            que = "FETCH_HEAD"          # un commit o una etiqueta: lo bajado queda en FETCH_HEAD
        except subprocess.CalledProcessError:     # el servidor no deja pedir un commit suelto: se baja entero
            _git("fetch", "-q", "--tags", "origin", "+refs/heads/*:refs/remotes/origin/*", cwd=d)
            que = fuente.version
        nombre = re.sub(r"\.git$", "", fuente.origen.rstrip("/").rsplit("/", 1)[-1])
        _git("archive", "--format=tar.gz", f"--prefix={nombre}/", "-o", str(tmp), que, cwd=d)


def _peticion(url: str, metodo: str = "GET", cuerpo: bytes | None = None, cabeceras: dict | None = None):
    cab = {"Authorization": "Basic " + base64.b64encode(b"anonymous:").decode(), **(cabeceras or {})}
    return urllib.request.urlopen(urllib.request.Request(url, data=cuerpo, method=metodo, headers=cab), timeout=120)


def _descargar_svn(fuente: Fuente, tmp: Path) -> None:
    """Exporta por WebDAV (sin cliente svn) la carpeta en la revisión fijada."""
    partes = urllib.parse.urlsplit(fuente.origen)
    servidor = f"{partes.scheme}://{partes.netloc}"
    with _peticion(fuente.origen, "OPTIONS", b'<?xml version="1.0"?><D:options xmlns:D="DAV:">'
                   b"<D:activity-collection-set/></D:options>", {"Content-Type": "text/xml"}) as r:
        raiz, stub = r.headers["SVN-Repository-Root"], r.headers["SVN-Rev-Root-Stub"]
    relativa = partes.path[len(raiz):].strip("/")
    base = f"{stub}/{fuente.version}/{relativa}".rstrip("/") + "/"
    nombre = relativa.rsplit("/", 1)[-1]
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        pendientes = [base]
        while pendientes:
            carpeta = pendientes.pop()
            with _peticion(servidor + urllib.parse.quote(carpeta), "PROPFIND",
                           b'<?xml version="1.0"?><D:propfind xmlns:D="DAV:"><D:prop><D:resourcetype/></D:prop>'
                           b"</D:propfind>", {"Depth": "1", "Content-Type": "text/xml"}) as r:
                arbol = ET.fromstring(r.read())
            for resp in arbol.findall("{DAV:}response"):
                href = urllib.parse.unquote(resp.findtext("{DAV:}href"))
                if href.rstrip("/") == urllib.parse.unquote(carpeta).rstrip("/"):
                    continue
                if resp.find(".//{DAV:}collection") is not None:
                    pendientes.append(href.rstrip("/") + "/")
                else:
                    with _peticion(servidor + urllib.parse.quote(href)) as f:
                        z.writestr(f"{nombre}/{href[len(base):]}", f.read())


def guardar(fuente: Fuente, destino: Path) -> Path:
    """Baja una vez; lo que se corta a medias no queda como bueno."""
    if destino.is_file():
        return destino
    tmp = destino.with_name(destino.name + ".tmp")
    try:
        (_descargar_svn if fuente.tipo == "svn" else _descargar_git)(fuente, tmp)
        tmp.replace(destino)
    finally:
        tmp.unlink(missing_ok=True)
    return destino


# --- la receta de BtbN ------------------------------------------------------------------------

_LISTAR = r'''
cd "$1"
source util/vars.sh "$2" "$3" "$4" >/dev/null 2>&1
for S in scripts.d/*.sh scripts.d/*/*.sh; do
 (
  SELF="$S"; STAGENAME="$(basename "$S" .sh)"
  source util/dl_functions.sh
  source "$S"
  ffbuild_enabled >/dev/null 2>&1 || exit 0
  STG="$(ffbuild_dockerdl 2>/dev/null)"
  [[ -z "$STG" ]] && exit 0
  printf '%s\t%s\n' "$S" "$(tr '\n' ' ' <<<"$STG")"
 )
done
'''


def _bash() -> str:
    for candidato in (shutil.which("bash"), r"C:\Program Files\Git\bin\bash.exe"):
        if candidato and Path(candidato).is_file() and "system32" not in candidato.lower():
            return candidato
    raise SystemExit("Hace falta Git for Windows (bash) para leer la receta de BtbN.")


def etapas_de_la_receta(tar_btbn: Path) -> list[tuple[str, str]]:
    with tempfile.TemporaryDirectory() as d:
        with tarfile.open(tar_btbn) as t:
            t.extractall(d, filter="data")
        carpeta = next(Path(d).iterdir())
        guion = Path(d) / "listar.sh"
        guion.write_text(_LISTAR, encoding="utf-8", newline="\n")
        salida = subprocess.run([_bash(), guion.as_posix(), carpeta.as_posix(), OBJETIVO, VARIANTE, ADDIN],
                                capture_output=True, text=True, encoding="utf-8", check=True).stdout
    etapas = []
    for linea in salida.splitlines():
        if "\t" in linea:
            script, orden = linea.split("\t", 1)
            etapas.append((script.removeprefix("scripts.d/").removesuffix(".sh"), orden))
    return etapas


def descargar() -> int:
    datos = json.loads(HERRAMIENTAS.read_text(encoding="utf-8"))
    tar_btbn = DESCARGAS / datos["ffmpeg_scripts"]["archivo"]
    if not tar_btbn.is_file() or sha256_de(tar_btbn) != datos["ffmpeg_scripts"]["sha256"]:
        raise SystemExit("Falta la receta de BtbN: ejecuta antes scripts\\preparar_herramientas.py")
    CARPETA.mkdir(parents=True, exist_ok=True)
    libs, fallos = [], []
    etapas = etapas_de_la_receta(tar_btbn)
    for n, (etapa, orden) in enumerate(etapas, 1):
        for fuente in fuentes_de(orden):
            archivo = nombre_archivo(etapa, fuente)
            print(f"[{n}/{len(etapas)}] {archivo}", flush=True)
            try:
                guardar(fuente, CARPETA / archivo)
            except Exception as error:      # se sigue con las demás y al final se dice cuáles fallaron
                fallos.append(f"{archivo}: {error}")
                continue
            libs.append({"etapa": etapa, "tipo": fuente.tipo, "origen": fuente.origen, "version": fuente.version,
                         "archivo": archivo, "sha256": sha256_de(CARPETA / archivo)})
    if fallos:
        print("NO se pudieron bajar:\n  " + "\n  ".join(fallos))
        return 1
    MANIFIESTO.write_text(json.dumps({
        "_nota": "Código fuente de cada biblioteca de ffmpeg, según la receta de BtbN de herramientas.json "
                 f"({OBJETIVO}-{VARIANTE}, {ADDIN}). Lo genera scripts/fuentes_gpl.py descargar.",
        "receta": datos["ffmpeg_scripts"]["commit"], "bibliotecas": libs}, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8")
    print(f"Listo: {len(libs)} códigos fuente en {CARPETA}")
    return 0


def comprobar() -> int:
    manifiesto = json.loads(MANIFIESTO.read_text(encoding="utf-8"))
    malos = faltan(manifiesto, CARPETA)
    if malos:
        print("Falta el código fuente de (ejecuta scripts\\fuentes_gpl.py descargar):\n  " + "\n  ".join(malos))
        return 1
    print(f"Código fuente de las {len(manifiesto['bibliotecas'])} bibliotecas, completo.")
    return 0


if __name__ == "__main__":
    orden = sys.argv[1] if len(sys.argv) > 1 else ""
    if orden not in ("descargar", "comprobar"):
        raise SystemExit(__doc__)
    sys.exit(descargar() if orden == "descargar" else comprobar())
