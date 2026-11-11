"""Trabajo «Importar»: ejecuta el plan de una importación analizada, archivo a archivo.

El estado de cada archivo se apunta en la base de datos al terminarlo: así, si se cancela, se
llena el disco, se desconecta la tarjeta o se cierra la app, volver a lanzarlo continúa donde
se quedó sin repetir lo verificado. Al final, XML del proyecto (todo lo importado) e informe.
"""

import dataclasses
import json
import logging
import time
from pathlib import Path, PurePosixPath

from asistente import bd
from asistente.copia import DiscoLleno, FalloCopia, copiar_verificado, huella_archivo
from asistente.crear_xml import xml_de_fichas
from asistente.fichas import ficha_de_dict
from asistente.informe import escribir_informe, tamano_legible
from asistente.montaje import dia_de_rodaje
from asistente.proyecto import plantilla_del_proyecto
from asistente.salida import carpeta_xml
from asistente.trabajos import Cancelado, ErrorParaUsuario

registro = logging.getLogger(__name__)

_FASES = {"lectura": "no he podido leer el original", "escritura": "no he podido escribir la copia",
          "verificacion": "la copia no ha salido idéntica al original"}


ETIQUETA_RAPIDO = "rápido para empezar"   # el XML de la importación; el de Preparar será «preparado»


def _cancelado(ctx) -> bool:
    try:
        ctx.comprobar_cancelado()
        return False
    except Cancelado:
        return True


def _poner_estado(con, importacion: int, estado: str) -> None:
    with con:
        con.execute("UPDATE importaciones SET estado = ? WHERE id = ?", (estado, importacion))


def _limpiar_partes(carpeta: Path) -> None:
    """Restos «.parte» de un cierre brusco: son copias a medias nuestras, nunca material."""
    if carpeta.is_dir():
        for resto in carpeta.rglob("*.parte"):
            try:
                resto.unlink()
            except OSError as error:
                registro.warning("No he podido borrar %s: %s", resto, error)


_VERBOS = {"comprobando": "Comprobando", "copiando": "Copiando", "verificando": "Verificando"}


def _texto_progreso(nombre: str, fase: str, numero: int, total: int, hecho: int, bytes_total: int,
                    inicio: float) -> str:
    """Dos líneas: qué archivo y qué se hace con él; luego cuánto va y cuánto queda."""
    texto = (f"{_VERBOS[fase]} «{nombre}»\n"
             f"Archivo {numero} de {total}. {tamano_legible(hecho)} de {tamano_legible(bytes_total)}.")
    transcurrido = time.monotonic() - inicio
    if hecho and transcurrido > 3:
        restante = transcurrido * (bytes_total - hecho) / hecho
        texto += f" Quedan unos {max(1, round(restante / 60))} min." if restante >= 60 else " Queda menos de un minuto."
    return texto


def _consejo(nombre: str) -> str:
    return (f"No formatees la tarjeta: «{nombre}» solo está en el original. Cópialo a mano desde allí, "
            "o vuelve a importar esa tarjeta: lo ya copiado se reconoce como repetido y solo se copia lo que falta.")


def importar(ctx, proyecto: Path, importacion: int, crear_xml: bool = True) -> dict:
    proyecto = Path(proyecto)
    con = bd.abrir_bd(proyecto)
    try:
        return _importar(ctx, con, proyecto, importacion, crear_xml)
    finally:
        con.close()


