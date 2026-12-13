"""Notas de cada clip (Fase 8): lo que dice el parte (se rehace al reimportarlo) y lo que pone el montador
a mano en Visionado (manda y nunca lo pisa el parte)."""

from dataclasses import dataclass
from pathlib import Path

from asistente.idiomas import t
from asistente.derivados import clave
from asistente.montaje import Marcador

NOTAS_VALIDAS = ("buena", "mala", "dudosa", "")


@dataclass
class InfoClip:
    escena: str = ""
    plano: str = ""
    toma: str = ""
    sonido: Path | None = None
    nota_parte: str = ""
    imagen: str = ""
    audio: str = ""
    notas_parte: str = ""
    dudoso: str = ""
    nota_manual: str = ""
    comentario: str = ""

    @property
    def nota(self) -> str:
        return self.nota_manual or self.nota_parte

    @property
    def solo_imagen(self) -> bool:
        """El parte dice imagen buena y audio malo: no cuenta como mala (decisión del autor, 2026-12-08).
        Si el parte la da por buena en conjunto, es buena; tu nota de Visionado manda siempre."""
        return (not self.nota_manual and self.nota_parte != "buena" and self.imagen == "buena"
                and self.audio == "mala")

    @property
    def nota_para_montar(self) -> str:
        """La nota que usan Selects y el bin: «» (sin nota) en vez de «mala» si solo vale la imagen."""
        return "" if self.solo_imagen else self.nota


def marcar_nota(clip, info: InfoClip) -> None:
    """Marcador en el clip con la nota (verde buena, rojo mala, azul dudosa), de quién es y el porqué."""
    if not info.nota:
        return
    de = t("notas.tuya" if info.nota_manual else "notas.parte")
    if info.solo_imagen:
        clip.marcadores.append(Marcador(t("notas.imagen-buena-audio-malo"), " · ".join(
            x for x in (t("assembly.escena-plano-toma", escena=info.escena, plano=info.plano, toma=info.toma) if info.plano else "",
                        t("notas.busca-audio"), info.notas_parte, info.comentario) if x),
            0, -1, "azul"))
        return
    detalle = [t("assembly.escena-plano-toma", escena=info.escena, plano=info.plano, toma=info.toma) if info.plano else "",
               t("notas.imagen", imagen=texto_nota(info.imagen)) if info.imagen else "",
               t("notas.audio", audio=texto_nota(info.audio)) if info.audio else "",
               info.notas_parte, info.comentario]
    clip.marcadores.append(Marcador(f"{texto_nota(info.nota).capitalize()} ({de})", " · ".join(x for x in detalle if x), 0, -1,
                                    {"buena": None, "mala": "rojo", "dudosa": "azul"}[info.nota]))


def texto_nota(nota: str) -> str:
    return t(f"web.partes.{nota}").lower() if nota in NOTAS_VALIDAS and nota else nota


def _ruta(texto: str, proyecto: Path) -> Path:
    ruta = Path(texto)
    return ruta if ruta.is_absolute() else Path(proyecto) / ruta


def clips_con_parte(con, proyecto: Path) -> set[Path]:
    """Los clips que ya tienen datos de un parte."""
    return {_ruta(f["clip"], proyecto) for f in con.execute(
        "SELECT clip FROM notas WHERE escena<>'' OR plano<>'' OR toma<>'' OR nota_parte<>'' OR notas_parte<>''")}


def guardar_parte(con, proyecto: Path, cruce, sustituir: bool = False) -> int:
    """Añade lo del parte (un parte por jornada: los clips de otras jornadas se quedan como estaban). Con
    `sustituir`, lo del parte anterior se borra entero. Lo tuyo (nota y comentario) se queda siempre."""
    with con:
        if sustituir:
            con.execute("UPDATE notas SET escena='', plano='', toma='', sonido='', nota_parte='', imagen='', "
                        "audio='', notas_parte='', dudoso=''")
        for e in cruce.emparejadas:
            f = e.fila
            datos = (f.escena, f.plano, f.toma, clave(e.sonido.ruta, proyecto) if e.sonido else "", f.valoracion,
                     f.imagen, f.audio, f.notas, f.dudoso)
            con.execute("INSERT INTO notas(clip, escena, plano, toma, sonido, nota_parte, imagen, audio, notas_parte, "
                        "dudoso) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(clip) DO UPDATE SET "
                        "escena=excluded.escena, plano=excluded.plano, toma=excluded.toma, sonido=excluded.sonido, "
                        "nota_parte=excluded.nota_parte, imagen=excluded.imagen, audio=excluded.audio, "
                        "notas_parte=excluded.notas_parte, dudoso=excluded.dudoso",
                        (clave(e.video.ruta, proyecto), *datos))
        con.execute("DELETE FROM notas WHERE escena='' AND plano='' AND toma='' AND nota_parte='' AND notas_parte='' "
                    "AND nota_manual='' AND comentario=''")
    return len(cruce.emparejadas)


def poner_nota(con, proyecto: Path, ruta: Path, nota: str, comentario: str) -> None:
    """Tu nota (buena, mala, dudosa o vacía para volver a la del parte) y tu comentario."""
    if nota not in NOTAS_VALIDAS:
        raise ValueError(t("notas.no-valida", nota=nota))
    comentario = (comentario or "").strip()[:2000]
    with con:
        con.execute("INSERT INTO notas(clip, nota_manual, comentario) VALUES (?, ?, ?) ON CONFLICT(clip) DO UPDATE "
                    "SET nota_manual=excluded.nota_manual, comentario=excluded.comentario",
                    (clave(ruta, proyecto), nota, comentario))


def info_parte(con, proyecto: Path) -> dict[Path, InfoClip]:
    salida = {}
    for fila in con.execute("SELECT * FROM notas"):
        datos = {k: fila[k] for k in fila.keys() if k != "clip"}
        datos["sonido"] = _ruta(datos["sonido"], proyecto) if datos["sonido"] else None
        salida[_ruta(fila["clip"], proyecto)] = InfoClip(**datos)
    return salida


def notas_efectivas(con, proyecto: Path) -> dict[Path, str]:
    """ruta → buena/mala/dudosa (la tuya si la hay; si no, la del parte). Sin nota, no sale."""
    return {ruta: i.nota for ruta, i in info_parte(con, proyecto).items() if i.nota}


__all__ = ["InfoClip", "clips_con_parte", "NOTAS_VALIDAS", "marcar_nota", "guardar_parte", "poner_nota", "info_parte", "notas_efectivas"]
