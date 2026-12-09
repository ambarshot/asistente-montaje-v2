"""Trabajo «Analizar»: decide dónde va cada archivo antes de copiar nada (solo lee el material).

Guarda el plan en la base de datos del proyecto (una importación «analizada» y una fila por
archivo «pendiente» o «repetido») y devuelve el resumen que ve el usuario, con el espacio.
Repetidos: solo por contenido (mismo tamaño y misma huella xxh64), nunca por nombre.
"""

import dataclasses
import json
import logging
import os
import shutil
from collections import defaultdict
from datetime import datetime
from pathlib import Path, PurePosixPath

from asistente import bd
from asistente.copia import huella_archivo
from asistente.camaras import CAMARA_DESCONOCIDA, ajustar_derivados, original_de
from asistente.fechas import aviso_fecha, carpeta_del_dia, fechas_dudosas
from asistente.fichas import FichaNoValida, camara_por_carpeta, ficha_a_dict, ficha_de_dict, ficha_desde_ffprobe
from asistente.marcas import sony
from asistente.montaje import dia_de_rodaje
from asistente.nombres import mismo_disco_fisico, nombre_seguro, validar_destinos
from asistente.proyecto import plantilla_del_proyecto
from asistente.rutas import buscar_herramienta
from asistente.sonda import SondaFallida, sondear
from asistente.tarjetas import Entrada, clasificar
from asistente.trabajos import Cancelado, ErrorParaUsuario

registro = logging.getLogger(__name__)

MARGEN = 1.02
RUTA_LARGA = 240
AVISO_DONDE_ESTA = ("Usas el material donde está: el XML depende de que no muevas ni renombres los "
                    "originales ni desconectes el disco. Si lo haces, el editor no encontrará los clips.")


@dataclasses.dataclass
class _Fila:
    entrada: Entrada
    clase: str
    destino: str = ""
    estado: str = "pendiente"
    ficha: dict | None = None
    huella: str | None = None
    repetido_de: int | None = None   # id en la base de datos (de otra importación)
    repetido_de_fila: "_Fila | None" = None   # dentro de esta misma importación
    incidencia: str | None = None
    camara: str = ""
    serie: str = ""
    id: int | None = None


def _relativa_a_tarjeta(e: Entrada) -> PurePosixPath:
    partes = PurePosixPath(e.relativa.replace("\\", "/")).parts
    if e.tarjeta in partes[:-1]:
        partes = partes[partes.index(e.tarjeta) + 1:]
    return PurePosixPath(*partes)


def _carpeta_de_camara(con, modelo: str, serie: str) -> str:
    """Dos cámaras del mismo modelo con números de serie distintos → «Modelo» y «Modelo 2»."""
    fila = con.execute("SELECT carpeta FROM camaras WHERE modelo = ? AND serie = ?", (modelo, serie)).fetchone()
    if fila:
        return fila[0]
    base = nombre_seguro(modelo)
    usadas = {f[0].lower() for f in con.execute("SELECT carpeta FROM camaras WHERE modelo = ?", (modelo,))}
    carpeta, numero = base, 2
    while carpeta.lower() in usadas:
        carpeta, numero = f"{base} {numero}", numero + 1
    with con:
        con.execute("INSERT INTO camaras(modelo, serie, carpeta) VALUES (?, ?, ?)", (modelo, serie, carpeta))
    return carpeta


def _leer_medio(ctx, fila: _Fila, ffprobe: Path, sony_xml: dict, modo: str = "copiar") -> None:
    """Pasa ffprobe y deja en la fila la ficha, la clase real y la cámara. Si no se puede leer → revisar."""
    e = fila.entrada
    destino = ("Lo copio a la carpeta de revisar." if modo == "copiar"
               else "Se queda donde está y sale en el informe para que lo revises.")
    if fila.clase == "foto":
        fecha = datetime.fromtimestamp(e.mtime_ns / 1e9)
        fila.camara, fila.ficha = camara_por_carpeta(e.ruta), {"fecha": fecha.isoformat()}
        return
    try:
        ficha = ficha_desde_ffprobe(sondear(e.ruta, ffprobe), e.ruta, e.mtime_ns / 1e9)
    except (SondaFallida, FichaNoValida, OSError) as error:
        mensaje = getattr(error, "mensaje", None) or str(error)
        fila.clase, fila.incidencia = "revisar", mensaje
        ctx.incidencia(f"«{e.relativa}»: {mensaje} {destino}")
        return
    except Exception as error:  # un archivo raro nunca tumba el trabajo
        registro.exception("Fallo inesperado leyendo %s", e.ruta)
        fila.clase, fila.incidencia = "revisar", str(error)
        ctx.incidencia(f"«{e.relativa}»: no he podido leerlo ({error}). {destino}")
        return
    fila.clase = ficha.tipo
    fila.camara, fila.serie = ficha.camara, ""
    if sony_xml.get("modelo"):
        fila.camara, fila.serie = sony_xml["modelo"], sony_xml.get("serie") or ""
    if ficha.tc_inicio is None and sony_xml.get("tc"):
        ficha = dataclasses.replace(ficha, tc_inicio=sony_xml["tc"])
    fila.ficha = ficha_a_dict(ficha)


