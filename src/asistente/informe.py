"""Informe de cada importación: HTML para leer y CSV para abrir en Excel, en `Proyecto\\Informes`."""

import csv
import io
import json
import re
from datetime import datetime
from html import escape
from pathlib import Path

from asistente.idiomas import idioma_actual, t
from asistente import bd
from asistente.derivados import clave
from asistente.montaje import NOMBRE_MULTICAMARA
from asistente.proyecto import carpeta_del_proyecto, plantilla_del_proyecto
from asistente.rutas import ruta_recurso
from asistente.salida import guardar_seguro, ruta_libre

CLASES = {"video": "informe.video", "audio": "informe.sonido", "foto": "informe.foto", "documento": "informe.documento",
          "auxiliar": "informe.auxiliar", "sistema": "informe.sistema", "revisar": "informe.revisar"}
ESTADOS = {"verificado": "informe.verificado", "repetido": "informe.repetido",
           "pendiente": "informe.pendiente", "error": "informe.error"}

_CSS = """
body { margin: 0; background: var(--color-paper); color: var(--color-ink); font-family: var(--font-body);
       font-size: var(--text-md); line-height: 1.5; }
main { max-width: var(--ancho-contenido); margin: 0 auto; padding: var(--space-xl) var(--space-lg); }
h1 { font-size: var(--text-display-s); font-weight: var(--display-weight); margin: 0 0 var(--space-xs); }
h2 { font-size: var(--text-section); margin: var(--space-xl) 0 var(--space-sm); }
p, li { color: var(--color-ink-2); }
.ok { color: var(--color-success); } .mal { color: var(--color-error); }
.dato { color: var(--color-muted); font-size: var(--text-sm); }
table { border-collapse: collapse; width: 100%; font-size: var(--text-sm); }
th, td { text-align: left; padding: var(--space-2xs) var(--space-xs); border-bottom: var(--rule-hair) solid var(--color-rule);
         vertical-align: top; word-break: break-all; }
th { color: var(--color-muted); font-weight: 600; }
"""


def tamano_legible(n: int) -> str:
    for unidad, tope in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if n >= tope:
            return _decimal(f"{n / tope:.1f} {unidad}")
    return f"{n} bytes"


def _plural(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


def _decimal(texto: str) -> str:
    return texto.replace(".", ",") if idioma_actual() == "es" else texto


def _lista(elementos: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{escape(e)}</li>" for e in elementos) + "</ul>"


def _tabla(cabecera: list[str], filas: list[list[str]]) -> str:
    th = "".join(f"<th scope=\"col\">{escape(c)}</th>" for c in cabecera)
    cuerpo = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in fila) + "</tr>" for fila in filas)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{cuerpo}</tbody></table>"


