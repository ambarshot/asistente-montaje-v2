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
    tipo: str                  # "git" o "svn"
    origen: str                # URL del repositorio
    version: str               # commit o etiqueta (git), revisión (svn)
    extras: tuple = ()         # lo que la receta baja además dentro de ese repo (submódulos, crates…)


_MINI = re.compile(r'^git-mini-clone\s+"([^"]+)"\s+"([^"]+)"')
_CLONE = re.compile(r"^git clone[^'\"]*['\"]([^'\"]+)['\"]")
_CHECKOUT = re.compile(r'^git (?:-C \S+ )?checkout\s+"([^"]+)"$')
_SVN = re.compile(r"^svn .*'(https?://[^'@]+)@(\d+)'")
# Pasos que bajan algo más dentro del repo que se acaba de bajar.
_EXTRAS = [(re.compile(r"^git submodule update --init --recursive\b"), "submodulos"),
           (re.compile(r"^meson subprojects download (\S+)$"), "meson:{0}"),
           (re.compile(r"^mkdir \.cargo$"), None),
           (re.compile(r'^CARGO_HOME=.* cargo vendor\b'), "cargo"),
           (re.compile(r"^\./autogen\.sh$"), "modelo-opus"),        # solo libopus: baja su modelo de voz
           (re.compile(r"^\./utils/git-sync-deps\b"), "git-sync-deps")]
# Pasos que no bajan nada (o solo historial, que no es código fuente).
_INOFENSIVOS = re.compile(r"^(cd \S+|rm -rf [^&]*|retry-tool sh -c \"?rm -rf \S+|autoreconf -i|true|"
                          r"git fetch --unshallow( --filter=blob:none)?|exit \S+)$")
# Descargas que hace la compilación y no la orden de descarga (lo dice su ffbuild_dockerbuild).
EXTRAS_AL_COMPILAR = {"50-rav1e": ("cargo",)}


def _pasos(orden: str) -> list[str]:
    pasos = []
    for trozo in re.split(r";;|&&|\|\|", orden):
        paso = trozo.strip()
        if paso.count('"') % 2:          # la comilla de un «sh -c "… && …"» partido en dos
            paso = paso.removesuffix('"') if paso.endswith('"') else paso.replace('"', "", 1)
        if paso.strip():
            pasos.append(paso.strip())
    return pasos


def fuentes_de(orden: str, etapa: str = "") -> list[Fuente]:
    """Qué repos (y en qué versión) baja una orden de descarga de BtbN, en su orden. Estricto: un paso que
    no se entiende para todo (si no, podría faltar código fuente sin que nadie se entere)."""
    fuentes: list[list] = []          # [tipo, origen, version, extras]
    for paso in _pasos(orden):
        if m := _MINI.match(paso):
            fuentes.append(["git", m[1], m[2], []])
        elif m := _CLONE.match(paso):
            fuentes.append(["git", m[1], None, []])
        elif m := _CHECKOUT.match(paso):
            pendiente = next((f for f in reversed(fuentes) if f[2] is None), None)
            if pendiente is None:
                raise OrdenDesconocida(f"checkout sin clone: {orden}")
            pendiente[2] = m[1]
        elif m := _SVN.match(paso):
            fuentes.append(["svn", m[1], m[2], []])
        elif _INOFENSIVOS.match(paso):
            continue
        else:
            for patron, extra in _EXTRAS:
                if m := patron.match(paso):
                    if not fuentes:
                        raise OrdenDesconocida(f"{paso!r} antes de bajar nada: {orden}")
                    if extra:
                        fuentes[-1][3].append(extra.format(*m.groups()))
                    break
            else:
                raise OrdenDesconocida(f"No sé qué baja este paso: {paso!r} (en {orden})")
    if not fuentes or any(f[2] is None for f in fuentes):
        raise OrdenDesconocida(f"No sé de dónde baja esto: {orden}")
    if fuentes and etapa in EXTRAS_AL_COMPILAR:
        fuentes[0][3].extend(EXTRAS_AL_COMPILAR[etapa])
    return [Fuente(t, o, v, tuple(e)) for t, o, v, e in fuentes]


