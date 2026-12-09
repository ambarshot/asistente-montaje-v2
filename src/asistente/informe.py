"""Informe de cada importación: HTML para leer y CSV para abrir en Excel, en `Proyecto\\Informes`."""

import csv
import io
import json
from datetime import datetime
from html import escape
from pathlib import Path

from asistente import bd
from asistente.derivados import clave
from asistente.montaje import NOMBRE_MULTICAMARA
from asistente.proyecto import plantilla_del_proyecto
from asistente.rutas import ruta_recurso
from asistente.salida import guardar_seguro, ruta_libre

CLASES = {"video": "Vídeo", "audio": "Sonido", "foto": "Foto", "documento": "Documento",
          "auxiliar": "Acompaña a un clip", "sistema": "Archivo de la tarjeta", "revisar": "Revisar"}
ESTADOS = {"verificado": "Copiado y verificado", "repetido": "Repetido (no se copia)",
           "pendiente": "Pendiente", "error": "Error"}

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
            return f"{n / tope:.1f} {unidad}".replace(".", ",")
    return f"{n} bytes"


def _plural(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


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

    partes = [f"<h1>Informe de importación {importacion}</h1>",
              f"<p class=\"dato\">{escape(nombre or '')} · {escape(imp['creada'])} · Plantilla: {escape(plantilla)}</p>",
              "<h2>Resumen</h2><ul>"]
    if donde_esta:
        partes.append("<li>Material usado donde está: no se ha copiado nada.</li>")
    else:
        bytes_ = sum(a["tamano"] for a in verificados)
        partes.append(f"<li class=\"ok\">{_plural(len(verificados), 'archivo copiado y verificado', 'archivos copiados y verificados')} "
                      f"({tamano_legible(bytes_)}).</li>")
    partes.append(f"<li>{_plural(len(repetidos), 'repetido', 'repetidos')} (mismo contenido que otro: no se copia dos veces).</li>")
    partes.append(f"<li class=\"{'mal' if errores else 'ok'}\">{len(errores)} con errores.</li>")
    if pendientes:
        partes.append(f"<li>{_plural(len(pendientes), 'archivo pendiente', 'archivos pendientes')}: "
                      "pulsa Continuar para terminar la importación.</li>")
    if resumen.get("segundos") is not None:
        minutos, segundos = divmod(int(resumen["segundos"]), 60)
        partes.append(f"<li>Tiempo: {minutos} min {segundos} s.</li>")
    for clave, texto in (("camaras", "Cámaras"), ("dias", "Días de rodaje")):
        if resumen.get(clave):
            partes.append(f"<li>{texto}: {escape(', '.join(resumen[clave]))}.</li>")
    partes.append(f"<li>Carpetas de origen: {escape(', '.join(json.loads(imp['origenes'])))}.</li></ul>")
    partes.append("<p class=\"ok\"><strong>El material original no se ha modificado</strong>: "
                  "solo se ha abierto para leerlo.</p>")

    avisos = list(resumen.get("avisos") or [])
    if avisos:
        partes.append("<h2>Avisos</h2>" + _lista(avisos))
    revisar = list(resumen.get("incidencias") or []) + list(incidencias)
    if revisar:
        partes.append("<h2>Cosas a revisar</h2>" + _lista(revisar))
    if errores:
        partes.append("<h2>Errores</h2>"
                      f"<p class=\"mal\">⚠ {len(errores)} {'archivo no se ha' if len(errores) == 1 else 'archivos no se han'}"
                      " podido copiar. No formatees la tarjeta: solo están en el original. Cópialos a mano o vuelve"
                      " a importar esa tarjeta (solo se copiará lo que falta).</p>"
                      + _tabla(["Original", "Qué ha pasado"],
                                                  [[a["origen"], a["incidencia"] or ""] for a in errores]))
    if repetidos:
        filas = []
        for a in repetidos:
            bueno = por_id.get(a["repetido_de"])
            filas.append([a["origen"], bueno["origen"] if bueno else "(de una importación anterior)", a["destino"]])
        partes.append("<h2>Repetidos</h2>" + _tabla(["Archivo repetido", "Igual que", "Copia en el proyecto"], filas))
    partes.append("<h2>Todos los archivos</h2>" + _tabla(
        ["Original", "Copia", "Clase", "Tamaño", "Estado"],
        [[a["origen"], a["destino"], CLASES.get(a["clase"], a["clase"]), tamano_legible(a["tamano"]),
          ESTADOS.get(a["estado"], a["estado"])] for a in archivos]))

    tokens = ruta_recurso("web", "tokens.css").read_text(encoding="utf-8")
    html = (f"<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">"
            f"<title>Informe de importación {importacion} — {escape(nombre or '')}</title>"
            f"<style>{tokens}{_CSS}</style></head><body><main>{''.join(partes)}</main></body></html>")

    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    escritor.writerow(["Original", "Copia", "Clase", "Tamaño (bytes)", "Huella xxh64", "Estado", "Incidencia"])
    for a in archivos:
        escritor.writerow([a["origen"], a["destino"], CLASES.get(a["clase"], a["clase"]), a["tamano"],
                           a["huella"] or "", ESTADOS.get(a["estado"], a["estado"]), a["incidencia"] or ""])

    carpeta = proyecto / "Informes"
    carpeta.mkdir(parents=True, exist_ok=True)
    base = f"Importación {importacion} — {datetime.now():%Y-%m-%d %H-%M}"
    ruta_html = ruta_libre(carpeta, base + ".html")
    ruta_csv = ruta_libre(carpeta, ruta_html.stem + ".csv")
    guardar_seguro(ruta_html, html.encode("utf-8"))
    guardar_seguro(ruta_csv, salida.getvalue().encode("utf-8-sig"))
    return ruta_html, ruta_csv


_COMO_PROXIES = [
    "En el panel Proyecto, selecciona los clips de vídeo (o sus bins) → clic derecho → Proxy → Adjuntar proxies.",
    "En la ventana, desmarca la casilla de la extensión del archivo (los proxies son .mov) y pulsa Adjuntar.",
    "Elige el proxy del primer clip (se llama como el clip, con «_Proxy» al final) en la carpeta «Proxies» del "
    "proyecto: Premiere encuentra el resto solo.",
    "Para montar con los proxies, activa el botón «Alternar proxies» del monitor (si no está, añádelo con el «+»).",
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
    return "procesador" if codificador.startswith("lib") else f"gráfica ({codificador})"


_COMO_MULTICAMARA = [
    "Importa el XML «preparado» y busca la secuencia «01_Multicámara» en el bin «Secuencias».",
    "Arrástrala desde el panel Proyecto a una secuencia nueva: entra como un solo clip (anidada).",
    "Clic derecho sobre ese clip → Multicámara → Habilitar.",
    "En el monitor de programa, pulsa el botón de la llave inglesa → Multicámara, y ya puedes cortar entre cámaras.",
]


def _seguridad(porcentaje) -> str:
    if porcentaje is None:
        return "—"
    return f"{'seguro' if porcentaje >= 50 else 'poco seguro'}: {porcentaje} %"


def _donde_iria(fila: dict, secuencia: str | None) -> str:
    if not fila.get("tc"):
        return "No lo sé: no se parece a ningún sitio."
    texto = f"{fila['tc']} de «{secuencia}»" if secuencia else fila["tc"]
    if fila.get("contra"):
        texto += f", comparado con {fila['contra']}"
    if fila.get("otro_tc"):
        texto += f". Hay otro sitio casi igual de probable en {fila['otro_tc']}"
    return texto + "."


def _deriva(valor) -> str:
    if valor is None:
        return "—"
    return "no se nota" if abs(valor) < 0.01 else f"{abs(valor):.2f} s por hora".replace(".", ",")


def _sincronia_y_beats(resultados: dict) -> list[str]:
    """Apartado «Sincronía y beats»: qué se colocó, qué quedó fuera (y dónde iría) y el tempo."""
    sincronia, beats = resultados.get("sincronizar"), resultados.get("beats")
    if not sincronia and not beats:
        return []
    partes = ["<h2>Sincronía y beats</h2>"]
    d = sincronia.datos if sincronia else {}
    if sincronia and d.get("aviso"):
        partes.append(f"<p>{escape(d['aviso'])}</p>")
    elif sincronia and "colocados" in d:
        como = (f"Cada toma comparada con la canción «{d['cancion']}»." if d.get("modo") == "cancion"
                else "Las cámaras y la grabadora comparadas entre sí.")
        colocados, fuera, secuencia = d["colocados"], d["fuera"], d.get("secuencia")
        lineas = [f"<li>{escape(como)}</li>",
                  f"<li class=\"{'ok' if not fuera else 'mal'}\">Colocados {len(colocados)} de {d['total']}.</li>"]
        if secuencia:
            lineas.append(f"<li>Están en la secuencia «{escape(secuencia)}», en el bin «Secuencias» del XML "
                          "«preparado».</li>")
        if d.get("modo") == "directo" and d.get("grupos", 0) > 1:
            lineas.append(f"<li>{d['grupos']} momentos distintos del rodaje, uno detrás de otro, cada uno con su "
                          "marcador «Grupo».</li>")
        partes.append("<ul>" + "".join(lineas) + "</ul>")
        con_sonido = [f for f in fuera if not f.get("sin_sonido")]
        if con_sonido and not colocados:
            partes.append("<p class=\"mal\">" + escape(
                "Ninguna toma suena a la canción: ¿es música de fondo y no playback? Entonces puedes apagar "
                "«Sincronizar por sonido»." if d.get("modo") == "cancion" else
                "Ningún clip coincide con otro: puede que no se grabaran a la vez. Si es así, puedes apagar "
                "«Sincronizar por sonido».") + "</p>")
        if con_sonido:
            juntos = (" Los tienes juntos en «Secuencias › 99_Sin sincronizar»." if secuencia else "")
            partes.append(
                "<h3>Sin sincronizar: colócalos a mano</h3>"
                "<p>No los he puesto en la secuencia porque no estaba seguro: prefiero dejarlos fuera que colocarlos "
                f"mal.{juntos} De cada uno, esto es lo que sé:</p>"
                + _tabla(["Clip", "Qué ha pasado", "Dónde creo que iría", "Lo seguro que estoy"],
                         [[f["archivo"], f["motivo"], _donde_iria(f, secuencia),
                           _seguridad(f.get("confianza")) if f.get("tc") else "—"] for f in con_sonido]))
        mudos = [f["archivo"] for f in fuera if f.get("sin_sonido")]
        if mudos:
            partes.append("<p>Sin sonido para comparar, o de menos de 3 s (no se han sincronizado): "
                          f"{escape(', '.join(mudos))}.</p>")
        if colocados:
            partes.append("<h3>Colocados</h3>"
                          + _tabla(["Clip", "Empieza en", "Comparado con", "Lo seguro que estoy", "Se separan"],
                                   [[c["archivo"], c["tc"], c.get("contra") or "", _seguridad(c.get("confianza")),
                                     _deriva(c.get("deriva"))] for c in colocados]))
        if secuencia == NOMBRE_MULTICAMARA:
            partes.append("<h3>Cómo convertirla en multicámara en Premiere</h3><ol>"
                          + "".join(f"<li>{escape(paso)}</li>" for paso in _COMO_MULTICAMARA) + "</ol>")
    if beats:
        b = beats.datos
        if b.get("bpm"):
            partes.append(f"<h3>Beats</h3><ul><li>«{escape(b['cancion'])}»: {str(b['bpm']).replace('.', ',')} BPM.</li>"
                          f"<li>{b['marcadores']} marcadores (verde: beat; azul: primer tiempo del compás), en la "
                          "secuencia del videoclip y en el clip de la canción.</li>"
                          + ("<li class=\"mal\">El ritmo no está muy claro: comprueba que caen en su sitio.</li>"
                             if b.get("poco_claro") else "") + "</ul>")
        elif b.get("aviso"):
            partes.append(f"<h3>Beats</h3><p>{escape(b['aviso'])}</p>")
    return partes


def _transcripcion(r) -> list[str]:
    """Apartado «Transcripción»: cuántos clips, con qué modelo y dónde están los documentos."""
    if not r or "transcritos" not in r.datos:
        return []
    d = r.datos
    lineas = [f"<li>{_plural(d['transcritos'], 'clip transcrito', 'clips transcritos')} ahora; "
              f"{_plural(d['ya_estaban'], 'ya estaba hecho', 'ya estaban hechos')} de antes (no se repiten: así no se "
              "pierden las correcciones).</li>"]
    if d.get("modelo"):
        lineas.append(f"<li>Modelo «{escape(d['modelo'])}» con {escape(d.get('dispositivo') or '')}, en este "
                      "ordenador: nada sale a internet.</li>")
    if d.get("glosario"):
        lineas.append(f"<li>Glosario: {_plural(d['glosario'], 'término', 'términos')}; "
                      f"{_plural(d.get('correcciones', 0), 'corrección hecha', 'correcciones hechas')} ahora.</li>")
    if d.get("sin_voz"):
        lineas.append(f"<li>Sin voz: {escape(', '.join(d['sin_voz']))}.</li>")
    for documento in d.get("documentos") or []:
        lineas.append(f"<li>{escape(documento)}</li>")
    return ["<h2>Transcripción</h2><ul>" + "".join(lineas) + "</ul>"]


def _resumir_avisos(avisos: list[str], maximo: int = 3) -> str:
    """Un tipo de aviso que se repite mucho se cuenta en vez de listarse («Barrido intencionado: 10 veces»)."""
    por_tipo: dict[str, list[str]] = {}
    for texto in avisos:
        por_tipo.setdefault(texto.split(" del ")[0].split(" en ")[0], []).append(texto)
    partes = []
    for tipo, textos in por_tipo.items():
        partes += [f"{tipo}: {len(textos)} veces"] if len(textos) > maximo else textos
    return "; ".join(partes)


def apartado_analisis(r) -> list[str]:
    """«Análisis y selects»: cuántos selects, avisos por clip y lo que no se pudo medir."""
    if not r or "selects" not in r.datos:
        return []
    d = r.datos
    partes = ["<h2>Análisis y selects</h2><ul>"
              f"<li>{_plural(d['medidos'], 'clip analizado', 'clips analizados')} ahora; "
              f"{_plural(d['ya_estaban'], 'ya estaba medido', 'ya estaban medidos')} de antes.</li>"]
    if d["selects"]:
        partes.append(f"<li class=\"ok\">{_plural(d['selects'], 'tramo', 'tramos')} con nota "
                      f"{d['nota_minima']} o más en «Secuencias › 02_Selects», en orden de rodaje. Cada uno lleva un "
                      "marcador con su nota y el porqué.</li>")
    elif d.get("videos"):
        partes.append(f"<li class=\"mal\">Ningún tramo llega a la nota mínima ({d['nota_minima']}): no hay "
                      "secuencia «02_Selects». Baja la nota mínima en «Analizar y Selects» y vuelve a pulsar Empezar "
                      "(no se vuelven a leer los vídeos).</li>")
    if d.get("no_medibles"):
        partes.append(f"<li class=\"mal\">Sin analizar: {escape(', '.join(d['no_medibles']))}.</li>")
    partes.append("</ul>")
    if d.get("avisos"):
        partes.append("<p>Avisos (marcadores rojos en cada clip; los barridos, en azul):</p>"
                      + _tabla(["Clip", "Avisos"], [[a["archivo"], _resumir_avisos(a["avisos"])] for a in d["avisos"]]))
    return partes


def escribir_informe_preparacion(proyecto: Path, resultados: dict, codificador: dict,
                                 incidencias: list[str], fallidos: list[dict] = ()) -> Path:
    """Incidencias arriba; después, qué ha hecho cada paso y con qué, y cómo seguir en Premiere."""
    proyecto = Path(proyecto)
    con = bd.abrir_bd(proyecto)
    try:
        nombre = bd.leer_dato(con, "nombre") or proyecto.name
    finally:
        con.close()
    partes = ["<h1>Informe de preparación</h1>",
              f"<p class=\"dato\">{escape(nombre)} · {datetime.now():%Y-%m-%d %H:%M} · "
              f"Vídeo hecho con {escape(codificador.get('texto', ''))}</p>"]
    if fallidos:
        partes.append(f"<h2 class=\"mal\">⚠ {_plural(len(fallidos), 'clip con error', 'clips con error')}</h2>"
                      + _tabla(["Clip", "Paso", "Qué ha pasado", "Qué hacer"],
                               [[f["archivo"] or "(todo el paso)", f["paso"], f["motivo"], f["consejo"]]
                                for f in fallidos]))
    ya = [f"«{f['archivo']}»:" for f in fallidos if f["archivo"]]
    revisar = [t for t in incidencias if not any(t.startswith(p) for p in ya)
               and not any(t.startswith(f"«{f['paso']}» ha fallado") for f in fallidos)]
    if revisar:
        partes.append("<h2>Cosas a revisar</h2>" + _lista(revisar))
    partes.append("<p class=\"ok\"><strong>El material original no se ha modificado</strong>: "
                  "los convertidos y los proxies son archivos nuevos.</p>")

    cfr = resultados.get("cfr")
    if cfr:
        hechos = _derivados(proyecto, "cfr")
        partes.append("<h2>Convertir a fps fijos</h2><ul>"
                      f"<li>{_plural(cfr.hechos, 'clip convertido', 'clips convertidos')} ahora; "
                      f"{_plural(cfr.saltados, 'ya estaba hecho', 'ya estaban hechos')} de antes.</li>"
                      f"<li class=\"{'mal' if cfr.errores else 'ok'}\">{len(cfr.errores)} con errores.</li></ul>")
        if cfr.sustituciones:
            filas = [[o.name, str(n.ruta.relative_to(proyecto)) if n.ruta.is_relative_to(proyecto) else str(n.ruta),
                      _quien(hechos.get(clave(o, proyecto), hechos.get(str(o), {})).get("codificador"))]
                     for o, n in cfr.sustituciones.items()]
            partes.append(_tabla(["Clip", "Convertido", "Hecho con"], filas))
            partes.append(
                "<h3>Si ya has empezado a montar con el XML «rápido para empezar»</h3>"
                "<p>No importes el XML «preparado»: se duplicarían los clips. En su lugar, en Premiere:</p><ol>"
                "<li>Selecciona en el panel Proyecto los clips de la tabla de arriba.</li>"
                "<li>Clic derecho → Desconectar → elige «Archivos de medios» y acepta.</li>"
                "<li>Clic derecho → Vincular material → busca la carpeta «Convertidos» del proyecto y elige el "
                "primero: Premiere encuentra el resto solo.</li></ol>"
                "<p>Si todavía no has montado nada, importa directamente el XML «preparado».</p>")
            girados = cfr.datos.get("girados") or []
            if girados:
                partes.append(
                    "<p class=\"mal\">Estos clips son verticales: el convertido ya está de pie y el original estaba "
                    f"tumbado con una marca de giro ({escape(', '.join(girados))}). Si al vincularlos Premiere "
                    "avisa de que cambian las propiedades, acepta y revisa el encuadre en la secuencia. Si se ven "
                    "mal, usa el XML «preparado» en un proyecto nuevo.</p>")

    proxies = resultados.get("proxies")
    if proxies:
        usados = {}
        for fila in _derivados(proyecto, "proxy").values():
            if fila["estado"] == "hecho" and fila["codificador"]:
                usados[_quien(fila["codificador"])] = True
        partes.append("<h2>Proxies</h2><ul>"
                      f"<li>{_plural(proxies.hechos, 'proxy hecho', 'proxies hechos')} ahora; "
                      f"{_plural(proxies.saltados, 'ya estaba hecho', 'ya estaban hechos')} de antes.</li>"
                      f"<li class=\"{'mal' if proxies.errores else 'ok'}\">{len(proxies.errores)} con errores.</li>"
                      + (f"<li>Hechos con: {escape(', '.join(usados))}.</li>" if usados else "")
                      + f"<li>Carpeta: {escape(str(proyecto / 'Proxies'))}</li></ul>"
                      "<h3>Cómo usarlos en Premiere (Adjuntar proxies)</h3><ol>"
                      + "".join(f"<li>{escape(p)}</li>" for p in _COMO_PROXIES) + "</ol>")
        if cfr and cfr.sustituciones:
            partes.append("<p>Los proxies de los clips convertidos (la tabla de «Convertir a fps fijos») se han hecho "
                          "del convertido. Si montas con el XML «rápido», vincula esos clips al convertido antes de "
                          "adjuntar sus proxies; si no, Premiere los rechazará.</p>"
                          "<p><strong>Orden:</strong> adjunta primero los proxies de los clips que no están en esa tabla. "
                          "Los de los convertidos, después de vincularlos, seleccionando solo esos clips. Si en la "
                          "selección hay un clip cuyo proxy todavía no encaja, Premiere (con «Volver a vincular otros "
                          "automáticamente» marcado) se pone a buscarlo por todo el disco y tarda muchísimo.</p>")

    partes += _sincronia_y_beats(resultados)
    partes += _transcripcion(resultados.get("transcribir"))
    partes += apartado_analisis(resultados.get("analizar"))

    xml = resultados.get("xml")
    if xml:
        partes.append("<h2>Crear XML</h2>")
        if xml.datos.get("xml"):
            partes.append(f"<ul><li>Premiere y DaVinci: {escape(xml.datos['xml'])}</li>"
                          f"<li>Final Cut: {escape(xml.datos.get('fcpxml') or '')}</li></ul>")
        if xml.datos.get("aviso"):
            partes.append(f"<p>{escape(xml.datos['aviso'])}</p>")
        if xml.errores:
            partes.append(_lista(xml.errores))

    tokens = ruta_recurso("web", "tokens.css").read_text(encoding="utf-8")
    html = (f"<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">"
            f"<title>Informe de preparación — {escape(nombre)}</title>"
            f"<style>{tokens}{_CSS}</style></head><body><main>{''.join(partes)}</main></body></html>")
    carpeta = proyecto / "Informes"
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = ruta_libre(carpeta, f"Preparación — {datetime.now():%Y-%m-%d %H-%M}.html")
    guardar_seguro(ruta, html.encode("utf-8"))
    return ruta