def escribir_informe(proyecto: Path, importacion: int, incidencias: list[str]) -> tuple[Path, Path]:
    proyecto = Path(proyecto)
    con = bd.abrir_bd(proyecto)
    try:
        imp = dict(con.execute("SELECT * FROM importaciones WHERE id = ?", (importacion,)).fetchone())
        archivos = [dict(f) for f in con.execute(
            "SELECT * FROM archivos WHERE importacion_id = ? ORDER BY id", (importacion,))]
        nombre = bd.leer_dato(con, "nombre")
        plantilla = plantilla_del_proyecto(con).nombre
    finally:
        con.close()
    resumen = json.loads(imp["resumen"] or "{}")
    por_id = {a["id"]: a for a in archivos}
    verificados = [a for a in archivos if a["estado"] == "verificado"]
    repetidos = [a for a in archivos if a["estado"] == "repetido"]
    errores = [a for a in archivos if a["estado"] == "error"]
    pendientes = [a for a in archivos if a["estado"] == "pendiente"]
    donde_esta = imp["modo"] == "donde_esta"

    partes = [t("informe.cabecera-importacion", importacion=importacion),
              t("informe.datos-importacion", valor=escape(nombre or ''), valor2=escape(imp['creada']), valor3=escape(plantilla)),
              t("informe.resumen")]
    if donde_esta:
        partes.append(t("informe.en-sitio"))
    else:
        bytes_ = sum(a["tamano"] for a in verificados)
        partes.append(f"<li class=\"ok\">{_plural(len(verificados), t("informe.copia-singular"), t("informe.copia-plural"))} "
                      f"({tamano_legible(bytes_)}).</li>")
    partes.append(t("informe.repetidos-resumen",
                    valor=_plural(len(repetidos), t("informe.repetido-singular"), t("informe.repetido-plural"))))
    partes.append(t("informe.errores-resumen", valor='mal' if errores else 'ok', valor2=len(errores)))
    if pendientes:
        partes.append(t("informe.pendientes-resumen", valor=_plural(len(pendientes), t("informe.pendiente-singular"), t("informe.pendiente-plural"))))
    if resumen.get("segundos") is not None:
        minutos, segundos = divmod(int(resumen["segundos"]), 60)
        partes.append(t("informe.tiempo", minutos=minutos, segundos=segundos))
    for clave, texto in (("camaras", t("informe.camaras")), ("dias", t("informe.dias"))):
        if resumen.get(clave):
            partes.append(f"<li>{texto}: {escape(', '.join(resumen[clave]))}.</li>")
    partes.append(t("informe.origenes", valor=escape(', '.join(json.loads(imp['origenes'])))))
    partes.append(t("informe.originales-importacion"))

    avisos = list(resumen.get("avisos") or [])
    if avisos:
        partes.append(t("informe.avisos-titulo") + _lista(avisos))
    revisar = list(resumen.get("incidencias") or []) + list(incidencias)
    if revisar:
        partes.append(t("informe.revisar-titulo") + _lista(revisar))
    if errores:
        partes.append(t("informe.error-copia", valor=len(errores), valor2=t("informe.no-copiado-singular") if len(errores) == 1 else t("informe.no-copiado-plural"))
                      + _tabla([t("informe.original"), t("informe.motivo")],
                                                  [[a["origen"], a["incidencia"] or ""] for a in errores]))
    if repetidos:
        filas = []
        for a in repetidos:
            bueno = por_id.get(a["repetido_de"])
            filas.append([a["origen"], bueno["origen"] if bueno else t("informe.importacion-anterior"), a["destino"]])
        partes.append(t("informe.repetidos-titulo") + _tabla([t("informe.repetido-columna"), t("informe.igual-que"), t("informe.copia-proyecto")], filas))
    partes.append(t("informe.todos-titulo") + _tabla(
        [t("informe.original"), t("informe.copia"), t("informe.clase"), t("informe.tamano"), t("informe.estado")],
        [[a["origen"], a["destino"], t(CLASES.get(a["clase"], a["clase"])), tamano_legible(a["tamano"]),
          t(ESTADOS.get(a["estado"], a["estado"]))] for a in archivos]))

    tokens = ruta_recurso("web", "tokens.css").read_text(encoding="utf-8")
    html = (t("informe.html-importacion", importacion=importacion, valor=escape(nombre or ''), tokens=tokens, _CSS=_CSS, valor2=''.join(partes)))

    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    escritor.writerow([t("informe.original"), t("informe.copia"), t("informe.clase"), t("informe.tamano-bytes"), t("informe.huella"), t("informe.estado"), t("informe.incidencia")])
    for a in archivos:
        escritor.writerow([a["origen"], a["destino"], t(CLASES.get(a["clase"], a["clase"])), a["tamano"],
                           a["huella"] or "", t(ESTADOS.get(a["estado"], a["estado"])), a["incidencia"] or ""])

    carpeta = carpeta_del_proyecto(proyecto, "informes")
    carpeta.mkdir(parents=True, exist_ok=True)
    base = t("informe.archivo-importacion", importacion=importacion, valor=datetime.now())
    ruta_html = ruta_libre(carpeta, base + ".html")
    ruta_csv = ruta_libre(carpeta, ruta_html.stem + ".csv")
    guardar_seguro(ruta_html, html.encode("utf-8"))
    guardar_seguro(ruta_csv, salida.getvalue().encode("utf-8-sig"))
    return ruta_html, ruta_csv


_COMO_PROXIES = [
    "informe.proxies-1",
    "informe.proxies-2",
    "informe.proxies-3",
    "informe.proxies-4",
]


def _derivados(proyecto: Path, paso: str) -> dict[str, dict]:
    con = bd.abrir_bd(proyecto)
    try:
        return {f["origen"]: dict(f) for f in con.execute("SELECT * FROM derivados WHERE paso = ?", (paso,))}
    finally:
        con.close()