def nombre_archivo(etapa: str, fuente: Fuente) -> str:
    base = re.sub(r"\.git$", "", fuente.origen.rstrip("/").rsplit("/", 1)[-1])
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    if fuente.tipo == "svn":
        return f"{etapa.replace('/', '-')}__{base}-r{fuente.version}.zip"
    version = fuente.version[:12] if re.fullmatch(r"[0-9a-f]{40}", fuente.version) else fuente.version
    completo = "-completo" if fuente.extras else ""
    return f"{etapa.replace('/', '-')}__{base}-{re.sub(r'[^A-Za-z0-9._-]', '_', version)}{completo}.tar.gz"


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
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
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


CRATES_IO = "registry+https://github.com/rust-lang/crates.io-index"


def crates_de(cargo_lock: Path) -> list[tuple[str, str, str, str]]:
    """(nombre, versión, sha256, url) de cada crate de crates.io que fija un Cargo.lock."""
    import tomllib
    datos = tomllib.loads(cargo_lock.read_text(encoding="utf-8"))
    crates = []
    for p in datos.get("package", []):
        if p.get("source") == CRATES_IO:
            n, v = p["name"], p["version"]
            crates.append((n, v, p["checksum"], f"https://static.crates.io/crates/{n}/{n}-{v}.crate"))
        elif p.get("source"):
            raise OrdenDesconocida(f"Crate de un origen que no sé bajar: {p['name']} ({p['source']})")
    return crates


def _bajar(url: str, destino: Path, sha256: str | None = None) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=300) as r, open(destino, "wb") as f:
        shutil.copyfileobj(r, f)
    if sha256 and sha256_de(destino) != sha256:
        raise OSError(f"La huella de {url} no cuadra")


def _cargo(arbol: Path) -> None:
    """Como `cargo vendor`, sin cargo: cada crate del Cargo.lock, comprobado con su huella, en vendor/."""
    locks = sorted(arbol.rglob("Cargo.lock"))
    if not locks:
        raise OSError("No hay Cargo.lock")
    vistos = set()
    for lock in locks:
        for nombre, version, sha, url in crates_de(lock):
            if (nombre, version) not in vistos:
                vistos.add((nombre, version))
                _bajar(url, arbol / "vendor" / f"{nombre}-{version}.crate", sha)


def _meson(arbol: Path, proyecto: str) -> None:
    import configparser
    wrap = configparser.ConfigParser(interpolation=None)
    wrap.read(arbol / "subprojects" / f"{proyecto}.wrap", encoding="utf-8")
    if wrap.has_section("wrap-file"):
        s = wrap["wrap-file"]
        _bajar(s["source_url"], arbol / "subprojects" / "packagecache" / s["source_filename"], s["source_hash"])
    elif wrap.has_section("wrap-git"):
        s = wrap["wrap-git"]
        destino = arbol / "subprojects" / s.get("directory", proyecto)
        _git("clone", "-q", s["url"], str(destino))
        _git("checkout", "-q", s["revision"], cwd=destino)
    else:
        raise OSError(f"No entiendo subprojects/{proyecto}.wrap")


def _modelo_opus(arbol: Path) -> None:
    m = re.search(r'download_model\.sh "([0-9a-f]{64})"', (arbol / "autogen.sh").read_text(encoding="utf-8"))
    if not m:
        raise OSError("No encuentro el modelo en autogen.sh de libopus")
    nombre = f"opus_data-{m[1]}.tar.gz"
    _bajar(f"https://media.xiph.org/opus/models/{nombre}", arbol / nombre, m[1])


def _empaquetar(arbol: Path, nombre: str, tmp: Path) -> None:
    """El árbol entero (con submódulos y lo bajado), sin las carpetas .git."""
    with tarfile.open(tmp, "w:gz") as t:
        t.add(arbol, arcname=nombre, filter=lambda i: None if "/.git/" in f"/{i.name}/" or
              i.name.endswith("/.git") else i)