def _ajustar_camaras_y_fechas(ctx, filas: list[_Fila]) -> None:
    """Con todo leído: los derivados (C0363_stabilized.mp4) con la cámara de su original, y las fechas que no
    son de fiar (grabadora sin la fecha puesta) marcadas para que no creen una carpeta con ese día."""
    leidas = [f for f in filas if f.clase in ("video", "audio") and f.ficha and "camara" in f.ficha]
    fichas = [dataclasses.replace(ficha_de_dict(f.ficha), camara=f.camara) for f in leidas]
    fichas, avisos = ajustar_derivados(fichas)
    for aviso in avisos:
        ctx.incidencia(aviso)
    serie_de = {f.entrada.ruta.stem.lower(): f.serie for f in leidas if original_de(f.entrada.ruta.name) is None}
    dudosas = fechas_dudosas(fichas)
    sin_fecha = []
    for fila, ficha in zip(leidas, fichas):
        base = original_de(fila.entrada.ruta.name)
        if base is not None and base.lower() in serie_de and ficha.camara != CAMARA_DESCONOCIDA:
            fila.serie = serie_de[base.lower()]      # misma cámara = mismo modelo y número de serie (misma carpeta)
        fila.camara = ficha.camara
        fila.ficha.update(camara=ficha.camara, fecha=ficha.fecha.isoformat())
        if ficha.ruta in dudosas:
            fila.ficha["fecha_dudosa"] = True
            sin_fecha.append((fila.entrada.relativa, ficha.fecha))
    if sin_fecha:
        ctx.incidencia(aviso_fecha(sin_fecha))


def _nombre_libre(carpeta: PurePosixPath, nombre: str, ocupado) -> tuple[str, str]:
    """(nombre libre, sufijo añadido). Nunca se pisa nada: «C0001.MP4» → «C0001 (2).MP4»."""
    tallo, ext = os.path.splitext(nombre)
    candidato, numero, sufijo = nombre, 2, ""
    while ocupado((carpeta / candidato).as_posix()):
        sufijo = f" ({numero})"
        candidato, numero = f"{tallo}{sufijo}{ext}", numero + 1
    return candidato, sufijo


def _nombre_auxiliar(aux: Path, principal: Path, sufijo: str) -> str:
    if not sufijo:
        return aux.name
    if aux.stem.lower().startswith(principal.stem.lower()):  # C0001M01.XML → C0001 (2)M01.XML
        n = len(principal.stem)
        return f"{aux.stem[:n]}{sufijo}{aux.stem[n:]}{aux.suffix}"
    return f"{aux.stem}{sufijo}{aux.suffix}"   # GL010001.LRF → GL010001 (2).LRF


def _unidad(ruta: Path) -> str:
    return Path(os.path.abspath(ruta)).drive.upper() or str(Path(os.path.abspath(ruta)).anchor)


def _libre(ruta: Path) -> int:
    actual = Path(os.path.abspath(ruta))
    while not actual.exists() and actual.parent != actual:
        actual = actual.parent
    try:
        return shutil.disk_usage(actual).free
    except OSError:
        return 0


def analizar(ctx, proyecto: Path, origenes: list[Path], modo: str, copia: Path | None) -> dict:
    proyecto = Path(proyecto)
    origenes = list(dict.fromkeys(Path(o) for o in origenes))
    if modo not in ("copiar", "donde_esta"):
        raise ErrorParaUsuario("Modo de importación desconocido.", modo)
    copia = Path(copia) if copia and modo == "copiar" else None
    validar_destinos(origenes, proyecto, copia)
    ffprobe = buscar_herramienta("ffprobe")
    if ffprobe is None:
        raise ErrorParaUsuario("Falta una pieza de la app (ffprobe). Vuelve a instalarla.")

    con = bd.abrir_bd(proyecto)
    try:
        return _analizar(ctx, con, proyecto, origenes, modo, copia, ffprobe)
    finally:
        con.close()