def _copiar(ctx, con, proyecto: Path, imp: dict, copia: Path | None) -> None:
    origenes = [Path(o) for o in json.loads(imp["origenes"])]
    filas = [dict(f) for f in con.execute(
        "SELECT * FROM archivos WHERE importacion_id = ? AND estado IN ('pendiente', 'error') ORDER BY id",
        (imp["id"],))]
    _limpiar_partes(proyecto)
    if copia is not None:
        _limpiar_partes(copia)
    bytes_total, hecho, inicio = sum(f["tamano"] for f in filas), 0, time.monotonic()
    for numero, fila in enumerate(filas, start=1):
        ctx.comprobar_cancelado()
        origen = Path(fila["origen"])
        en_curso = {"bytes": 0, "fase": "copiando"}

        def informar(fase=None, bytes_=0, numero=numero, nombre=origen.name):
            en_curso["fase"] = fase or en_curso["fase"]
            en_curso["bytes"] += bytes_
            ya = hecho + en_curso["bytes"]
            ctx.progreso(ya, bytes_total or None,
                         _texto_progreso(nombre, en_curso["fase"], numero, len(filas), ya, bytes_total, inicio))

        informar("copiando")
        if not origen.exists():
            perdida = next((o for o in origenes if origen.is_relative_to(o) and not o.exists()), None)
            if perdida is not None:
                raise ErrorParaUsuario(f"No encuentro «{perdida}». Conecta la tarjeta o el disco y pulsa Continuar.",
                                       str(origen))
        if not proyecto.is_dir():
            raise ErrorParaUsuario("No encuentro la carpeta del proyecto. Conecta su disco y pulsa Continuar.",
                                   str(proyecto))
        if copia is not None and not Path(copia.anchor).exists():
            raise ErrorParaUsuario("No encuentro el disco de la copia de seguridad. Conéctalo y pulsa Continuar.",
                                   str(copia))
        destinos = [proyecto / fila["destino"]] + ([copia / fila["destino"]] if copia is not None else [])
        estado, huella, incidencia = "verificado", fila["huella"], None
        try:
            faltan = []
            for destino in destinos:  # lo que ya está copiado y es idéntico no se copia otra vez
                if destino.exists():
                    informar("comprobando")
                    huella = huella or huella_archivo(origen, cancelado=lambda: _cancelado(ctx))
                    if destino.stat().st_size != fila["tamano"] or huella_archivo(
                            destino, sin_cache=True, cancelado=lambda: _cancelado(ctx)) != huella:
                        raise FalloCopia("escritura", f"Ya hay otro archivo distinto en «{destino}».")
                else:
                    faltan.append(destino)
            if faltan:
                huella = copiar_verificado(origen, faltan, lambda n: informar(bytes_=n), lambda: _cancelado(ctx),
                                           fase=informar)
        except FalloCopia as error:
            estado = "error"
            incidencia = f"{_FASES.get(error.fase, error.fase).capitalize()}: {error.detalle}"
            ctx.incidencia(f"«{origen.name}»: {incidencia}")
        except OSError as error:  # p. ej. el original existe pero no se deja leer
            estado, incidencia = "error", f"No he podido copiarlo: {error.strerror or error}"
            ctx.incidencia(f"«{origen.name}»: {incidencia}")
        with con:
            con.execute("UPDATE archivos SET estado = ?, huella = ?, incidencia = ? WHERE id = ?",
                        (estado, huella, incidencia, fila["id"]))
        hecho += fila["tamano"]
        if estado == "error":
            sustituto = _sustituto(con, imp["id"], fila)
            if sustituto is not None:
                filas.append(sustituto)
                bytes_total += sustituto["tamano"]
        elif fila["repetido_de"] is not None:
            _resuelto_con(con, imp["id"], fila)
    ctx.progreso(bytes_total, bytes_total or None, "Copia terminada")


def _sustituto(con, importacion: int, fallida: dict) -> dict | None:
    """Si el original no se ha podido copiar y en esta importación hay otro idéntico (de otra tarjeta),
    se copia ese al mismo destino. Se marca «pendiente» y guarda en repetido_de el original al que sustituye."""
    raiz = fallida["repetido_de"] if fallida["repetido_de"] is not None else fallida["id"]
    otra = con.execute("SELECT * FROM archivos WHERE importacion_id = ? AND repetido_de = ? AND estado = 'repetido' "
                       "AND clase != 'auxiliar' ORDER BY id LIMIT 1", (importacion, raiz)).fetchone()
    if otra is None:
        return None
    with con:
        con.execute("UPDATE archivos SET estado = 'pendiente' WHERE id = ?", (otra["id"],))
    return {**dict(otra), "estado": "pendiente"}


def _resuelto_con(con, importacion: int, copiada: dict) -> None:
    """Un sustituto verificado: el original que falló (y otros sustitutos fallidos) pasan a repetidos de él."""
    raiz = copiada["repetido_de"]
    texto = (f"No he podido copiar este original; he copiado su copia idéntica «{copiada['origen']}», "
             "que ya está verificada.")
    with con:
        con.execute("UPDATE archivos SET estado = 'repetido', repetido_de = ?, incidencia = ? "
                    "WHERE importacion_id = ? AND estado = 'error' AND (id = ? OR repetido_de = ?)",
                    (copiada["id"], texto, importacion, raiz, raiz))
        con.execute("UPDATE archivos SET repetido_de = NULL WHERE id = ?", (copiada["id"],))