def _quien(codificador: str | None) -> str:
    if not codificador:
        return ""
    return t("informe.procesador") if codificador.startswith("lib") else t("informe.grafica", codificador=codificador)


_COMO_MULTICAMARA = [
    "informe.multicam-1",
    "informe.multicam-2",
    "informe.multicam-3",
    "informe.multicam-4",
]


def _seguridad(porcentaje) -> str:
    if porcentaje is None:
        return "—"
    return f"{t('informe.seguro' if porcentaje >= 50 else 'informe.poco-seguro')}: {porcentaje} %"


def _donde_iria(fila: dict, secuencia: str | None) -> str:
    if not fila.get("tc"):
        return t("informe.sin-candidato")
    texto = t("informe.sitio-candidato", valor=fila['tc'], secuencia=secuencia) if secuencia else fila["tc"]
    if fila.get("contra"):
        texto += t("informe.contra", valor=fila['contra'])
    if fila.get("otro_tc"):
        texto += t("informe.otro-sitio", valor=fila['otro_tc'])
    return texto + "."


def _deriva(valor) -> str:
    if valor is None:
        return "—"
    return t("informe.sin-deriva") if abs(valor) < 0.01 else _decimal(t("informe.deriva-hora", valor=abs(valor)))


def _sincronia_y_beats(resultados: dict) -> list[str]:
    """Apartado «Sincronía y beats»: qué se colocó, qué quedó fuera (y dónde iría) y el tempo."""
    sincronia, beats = resultados.get("sincronizar"), resultados.get("beats")
    if not sincronia and not beats:
        return []
    partes = [t("informe.sincronia-titulo")]
    d = sincronia.datos if sincronia else {}
    if sincronia and d.get("aviso"):
        partes.append(f"<p>{escape(d['aviso'])}</p>")
    elif sincronia and "colocados" in d:
        como = (t("informe.sync-cancion", valor=d['cancion']) if d.get("modo") == "cancion"
                else t("informe.sync-directo"))
        colocados, fuera, secuencia = d["colocados"], d["fuera"], d.get("secuencia")
        lineas = [f"<li>{escape(como)}</li>",
                  t("informe.sync-colocados", valor='ok' if not fuera else 'mal', valor2=len(colocados), valor3=d['total'])]
        if secuencia:
            lineas.append(t("informe.sync-secuencia", valor=escape(secuencia)))
        if d.get("modo") == "directo" and d.get("grupos", 0) > 1:
            lineas.append(t("informe.sync-grupos", valor=d['grupos']))
        partes.append("<ul>" + "".join(lineas) + "</ul>")
        con_sonido = [f for f in fuera if not f.get("sin_sonido")]
        if con_sonido and not colocados:
            partes.append("<p class=\"mal\">" + escape(
                t("informe.no-coincide-con-cancion") if d.get("modo") == "cancion" else
                t("informe.no-coincide-con-clips")) + "</p>")
        if con_sonido:
            juntos = (t("informe.ubicacion-sueltos") if secuencia else "")
            partes.append(
                t("informe.sync-sueltos", juntos=juntos)
                + _tabla([t("informe.clip"), t("informe.motivo"), t("informe.sitio"), t("informe.confianza")],
                         [[f["archivo"], f["motivo"], _donde_iria(f, secuencia),
                           _seguridad(f.get("confianza")) if f.get("tc") else "—"] for f in con_sonido]))
        mudos = [f["archivo"] for f in fuera if f.get("sin_sonido")]
        if mudos:
            partes.append(t("informe.sin-audio", valor=escape(', '.join(mudos))))
        if colocados:
            partes.append(t("informe.sync-colocados-titulo")
                          + _tabla([t("informe.clip"), t("informe.inicio"), t("informe.referencia"), t("informe.confianza"), t("informe.deriva")],
                                   [[c["archivo"], c["tc"], c.get("contra") or "", _seguridad(c.get("confianza")),
                                     _deriva(c.get("deriva"))] for c in colocados]))
        if secuencia == t(NOMBRE_MULTICAMARA):
            partes.append(t("informe.multicam-titulo")
                          + "".join(f"<li>{escape(t(paso))}</li>" for paso in _COMO_MULTICAMARA) + "</ol>")
    if beats:
        b = beats.datos
        if b.get("bpm"):
            partes.append(t("informe.beats", valor=escape(b['cancion']), valor2=_decimal(str(b['bpm'])), valor3=b['marcadores'])
                          + (t("informe.beats-dudosos")
                             if b.get("poco_claro") else "") + "</ul>")
        elif b.get("aviso"):
            partes.append(t("informe.beats-nota", valor=escape(b['aviso'])))
    return partes