def _cancelado(ctx) -> bool:
    try:
        ctx.comprobar_cancelado()
        return False
    except Cancelado:
        return True


class _CtxQueAnota:
    """Pasa todo al contexto real y además guarda las incidencias para el informe."""

    def __init__(self, ctx):
        self._ctx, self.incidencias = ctx, []

    def incidencia(self, texto: str) -> None:
        self.incidencias.append(texto)
        self._ctx.incidencia(texto)

    def __getattr__(self, nombre):
        return getattr(self._ctx, nombre)


def _analizar(ctx, con, proyecto, origenes, modo, copia, ffprobe) -> dict:
    ctx = _CtxQueAnota(ctx)
    plantilla = plantilla_del_proyecto(con)
    ctx.progreso(0, None, "Buscando archivos…")
    entradas: list[Entrada] = []
    for origen in origenes:
        ctx.comprobar_cancelado()
        entradas += clasificar(ctx, origen)
    filas = [_Fila(e, e.clase) for e in entradas]

    # 1. Leer cada medio (ffprobe) y el XML de Sony de su auxiliar.
    xml_de = {e.principal: e.ruta for e in entradas if e.clase == "auxiliar" and e.ruta.suffix.lower() == ".xml"}
    medios = [f for f in filas if f.clase in ("video", "audio", "foto")]
    for numero, fila in enumerate(medios, start=1):
        ctx.comprobar_cancelado()
        ctx.progreso(numero - 1, len(medios), f"Leyendo {numero} de {len(medios)}")
        xml = xml_de.get(fila.entrada.ruta)
        _leer_medio(ctx, fila, ffprobe, sony.leer_xml(xml) if xml else {}, modo)

    _ajustar_camaras_y_fechas(ctx, filas)

    # 2. Repetidos por contenido (solo al copiar): mismo tamaño → se compara la huella.
    huellas: dict[Path, str | None] = {}

    def huella(fila: _Fila) -> str | None:
        """None si no se deja leer: entonces no se da por repetido y se intentará copiar (y avisar)."""
        if fila.entrada.ruta not in huellas:
            ctx.comprobar_cancelado()
            ctx.progreso(0, None, f"Comparando «{fila.entrada.ruta.name}» con otros del mismo tamaño…")
            try:
                huellas[fila.entrada.ruta] = huella_archivo(fila.entrada.ruta, cancelado=lambda: _cancelado(ctx))
            except OSError as error:
                huellas[fila.entrada.ruta] = None
                ctx.incidencia(f"«{fila.entrada.ruta.name}»: no he podido leerlo entero para buscar repetidos "
                               f"({error.strerror or error}). Lo intentaré copiar igualmente.")
        fila.huella = huellas[fila.entrada.ruta]
        return fila.huella

    # Lo ya importado solo cuenta si su copia sigue en el proyecto con el mismo tamaño.
    previas = defaultdict(list)
    for f in con.execute("SELECT id, tamano, huella, destino FROM archivos WHERE estado = 'verificado' "
                         "AND huella IS NOT NULL AND clase != 'sistema'"):
        try:
            sigue = (proyecto / f["destino"]).stat().st_size == f["tamano"]
        except OSError:
            sigue = False
        if sigue:
            previas[f["tamano"]].append(f)
    vistas: dict[int, list[_Fila]] = defaultdict(list)
    if modo == "copiar":
        ctx.progreso(0, None, "Buscando archivos repetidos…")
        for fila in filas:
            if fila.clase in ("sistema", "auxiliar") or fila.entrada.tamano == 0:
                continue  # los auxiliares siguen a su clip: nunca se descartan por su cuenta
            tamano = fila.entrada.tamano
            for previa in previas.get(tamano, []):
                if huella(fila) is not None and huella(fila) == previa["huella"]:
                    fila.estado, fila.repetido_de, fila.destino = "repetido", previa["id"], previa["destino"]
                    break
            else:
                for otra in vistas[tamano]:
                    if huella(fila) is not None and huella(fila) == huella(otra):
                        fila.estado, fila.repetido_de_fila = "repetido", otra
                        break
            if fila.estado != "repetido":
                vistas[tamano].append(fila)

    # 3. Destinos. Nada se pisa: ni otro archivo del plan ni lo que ya hay en el proyecto.
    ocupados = {f[0].lower() for f in con.execute(
        "SELECT destino FROM archivos WHERE estado IN ('verificado', 'pendiente') "
        "AND importacion_id IN (SELECT id FROM importaciones WHERE estado != 'analizada')")}

    raiz_copia = copia / proyecto.name if copia is not None else None

    def ocupado(relativa: str) -> bool:  # en el proyecto o en la copia de seguridad
        return (relativa.lower() in ocupados or (proyecto / relativa).exists()
                or (raiz_copia is not None and (raiz_copia / relativa).exists()))

    # Carpeta de cámara en orden de rodaje: la cámara que graba antes se queda el nombre sin número.
    camaras = [f for f in filas if f.clase in ("video", "audio", "foto") and f.ficha]
    for fila in sorted(camaras, key=lambda f: (f.ficha["fecha"], str(f.entrada.ruta).lower())):
        fila.camara = _carpeta_de_camara(con, fila.camara or "Sin cámara", fila.serie)
        if "camara" in fila.ficha:   # el XML usa el mismo nombre que la carpeta (también sin copiar)
            fila.ficha["camara"] = fila.camara

    ahora = con.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM importaciones").fetchone()[0]
    principales = [f for f in filas if f.clase != "auxiliar"]
    for fila in principales:
        e = fila.entrada
        if modo == "donde_esta":
            fila.destino = str(e.ruta)
            continue
        if fila.clase == "sistema":
            fila.destino = (PurePosixPath("_asistente", "tarjetas", f"{ahora} {nombre_seguro(e.tarjeta)}")
                            / _relativa_a_tarjeta(e)).as_posix()
            continue
        if fila.estado == "repetido":
            continue
        if fila.clase in ("video", "audio", "foto"):
            fecha = datetime.fromisoformat(fila.ficha["fecha"])
            dia = carpeta_del_dia(fecha, bool(fila.ficha.get("fecha_dudosa")))
            carpeta = plantilla.carpeta_para(fila.clase, dia, fila.camara, e.tarjeta)
            nombre = e.ruta.name
        elif fila.clase == "revisar":
            relativa = _relativa_a_tarjeta(e)
            carpeta = plantilla.carpeta_para("revisar", "", "", e.tarjeta) / relativa.parent
            nombre = relativa.name
        else:
            carpeta, nombre = plantilla.carpeta_para(fila.clase, "", "", e.tarjeta), e.ruta.name
        nombre, _ = _nombre_libre(carpeta, nombre, ocupado)
        fila.destino = (carpeta / nombre).as_posix()
        ocupados.add(fila.destino.lower())
    for fila in principales:
        if fila.repetido_de_fila is not None:
            fila.destino = fila.repetido_de_fila.destino

    por_ruta = {f.entrada.ruta: f for f in principales}
    for fila in filas:
        if fila.clase != "auxiliar":
            continue
        e = fila.entrada
        if modo == "donde_esta":
            fila.destino = str(e.ruta)
            continue
        principal = por_ruta[e.principal]
        destino_clip = PurePosixPath(principal.destino)
        extra = ""   # « (2)» si el clip se renombró
        if destino_clip.stem.lower().startswith(e.principal.stem.lower()):
            extra = destino_clip.stem[len(e.principal.stem):]
        nombre = _nombre_auxiliar(e.ruta, e.principal, extra)
        if principal.estado == "repetido":   # su clip ya está en el proyecto: el auxiliar tampoco se copia
            fila.estado, fila.destino = "repetido", (destino_clip.parent / nombre).as_posix()
            continue
        nombre, _ = _nombre_libre(destino_clip.parent, nombre, ocupado)
        fila.destino = (destino_clip.parent / nombre).as_posix()
        ocupados.add(fila.destino.lower())

    # 4. Avisos.
    avisos = []
    if modo == "donde_esta":
        avisos.append(AVISO_DONDE_ESTA)
    largas = [f for f in filas if modo == "copiar" and f.estado == "pendiente"
              and len(str(proyecto / f.destino)) > RUTA_LARGA]
    if largas:
        avisos.append(f"Hay {len(largas)} rutas muy largas (más de {RUTA_LARGA} caracteres): algunos programas "
                      "no las abren. Mejor crea el proyecto en una carpeta con una ruta más corta.")
    sin_serie = defaultdict(set)
    for f in filas:
        if f.clase == "video" and f.estado == "pendiente" and not f.serie and f.ficha:
            sin_serie[f.camara or f.ficha.get("camara", "")].add(f.entrada.tarjeta)
    for camara, tarjetas in sorted(sin_serie.items()):
        if len(tarjetas) > 1:
            nombres = ", ".join(f"«{t}»" for t in sorted(tarjetas))
            avisos.append(f"En la carpeta «{camara}» hay clips de {nombres}. Esa cámara no guarda número de serie: "
                          "puede que sean dos aparatos del mismo modelo y queden mezclados.")
    if copia is not None and mismo_disco_fisico(proyecto, copia):
        avisos.append("La copia de seguridad está en el mismo disco que el proyecto: si ese disco falla, "
                      "se pierden las dos. Mejor usa otro disco.")

    # 5. Espacio por unidad (proyecto y copia en la misma unidad suman).
    bytes_a_copiar = sum(f.entrada.tamano for f in filas if f.estado == "pendiente") if modo == "copiar" else 0
    espacio = []
    if bytes_a_copiar:
        destinos = [proyecto] + ([copia] if copia is not None else [])
        por_unidad: dict[str, list[Path]] = defaultdict(list)
        for d in destinos:
            por_unidad[_unidad(d)].append(d)
        for unidad, rutas in por_unidad.items():
            necesario = int(bytes_a_copiar * len(rutas) * MARGEN)
            libre = _libre(rutas[0])
            espacio.append({"unidad": unidad, "necesario": necesario, "libre": libre, "suficiente": libre >= necesario})

    # 6. Guardar: sustituye una importación analizada sin empezar.
    utiles = [f for f in filas if f.estado != "repetido"]
    resumen = {
        "videos": sum(f.clase == "video" for f in utiles), "audios": sum(f.clase == "audio" for f in utiles),
        "fotos": sum(f.clase == "foto" for f in utiles), "documentos": sum(f.clase == "documento" for f in utiles),
        "revisar": sum(f.clase == "revisar" for f in utiles),
        "repetidos": sum(f.estado == "repetido" and f.clase != "auxiliar" for f in filas),
        "camaras": sorted({f.camara for f in utiles if f.clase in ("video", "audio", "foto") and f.camara}),
        "dias": sorted({dia_de_rodaje(datetime.fromisoformat(f.ficha["fecha"])).isoformat()
                        for f in utiles if f.ficha and not f.ficha.get("fecha_dudosa")}),
        "bytes_a_copiar": bytes_a_copiar, "espacio": espacio, "avisos": avisos,
        "incidencias": ctx.incidencias,
    }
    ctx.comprobar_cancelado()
    with con:
        viejas = [f[0] for f in con.execute("SELECT id FROM importaciones WHERE estado = 'analizada'")]
        for vieja in viejas:
            con.execute("DELETE FROM archivos WHERE importacion_id = ?", (vieja,))
            con.execute("DELETE FROM importaciones WHERE id = ?", (vieja,))
        cursor = con.execute(
            "INSERT INTO importaciones(creada, origenes, modo, copia_seguridad, estado, resumen) "
            "VALUES (?, ?, ?, ?, 'analizada', ?)",
            (datetime.now().isoformat(timespec="seconds"), json.dumps([str(o) for o in origenes], ensure_ascii=False),
             modo, str(copia) if copia else None, json.dumps(resumen, ensure_ascii=False)))
        importacion = cursor.lastrowid
        for fila in filas:   # en orden: el original de un repetido siempre va antes
            if fila.clase == "sistema" and modo == "copiar":
                fila.destino = fila.destino.replace(f"/tarjetas/{ahora} ", f"/tarjetas/{importacion} ", 1)
            repetido_de = fila.repetido_de_fila.id if fila.repetido_de_fila else fila.repetido_de
            e = fila.entrada
            fila.id = con.execute(
                "INSERT INTO archivos(importacion_id, origen, tamano, mtime_ns, clase, destino, huella, estado, "
                "repetido_de, ficha, incidencia, tarjeta) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (importacion, str(e.ruta), e.tamano, e.mtime_ns, fila.clase, fila.destino, fila.huella, fila.estado,
                 repetido_de, json.dumps(fila.ficha, ensure_ascii=False) if fila.ficha and "tipo" in fila.ficha else None,
                 fila.incidencia, e.tarjeta)).lastrowid
    return {"importacion": importacion, **resumen}
