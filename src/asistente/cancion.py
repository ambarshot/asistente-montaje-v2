"""La canción del proyecto: cuál propone la app, cuál eligió el montador y cómo se añade una.

Con canción, la sincronía coloca cada toma contra ella (videoclip) y se pueden buscar sus beats.
Añadir una canción la copia (verificada) a la carpeta de música del proyecto: el original no se toca.
"""

import json
import unicodedata
from datetime import datetime
from pathlib import Path, PurePosixPath

from asistente import bd
from asistente.copia import DiscoLleno, FalloCopia, copiar_verificado
from asistente.derivados import clave
from asistente.fichas import FichaNoValida, ficha_a_dict, ficha_desde_ffprobe
from asistente.proyecto import plantilla_del_proyecto
from asistente.sonda import SondaFallida, sondear
from asistente.trabajos import Cancelado, ErrorParaUsuario

TIPOS_CON_CANCION = ("videoclip", "reel")
CARPETA_SI_NO_HAY = "Música"
DURACION_MINIMA = 30        # s: un audio suelto más corto no se propone como canción
_PALABRAS = ("cancion", "musica", "music", "song")
_NINGUNA = ""               # guardado en `datos.cancion`: el montador dijo «sin canción»


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def es_de_musica(carpeta: str) -> bool:
    return any(palabra in _sin_tildes(carpeta) for palabra in _PALABRAS)


def proponer(fichas: list, carpetas: dict, tipo: str | None) -> Path | None:
    """El audio que haya en la carpeta de música del proyecto; si no, en videoclip y reel, el único
    audio suelto largo. Si hay varios donde elegir, ninguno: que lo diga el montador."""
    audios = [f for f in fichas if f.tipo == "audio"]
    en_musica = [f for f in audios if any(es_de_musica(parte) for parte in carpetas.get(f.ruta, ()))]
    if len(en_musica) == 1:
        return en_musica[0].ruta
    if en_musica or tipo not in TIPOS_CON_CANCION:
        return None
    largos = [f for f in audios if float(f.duracion) >= DURACION_MINIMA]
    return largos[0].ruta if len(largos) == 1 else None


def elegida(con, proyecto: Path, fichas: list, carpetas: dict, tipo: str | None) -> Path | None:
    """La que eligió el montador (o ninguna, si dijo que no hay); si no ha dicho nada, la propuesta."""
    guardada = bd.leer_dato(con, "cancion")
    if guardada == _NINGUNA:
        return None
    if guardada is not None:
        for f in fichas:
            if f.tipo == "audio" and clave(f.ruta, proyecto) == guardada:
                return f.ruta
    return proponer(fichas, carpetas, tipo)


def elegir(con, proyecto: Path, ruta: Path | None) -> None:
    bd.poner_dato(con, "cancion", _NINGUNA if ruta is None else clave(Path(ruta), Path(proyecto)))


def carpeta_de_musica(con) -> PurePosixPath:
    for carpeta in plantilla_del_proyecto(con).carpetas:
        if es_de_musica(carpeta):
            return PurePosixPath(carpeta)
    return PurePosixPath(CARPETA_SI_NO_HAY)