def _transcripcion(r) -> list[str]:
    """Apartado «Transcripción»: cuántos clips, con qué modelo y dónde están los documentos."""
    if not r or "transcritos" not in r.datos:
        return []
    d = r.datos
    lineas = [t("informe.transcritos", valor=_plural(d['transcritos'], t("informe.transcrito-singular"), t("informe.transcrito-plural")), valor2=_plural(d['ya_estaban'], t("informe.hecho-singular"), t("informe.hecho-plural")))]
    if d.get("modelo"):
        lineas.append(t("informe.modelo", valor=escape(d['modelo']), valor2=escape(d.get('dispositivo') or '')))
    if d.get("glosario"):
        lineas.append(t("informe.glosario", valor=_plural(d['glosario'], t("informe.termino"), t("informe.terminos")), valor2=_plural(d.get('correcciones', 0), t("informe.correccion"), t("informe.correcciones"))))
    if d.get("sin_voz"):
        lineas.append(t("informe.sin-voz", valor=escape(', '.join(d['sin_voz']))))
    for documento in d.get("documentos") or []:
        lineas.append(f"<li>{escape(documento)}</li>")
    return [t("informe.transcripcion-titulo") + "".join(lineas) + "</ul>"]


def _resumir_avisos(avisos: list[str], maximo: int = 3) -> str:
    """Un tipo de aviso que se repite mucho se cuenta en vez de listarse («Barrido intencionado: 10 veces»)."""
    por_tipo: dict[str, list[str]] = {}
    for texto in avisos:
        nombre = re.split(r" (?:del|en|from|at) \d+:\d+", texto, maxsplit=1)[0]
        por_tipo.setdefault(nombre, []).append(texto)
    partes = []
    for tipo, textos in por_tipo.items():
        partes += [t("informe.veces", tipo=tipo, valor=len(textos))] if len(textos) > maximo else textos
    return "; ".join(partes)


def apartado_analisis(r) -> list[str]:
    """«Análisis y selects»: cuántos selects, avisos por clip y lo que no se pudo medir."""
    if not r or "selects" not in r.datos:
        return []
    d = r.datos
    partes = [t("informe.analisis-titulo", valor=_plural(d['medidos'], t("informe.analizado-singular"), t("informe.analizado-plural")), valor2=_plural(d['ya_estaban'], t("informe.medido-singular"), t("informe.medido-plural")))]
    if d["selects"]:
        partes.append(t("informe.analisis-selects",
                        valor=_plural(d['selects'], t("informe.tramo"), t("informe.tramos")), valor2=d['nota_minima']))
    elif d.get("videos"):
        partes.append(t("informe.analisis-sin-selects", valor=d['nota_minima']))
    if d.get("no_medibles"):
        partes.append(t("informe.sin-analizar", valor=escape(', '.join(d['no_medibles']))))
    partes.append("</ul>")
    if d.get("avisos"):
        partes.append(t("informe.analisis-avisos")
                      + _tabla([t("informe.clip"), t("informe.avisos")], [[a["archivo"], _resumir_avisos(a["avisos"])] for a in d["avisos"]]))
    return partes


def _por_revisar(incidencias: list[str], fallidos: list[dict]) -> list[str]:
    """Las incidencias que no repiten un clip o un paso que ya sale en la tabla de fallidos."""
    prefijos = [t("comun.cita", texto=f["archivo"]) + ":" for f in fallidos if f["archivo"]]
    prefijos += [t("informe.paso-fallido", valor=f["paso"]) for f in fallidos]
    return [texto for texto in incidencias if not any(texto.startswith(p) for p in prefijos)]


