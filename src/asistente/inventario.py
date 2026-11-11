"""Trabajo de prueba: revisar una carpeta y contar qué hay, sin tocar nada.

Solo lista y lee tamaños (os.scandir + stat): nunca abre, mueve ni cambia archivos.
"""

import os
from pathlib import Path

TIPOS = {
    "video": {"mp4", "mov", "m4v", "mxf", "mts", "m2ts", "m2t", "ts", "avi", "mkv", "mpg", "mpeg",
              "3gp", "3g2", "webm", "wmv", "mod", "tod", "vob", "dv", "flv", "braw", "r3d", "crm", "insv"},
    "audio": {"wav", "mp3", "m4a", "aac", "flac", "aif", "aiff", "bwf"},
    "foto": {"jpg", "jpeg", "png", "heic", "heif", "hif", "dng", "arw", "cr2", "cr3", "nef", "tif", "tiff",
             "raf", "orf", "rw2", "pef", "srw", "nrw", "gpr", "webp"},
}


def tipo_de(nombre: str) -> str:
    extension = nombre.rsplit(".", 1)[-1].lower() if "." in nombre else ""
    for tipo, extensiones in TIPOS.items():
        if extension in extensiones:
            return tipo
    return "otros"


def _listar(ctx, carpeta: Path, encontrados: list) -> None:
    ctx.comprobar_cancelado()
    try:
        with os.scandir(carpeta) as entradas:
            for entrada in entradas:
                try:
                    if entrada.is_junction() or entrada.is_symlink():
                        ctx.incidencia(f"«{entrada.path}» es un acceso directo a otra carpeta: "
                                       "no lo sigo para no contar dos veces (ni dar vueltas en bucle).")
                    elif entrada.is_dir(follow_symlinks=False):
                        _listar(ctx, Path(entrada.path), encontrados)
                    elif entrada.is_file(follow_symlinks=False):
                        encontrados.append(entrada)
                except OSError as error:
                    ctx.incidencia(f"No he podido leer «{entrada.path}»: {error.strerror or error}")
    except OSError as error:
        ctx.incidencia(f"No he podido leer la carpeta «{carpeta}»: {error.strerror or error}")


def listar_archivos(ctx, ruta: Path) -> list[os.DirEntry]:
    """Todos los archivos de la carpeta y subcarpetas (sin seguir accesos directos)."""
    encontrados: list = []
    _listar(ctx, Path(ruta), encontrados)
    return encontrados


def revisar_carpeta(ctx, ruta: Path) -> dict:
    ctx.progreso(0, None, "Buscando archivos…")
    encontrados = listar_archivos(ctx, ruta)

    total = len(encontrados)
    resumen = {tipo: {"archivos": 0, "bytes": 0} for tipo in (*TIPOS, "otros")}
    for numero, entrada in enumerate(encontrados, start=1):
        ctx.comprobar_cancelado()
        try:
            tamano = entrada.stat(follow_symlinks=False).st_size
        except OSError as error:
            ctx.incidencia(f"No he podido medir «{entrada.path}»: {error.strerror or error}")
        else:
            grupo = resumen[tipo_de(entrada.name)]
            grupo["archivos"] += 1
            grupo["bytes"] += tamano
        ctx.progreso(numero, total, f"Revisando {numero} de {total}")

    return {
        "archivos": sum(g["archivos"] for g in resumen.values()),
        "bytes": sum(g["bytes"] for g in resumen.values()),
        "por_tipo": resumen,
    }
