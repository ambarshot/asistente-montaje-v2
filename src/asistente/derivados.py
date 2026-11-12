"""Lo ya hecho por clip y paso (convertidos, proxies): permite continuar sin repetir.

Un derivado vale si su archivo sigue ahí con el mismo tamaño, el clip de origen no ha
cambiado y se hizo con los mismos ajustes.
"""

import json
import logging
from pathlib import Path

registro = logging.getLogger(__name__)


def _huella(ajustes: dict) -> str:
    return json.dumps(ajustes, sort_keys=True, ensure_ascii=False, default=str)


def _relativa(ruta: Path, proyecto: Path) -> str:
    try:
        return Path(ruta).relative_to(proyecto).as_posix()
    except ValueError:
        return str(ruta)


def _mtime_ns(ruta: Path) -> int | None:
    try:
        return Path(ruta).stat().st_mtime_ns
    except OSError:
        return None


def clave(origen: Path, proyecto: Path) -> str:
    """Cómo se apunta el clip de origen: relativo al proyecto si está dentro (así vale aunque el disco
    cambie de letra o se mueva la carpeta); la ruta completa si se usa donde está."""
    return _relativa(origen, Path(proyecto))


def fila_de(con, proyecto: Path, origen: Path, paso: str):
    fila = con.execute("SELECT * FROM derivados WHERE origen = ? AND paso = ?",
                       (clave(origen, proyecto), paso)).fetchone()
    if fila is None:   # apuntado por la 0.4.0, con la ruta completa
        fila = con.execute("SELECT * FROM derivados WHERE origen = ? AND paso = ?", (str(origen), paso)).fetchone()
    return fila


def ya_hecho(con, proyecto: Path, origen: Path, paso: str, ajustes: dict) -> Path | None:
    fila = fila_de(con, proyecto, origen, paso)
    if fila is None or fila["estado"] != "hecho" or fila["ajustes"] != _huella(ajustes):
        return None
    if fila["mtime_ns"] != _mtime_ns(origen):
        return None
    salida = Path(proyecto) / fila["salida"]
    try:
        if salida.stat().st_size != fila["tamano"]:
            return None
    except OSError:
        return None
    return salida


def apuntar(con, proyecto: Path, origen: Path, paso: str, ajustes: dict, salida: Path, codificador: str | None,
            estado: str, incidencia: str | None = None) -> None:
    try:
        tamano = Path(salida).stat().st_size
    except OSError:
        tamano = None
    with con:
        con.execute("DELETE FROM derivados WHERE origen = ? AND paso = ?", (str(origen), paso))
        con.execute("INSERT OR REPLACE INTO derivados(origen, paso, ajustes, salida, tamano, mtime_ns, codificador, "
                    "estado, incidencia) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (clave(origen, proyecto), paso, _huella(ajustes), _relativa(salida, Path(proyecto)), tamano,
                     _mtime_ns(origen), codificador, estado, incidencia))


def limpiar_partes(carpeta: Path) -> None:
    """Restos «.parte» de un cierre brusco: son archivos a medias nuestros, nunca material."""
    if Path(carpeta).is_dir():
        for resto in Path(carpeta).rglob("*.parte"):
            try:
                resto.unlink()
            except OSError as error:
                registro.warning("No he podido borrar %s: %s", resto, error)