def _fichas_del_proyecto(con, proyecto: Path) -> tuple[list, dict]:
    """Todo el vídeo y sonido del proyecto (lo copiado y verificado, y lo usado donde está) y, para cada
    uno, su carpeta en el proyecto: la real si se copió; la que le daría la plantilla si está donde estaba."""
    plantilla = plantilla_del_proyecto(con)
    fichas, carpetas = [], {}
    for fila in con.execute(
            "SELECT a.ficha, a.destino, a.clase, a.tarjeta, i.modo FROM archivos a "
            "JOIN importaciones i ON i.id = a.importacion_id "
            "WHERE a.ficha IS NOT NULL AND a.clase IN ('video', 'audio') AND "
            "((i.modo = 'copiar' AND a.estado = 'verificado') OR "
            " (i.modo = 'donde_esta' AND a.estado = 'pendiente' AND i.estado = 'terminada')) ORDER BY a.id"):
        ficha = ficha_de_dict(json.loads(fila["ficha"]))
        if fila["modo"] == "copiar":
            ruta, carpeta = proyecto / fila["destino"], PurePosixPath(fila["destino"]).parent
        else:
            ruta = Path(fila["destino"])
            carpeta = plantilla.carpeta_para(fila["clase"], dia_de_rodaje(ficha.fecha).isoformat(),
                                             ficha.camara or "", fila["tarjeta"] or "")
        fichas.append(dataclasses.replace(ficha, ruta=ruta))
        carpetas[ruta] = carpeta.parts
    return fichas, carpetas


def _importar(ctx, con, proyecto: Path, importacion: int, crear_xml: bool) -> dict:
    fila = con.execute("SELECT * FROM importaciones WHERE id = ?", (importacion,)).fetchone()
    if fila is None:
        raise ErrorParaUsuario("No encuentro esa importación en el proyecto.", str(importacion))
    imp = dict(fila)
    if imp["estado"] == "terminada":
        raise ErrorParaUsuario("Esta importación ya está terminada.", str(importacion))
    copia = Path(imp["copia_seguridad"]) / proyecto.name if imp["copia_seguridad"] else None
    inicio = time.monotonic()
    _poner_estado(con, importacion, "en_marcha")
    if imp["modo"] == "copiar":
        try:
            _copiar(ctx, con, proyecto, imp, copia)
        except Cancelado:
            _poner_estado(con, importacion, "cancelada")
            raise
        except DiscoLleno as error:
            _poner_estado(con, importacion, "interrumpida")
            raise ErrorParaUsuario("No queda espacio en el disco de destino. Libera espacio y pulsa Continuar: "
                                   "lo ya copiado está verificado y no se repite.", str(error)) from error
        except ErrorParaUsuario:
            _poner_estado(con, importacion, "interrumpida")
            raise
    _poner_estado(con, importacion, "terminada")

    resumen = json.loads(imp["resumen"] or "{}")
    resumen["segundos"] = round(time.monotonic() - inicio)
    with con:
        con.execute("UPDATE importaciones SET resumen = ? WHERE id = ?",
                    (json.dumps(resumen, ensure_ascii=False), importacion))

    xml = fcpxml = None
    stringouts = 0
    incidencias = []
    if crear_xml:
        ctx.progreso(0, None, "Escribiendo los XML…")
        fichas, carpetas = _fichas_del_proyecto(con, proyecto)
        if any(f.tipo == "video" for f in fichas):
            xml, fcpxml, stringouts = xml_de_fichas(
                fichas, bd.leer_dato(con, "nombre") or proyecto.name, carpeta_xml(proyecto), carpetas,
                plantilla_del_proyecto(con).bins_fijos(), etiqueta=ETIQUETA_RAPIDO)
        else:
            incidencias.append("No hay vídeos en el proyecto: no he creado el XML.")
            ctx.incidencia(incidencias[-1])
    html, csv_ = escribir_informe(proyecto, importacion, incidencias)

    cuenta = {e: n for e, n in con.execute(
        "SELECT estado, COUNT(*) FROM archivos WHERE importacion_id = ? GROUP BY estado", (importacion,))}
    copiados = con.execute("SELECT COALESCE(SUM(tamano), 0) FROM archivos WHERE importacion_id = ? "
                           "AND estado = 'verificado'", (importacion,)).fetchone()[0]
    fallidos = [{"archivo": Path(f["origen"]).name, "original": f["origen"], "motivo": f["incidencia"] or "",
                 "consejo": _consejo(Path(f["origen"]).name)}
                for f in con.execute("SELECT origen, incidencia FROM archivos WHERE importacion_id = ? "
                                     "AND estado = 'error' ORDER BY id", (importacion,))]
    return {"fallidos": fallidos, "verificados": cuenta.get("verificado", 0), "repetidos": con.execute(
                "SELECT COUNT(*) FROM archivos WHERE importacion_id = ? AND estado = 'repetido' "
                "AND clase != 'auxiliar'", (importacion,)).fetchone()[0],
            "errores": cuenta.get("error", 0), "bytes": copiados,
            "xml": str(xml) if xml else None, "stringouts": stringouts, "fcpxml": str(fcpxml) if fcpxml else None,
            "informe_html": str(html), "informe_csv": str(csv_), "carpeta": str(proyecto)}