def escribir_informe_preparacion(proyecto: Path, resultados: dict, codificador: dict,
                                 incidencias: list[str], fallidos: list[dict] = ()) -> Path:
    """Incidencias arriba; después, qué ha hecho cada paso y con qué, y cómo seguir en Premiere."""
    proyecto = Path(proyecto)
    con = bd.abrir_bd(proyecto)
    try:
        nombre = bd.leer_dato(con, "nombre") or proyecto.name
    finally:
        con.close()
    partes = [t("informe.preparacion-titulo"),
              t("informe.datos-preparacion", valor=escape(nombre), valor2=datetime.now(), valor3=escape(codificador.get('texto', '')))]
    if fallidos:
        partes.append(f"<h2 class=\"mal\">⚠ {_plural(len(fallidos), t("informe.fallidos-singular"), t("informe.fallidos-plural"))}</h2>"
                      + _tabla([t("informe.clip"), t("informe.paso"), t("informe.motivo"), t("informe.consejo")],
                               [[f["archivo"] or t("informe.paso-entero"), f["paso"], f["motivo"], f["consejo"]]
                                for f in fallidos]))
    revisar = _por_revisar(incidencias, fallidos)
    if revisar:
        partes.append(t("informe.revisar-titulo") + _lista(revisar))
    partes.append(t("informe.originales-preparacion"))

    cfr = resultados.get("cfr")
    if cfr:
        hechos = _derivados(proyecto, "cfr")
        partes.append(t("informe.cfr-titulo", valor=_plural(cfr.hechos, t("informe.convertido-singular"), t("informe.convertido-plural")), valor2=_plural(cfr.saltados, t("informe.hecho-singular"), t("informe.hecho-plural")), valor3='mal' if cfr.errores else 'ok', valor4=len(cfr.errores)))
        if cfr.sustituciones:
            filas = [[o.name, str(n.ruta.relative_to(proyecto)) if n.ruta.is_relative_to(proyecto) else str(n.ruta),
                      _quien(hechos.get(clave(o, proyecto), hechos.get(str(o), {})).get("codificador"))]
                     for o, n in cfr.sustituciones.items()]
            partes.append(_tabla([t("informe.clip"), t("informe.convertido"), t("informe.hecho-con")], filas))
            partes.append(
                t("informe.como-vincular"))
            girados = cfr.datos.get("girados") or []
            if girados:
                partes.append(
                    t("informe.verticales", valor=escape(', '.join(girados))))

    proxies = resultados.get("proxies")
    if proxies:
        usados = {}
        for fila in _derivados(proyecto, "proxy").values():
            if fila["estado"] == "hecho" and fila["codificador"]:
                usados[_quien(fila["codificador"])] = True
        partes.append(t("informe.proxies-titulo", valor=_plural(proxies.hechos, t("informe.proxy-singular"), t("informe.proxy-plural")), valor2=_plural(proxies.saltados, t("informe.hecho-singular"), t("informe.hecho-plural")), valor3='mal' if proxies.errores else 'ok', valor4=len(proxies.errores))
                      + (t("informe.proxies-con", valor=escape(', '.join(usados))) if usados else "")
                      + t("informe.proxies-carpeta", valor=escape(str(proyecto / 'Proxies')))
                      + "".join(f"<li>{escape(t(p))}</li>" for p in _COMO_PROXIES) + "</ol>")
        if cfr and cfr.sustituciones:
            partes.append(t("informe.proxies-tras-convertir"))

    partes += _sincronia_y_beats(resultados)
    partes += _transcripcion(resultados.get("transcribir"))
    partes += apartado_analisis(resultados.get("analizar"))

    xml = resultados.get("xml")
    if xml:
        partes.append(t("informe.xml-titulo"))
        if xml.datos.get("xml"):
            partes.append(t("informe.xml-archivos", valor=escape(xml.datos['xml']), valor2=escape(xml.datos.get('fcpxml') or '')))
        if xml.datos.get("aviso"):
            partes.append(f"<p>{escape(xml.datos['aviso'])}</p>")
        if xml.errores:
            partes.append(_lista(xml.errores))

    tokens = ruta_recurso("web", "tokens.css").read_text(encoding="utf-8")
    html = (t("informe.html-preparacion", valor=escape(nombre), tokens=tokens, _CSS=_CSS, valor2=''.join(partes)))
    carpeta = carpeta_del_proyecto(proyecto, "informes")
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = ruta_libre(carpeta, t("informe.archivo-preparacion", valor=datetime.now()))
    guardar_seguro(ruta, html.encode("utf-8"))
    return ruta