def anadir(ctx, con, proyecto: Path, origen: Path, ffprobe: Path) -> Path:
    """Copia la canción a la carpeta de música del proyecto, la apunta como material y la deja elegida."""
    proyecto, origen = Path(proyecto), Path(origen)
    try:
        ficha = ficha_desde_ffprobe(sondear(origen, ffprobe), origen, origen.stat().st_mtime)
    except (SondaFallida, FichaNoValida, OSError) as error:
        raise ErrorParaUsuario("No he podido leer ese archivo como sonido. Prueba con un WAV o un MP3.",
                               str(getattr(error, "mensaje", None) or error)) from error
    if ficha.tipo != "audio":
        raise ErrorParaUsuario("Ese archivo no es de sonido. La canción tiene que ser un WAV, MP3 o parecido.",
                               str(origen))
    relativa = carpeta_de_musica(con) / origen.name
    destino = proyecto / relativa
    tamano = origen.stat().st_size
    ya = con.execute("SELECT 1 FROM archivos WHERE destino = ? AND tamano = ? AND estado = 'verificado'",
                     (relativa.as_posix(), tamano)).fetchone()
    if ya and destino.exists() and destino.stat().st_size == tamano:    # la misma, añadida antes
        elegir(con, proyecto, destino)
        return destino
    if destino.exists():
        raise ErrorParaUsuario(f"Ya hay otro archivo que se llama «{origen.name}» en la carpeta de música del "
                               "proyecto. Cambia el nombre de la canción y vuelve a añadirla.", str(destino))
    ctx.progreso(0, None, f"Copiando {origen.name}…")
    try:
        huella = copiar_verificado(origen, [destino], lambda _: None, lambda: _cancelado(ctx))
    except DiscoLleno as error:
        raise ErrorParaUsuario("No queda sitio en el disco del proyecto para copiar la canción.", str(error)) from error
    except FalloCopia as error:
        raise ErrorParaUsuario("No he podido copiar la canción. El original no se ha tocado.", str(error)) from error
    ficha_dict = ficha_a_dict(ficha)
    with con:
        importacion = con.execute(
            "INSERT INTO importaciones(creada, origenes, modo, copia_seguridad, estado, resumen) "
            "VALUES (?, ?, 'copiar', NULL, 'terminada', ?)",
            (datetime.now().isoformat(timespec="seconds"), json.dumps([str(origen)], ensure_ascii=False),
             json.dumps({"cancion": True}))).lastrowid
        con.execute(
            "INSERT INTO archivos(importacion_id, origen, tamano, mtime_ns, clase, destino, huella, estado, ficha) "
            "VALUES (?, ?, ?, ?, 'audio', ?, ?, 'verificado', ?)",
            (importacion, str(origen), tamano, origen.stat().st_mtime_ns, relativa.as_posix(), huella,
             json.dumps(ficha_dict, ensure_ascii=False)))
    elegir(con, proyecto, destino)
    return destino


def _cancelado(ctx) -> bool:
    try:
        ctx.comprobar_cancelado()
    except Cancelado:
        return True
    return False


def _texto_directo(fichas: list) -> str:
    camaras = len({f.camara for f in fichas if f.tipo == "video"})
    hay_grabadora = any(f.tipo == "audio" for f in fichas)
    if camaras == 1:
        return "La cámara y la grabadora."
    if hay_grabadora:
        return f"{camaras} cámaras y la grabadora entre sí."
    return f"{camaras} cámaras entre sí."


def resumen(con, proyecto: Path, fichas: list, carpetas: dict, tipo: str | None) -> dict:
    """Lo que enseña Preparar del paso de sonido: qué hará en este proyecto y la canción para elegir."""
    from asistente.plan_sincronia import hay_algo_que_sincronizar   # (evita una importación circular)
    proyecto = Path(proyecto)
    ruta = elegida(con, proyecto, fichas, carpetas, tipo)
    audios = [{"ruta": clave(f.ruta, proyecto), "nombre": f.ruta.name,
               "carpeta": "/".join(carpetas.get(f.ruta, ()))} for f in fichas if f.tipo == "audio"]
    if ruta is not None:
        plan = f"Cada toma con la canción «{ruta.name}»."
    elif hay_algo_que_sincronizar(fichas, None):
        plan = _texto_directo(fichas)
    else:
        plan = "No hay nada que sincronizar: hace falta una canción, o audio de grabadora, o dos cámaras."
    from asistente.montaje import _formato_mayoritario
    videos = [f for f in fichas if f.tipo == "video" and f.fps]
    fps = float(_formato_mayoritario(videos).fps) if videos else None
    return {"plan": plan, "cancion": clave(ruta, proyecto) if ruta is not None else None, "audios": audios,
            "ofrecer_cancion": tipo in TIPOS_CON_CANCION or ruta is not None, "fps": fps}


def elegir_por_clave(con, proyecto: Path, fichas: list, valor: str | None) -> None:
    """Elegir desde la pantalla: llega la ruta relativa de uno de los audios del proyecto (o nada)."""
    if not valor:
        elegir(con, proyecto, None)
        return
    for f in fichas:
        if f.tipo == "audio" and clave(f.ruta, Path(proyecto)) == valor:
            elegir(con, proyecto, f.ruta)
            return
    raise ErrorParaUsuario("Esa canción ya no está en el proyecto. Vuelve a abrir Preparar.", valor)