def _descargar_completo(fuente: Fuente, tmp: Path) -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        arbol = Path(d) / "arbol"
        _git("init", "-q", str(arbol))
        _git("remote", "add", "origin", fuente.origen, cwd=arbol)
        try:
            _git("fetch", "-q", "--depth=1", "origin", fuente.version, cwd=arbol)
            _git("checkout", "-q", "FETCH_HEAD", cwd=arbol)
        except subprocess.CalledProcessError:
            _git("fetch", "-q", "--tags", "origin", "+refs/heads/*:refs/remotes/origin/*", cwd=arbol)
            _git("checkout", "-q", fuente.version, cwd=arbol)
        for extra in fuente.extras:
            if extra == "submodulos":
                _git("submodule", "update", "-q", "--init", "--recursive", cwd=arbol)
            elif extra == "cargo":
                _cargo(arbol)
            elif extra.startswith("meson:"):
                _meson(arbol, extra.split(":", 1)[1])
            elif extra == "modelo-opus":
                _modelo_opus(arbol)
            elif extra == "git-sync-deps":
                subprocess.run([sys.executable, "-I", str(arbol / "utils" / "git-sync-deps")], cwd=arbol,
                               check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                raise OrdenDesconocida(extra)
        nombre = re.sub(r"\.git$", "", fuente.origen.rstrip("/").rsplit("/", 1)[-1])
        _empaquetar(arbol, nombre, tmp)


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
        if fuente.tipo == "svn":
            _descargar_svn(fuente, tmp)
        elif fuente.extras:
            _descargar_completo(fuente, tmp)
        else:
            _descargar_git(fuente, tmp)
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
  printf '%s\t%s\n' "$S" "$(sed ':a;N;$!ba;s/\n/ ;; /g' <<<"$STG")"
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
        for fuente in fuentes_de(orden, etapa):
            archivo = nombre_archivo(etapa, fuente)
            print(f"[{n}/{len(etapas)}] {archivo}", flush=True)
            try:
                guardar(fuente, CARPETA / archivo)
            except Exception as error:      # se sigue con las demás y al final se dice cuáles fallaron
                fallos.append(f"{archivo}: {error}")
                continue
            libs.append({"etapa": etapa, "tipo": fuente.tipo, "origen": fuente.origen, "version": fuente.version,
                         "incluye": list(fuente.extras),
                         "archivo": archivo, "sha256": sha256_de(CARPETA / archivo)})
    if fallos:
        print("NO se pudieron bajar:\n  " + "\n  ".join(fallos))
        return 1
    MANIFIESTO.write_text(json.dumps({
        "_nota": "Código fuente de cada biblioteca de ffmpeg, según la receta de BtbN de herramientas.json "
                 f"({OBJETIVO}-{VARIANTE}, {ADDIN}). Lo genera scripts/fuentes_gpl.py descargar. "
                 "«incluye»: lo que la receta baja además dentro de ese repositorio (submódulos, crates de Rust "
                 "del Cargo.lock en vendor/, subproyectos de meson, el modelo de libopus). Nota: al compilar "
                 "rav1e la receta actualiza el crate «cc», que solo sirve para compilar y no va dentro de ffmpeg. "
                 "Los archivos que un repositorio marca como export-ignore (suelen ser pruebas y ajustes del propio "
                 "repositorio) no van en su archivo; el commit exacto permite recuperarlos.",
        "receta": datos["ffmpeg_scripts"]["commit"], "bibliotecas": libs}, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8")
    validos = {b["archivo"] for b in libs}
    for viejo in CARPETA.iterdir():           # versiones anteriores o incompletas: fuera, para no repartirlas
        if viejo.is_file() and viejo.name not in validos:
            viejo.unlink()
    print(f"Listo: {len(libs)} códigos fuente en {CARPETA}")
    return 0


def comprobar() -> int:
    manifiesto = json.loads(MANIFIESTO.read_text(encoding="utf-8"))
    receta = json.loads(HERRAMIENTAS.read_text(encoding="utf-8"))["ffmpeg_scripts"]["commit"]
    if manifiesto.get("receta") != receta:
        print("La receta de ffmpeg ha cambiado y la lista de códigos fuente es de la anterior: "
              "ejecuta otra vez fuentes_gpl.py descargar")
        return 1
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
