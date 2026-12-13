"""Transcripción completa del proyecto en TXT (UTF-8 con BOM) y Word, en `Proyecto\\Documentos\\`.

Los clips van en orden de rodaje y cada frase con el timecode del clip. Solo se reescriben si cambia el
contenido (la huella va en `_asistente\\documentos.json`): así no se toca un archivo que el montador
tenga abierto sin necesidad.
"""

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from asistente.idiomas import t
from asistente.proyecto import carpeta_del_proyecto


@dataclass
class FilaClip:
    nombre: str
    camara: str
    fecha: str                                   # «10/11/2026 21:40»
    duracion: str                                # «1 min 20 s»
    frases: list[tuple[str, str]] = field(default_factory=list)   # (timecode, texto)


def _texto(nombre_proyecto: str, filas: list[FilaClip]) -> str:
    con_voz = sum(1 for f in filas if f.frases)
    lineas = [t("documentos.titulo-txt", proyecto=nombre_proyecto),
              t("documentos.resumen", clips=len(filas), con_voz=con_voz), ""]
    for f in filas:
        lineas += [f"== {f.nombre} ==", f"{f.camara} · {f.fecha} · {f.duracion}"]
        lineas += [f"[{tc}] {texto}" for tc, texto in f.frases] or [t("documentos.sin-voz")]
        lineas.append("")
    return "\n".join(lineas)


def _docx(nombre_proyecto: str, filas: list[FilaClip], ruta: Path) -> None:
    from docx import Document
    from docx.shared import Pt, RGBColor

    doc = Document()
    doc.add_heading(t("documentos.titulo-docx", proyecto=nombre_proyecto), 0)
    gris = RGBColor(0x66, 0x66, 0x66)
    for f in filas:
        doc.add_heading(f.nombre, 2)
        datos = doc.add_paragraph().add_run(f"{f.camara} · {f.fecha} · {f.duracion}")
        datos.font.size, datos.font.color.rgb = Pt(9), gris
        if not f.frases:
            doc.add_paragraph(t("documentos.sin-voz"))
        for tc, texto in f.frases:
            p = doc.add_paragraph()
            marca = p.add_run(f"[{tc}] ")
            marca.font.name, marca.font.size, marca.font.color.rgb = "Consolas", Pt(9), gris
            p.add_run(texto)
    doc.save(str(ruta))


_reemplazar = os.replace


class DocumentoAbierto(Exception):
    """El documento está abierto en otro programa (Word): no se puede sustituir ahora."""


def _escribir_atomico(ruta: Path, escribir) -> None:
    temporal = ruta.with_name(ruta.name + ".tmp")
    try:
        escribir(temporal)
        _reemplazar(temporal, ruta)
    except PermissionError as error:
        raise DocumentoAbierto(t("documentos.abierto", archivo=ruta.name)) from error
    finally:
        temporal.unlink(missing_ok=True)


def escribir_transcripcion(proyecto: Path, nombre_proyecto: str, filas: list[FilaClip]) -> list[Path]:
    """Escribe (o deja como están, si no ha cambiado nada) los dos documentos. Devuelve sus rutas."""
    proyecto = Path(proyecto)
    carpeta = carpeta_del_proyecto(proyecto, "documentos")
    carpeta.mkdir(parents=True, exist_ok=True)
    base = t("documentos.nombre-archivo", proyecto=nombre_proyecto)
    txt, docx = carpeta / f"{base}.txt", carpeta / f"{base}.docx"
    texto = _texto(nombre_proyecto, filas)
    huella = hashlib.sha1(texto.encode("utf-8")).hexdigest()
    registro = proyecto / "_asistente" / "documentos.json"
    try:
        anterior = json.loads(registro.read_text(encoding="utf-8")).get("transcripcion")
    except (OSError, ValueError):
        anterior = None
    if anterior == huella and txt.is_file() and docx.is_file():
        return [txt, docx]
    abiertos = []
    for ruta, escribir in ((txt, lambda r: r.write_text(texto, encoding="utf-8-sig")),
                           (docx, lambda r: _docx(nombre_proyecto, filas, r))):
        try:
            _escribir_atomico(ruta, escribir)
        except DocumentoAbierto as aviso:
            abiertos.append(str(aviso))
    if abiertos:
        raise DocumentoAbierto(" ".join(abiertos))
    registro.parent.mkdir(parents=True, exist_ok=True)
    registro.write_text(json.dumps({"transcripcion": huella}), encoding="utf-8")
    return [txt, docx]
