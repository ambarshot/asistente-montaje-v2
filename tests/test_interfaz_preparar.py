"""Pruebas de la vista Preparar (Fase 4), con el Edge del sistema: todo con teclado, Esc cancela
y los errores se ven y se anuncian como en Importar."""

import time

import pytest

from ayudas import Ctx
from test_interfaz import navegador, url  # noqa: F401  (fixtures compartidas)

pytestmark = pytest.mark.interfaz
sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

from asistente import preparar as modulo_preparar, servidor as modulo_servidor  # noqa: E402
from asistente.importar import importar  # noqa: E402
from asistente.pasos import ResultadoPaso  # noqa: E402
from asistente.plan_importacion import analizar  # noqa: E402
from asistente.plantillas import cargar_plantillas  # noqa: E402
from asistente.proyecto import anotar_reciente, crear_proyecto  # noqa: E402

LARGO = 60000


@pytest.fixture(autouse=True)
def sin_grafica(monkeypatch):
    monkeypatch.setenv("ASISTENTE_SIN_GPU", "1")
    monkeypatch.setattr(modulo_preparar, "detectar", lambda ffmpeg: {})
    monkeypatch.setattr(modulo_servidor, "detectar", lambda ffmpeg: {})


@pytest.fixture
def pagina(navegador, url):  # noqa: F811
    contexto = navegador.new_context(viewport={"width": 1200, "height": 800})
    p = contexto.new_page()
    yield p
    contexto.close()


@pytest.fixture
def proyecto(tmp_path, moviles_vfr):
    ruta = crear_proyecto(tmp_path / "Proyectos", "El último tren", "cortometraje", cargar_plantillas()["dia_camara"])
    plan = analizar(Ctx(), ruta, [moviles_vfr], "copiar", None)
    importar(Ctx(), ruta, plan["importacion"])
    anotar_reciente(ruta)
    return ruta


def ir_a_preparar(pagina, url):  # noqa: F811
    pagina.goto(url)
    pagina.get_by_role("button", name="El último tren").click()
    expect(pagina.get_by_role("heading", level=1)).to_have_text("Importar a «El último tren»")
    boton = pagina.get_by_role("button", name="Preparar", exact=True)
    boton.focus()
    pagina.keyboard.press("Enter")
    titulo = pagina.get_by_role("heading", level=1)
    expect(titulo).to_have_text("Preparar «El último tren»")
    expect(titulo).to_be_focused()
    expect(pagina.get_by_role("switch", name="Proxies")).to_be_visible()


def test_preparar_con_teclado(pagina, url, proyecto):  # noqa: F811
    ir_a_preparar(pagina, url)
    expect(pagina.locator("#preparar-grafica")).to_contain_text("procesador")
    interruptor = pagina.get_by_role("switch", name="Proxies")
    expect(interruptor).to_have_attribute("aria-checked", "true")
    interruptor.focus()
    pagina.keyboard.press("Space")
    expect(interruptor).to_have_attribute("aria-checked", "false")
    expect(pagina.locator("#paso-proxies-estado")).to_have_text("Apagado")
    expect(pagina.get_by_role("checkbox", name="Solo clips pesados")).to_be_disabled()
    pagina.keyboard.press("Space")
    expect(interruptor).to_have_attribute("aria-checked", "true")
    pagina.keyboard.press("Tab")
    expect(pagina.get_by_role("checkbox", name="Solo clips pesados")).to_be_focused()
    pagina.keyboard.press("Space")   # también los clips ligeros
    pagina.get_by_role("button", name="Empezar").focus()
    pagina.keyboard.press("Enter")
    terminado = pagina.get_by_role("heading", name="Preparación terminada")
    expect(terminado).to_be_focused(timeout=LARGO)
    expect(pagina.locator("#paso-cfr-estado")).to_have_text("2 convertidos")
    expect(pagina.locator("#paso-proxies-estado")).to_have_text("2 hechos")
    expect(pagina.locator("#paso-xml-estado")).to_have_text("XML creado")
    expect(pagina.locator("#preparado-fallidos")).to_be_hidden()
    expect(pagina.locator("#anuncio")).to_contain_text("Preparación terminada")
    expect(pagina.get_by_role("button", name="Ver informe")).to_be_visible()


def test_esc_cancela(pagina, url, proyecto, monkeypatch):  # noqa: F811
    def lento(ctx, entorno, pasos):
        for n in range(100):   # hasta 10 s, o hasta que se cancele
            ctx.detalle(pasos=[{"id": "cfr", "nombre": "Convertir a fps fijos", "estado": "en_marcha",
                                "hecho": min(n, 9), "total": 10}])
            ctx.progreso(min(n, 9), 10, f"Clip {min(n, 9) + 1} de 10: IMG_0001.MOV")
            ctx.comprobar_cancelado()
            time.sleep(0.1)
        return {}

    monkeypatch.setattr(modulo_preparar, "ejecutar_pasos", lento)
    ir_a_preparar(pagina, url)
    pagina.get_by_role("button", name="Empezar").click()
    expect(pagina.get_by_role("button", name="Cancelar")).to_be_focused()
    expect(pagina.locator("#paso-cfr-avance")).to_contain_text("Clip ", timeout=LARGO)
    expect(pagina.locator("#paso-cfr-estado")).to_have_text("En marcha")
    expect(pagina.get_by_role("button", name="Cambiar de proyecto")).to_be_disabled()
    pagina.evaluate("r => window.asistente.recibirCarpetas(r)", [str(proyecto.parent)])   # soltar una carpeta
    expect(pagina.locator("#anuncio")).to_contain_text("Espera a que termine")
    expect(pagina.get_by_role("heading", level=1)).to_have_text("Preparar «El último tren»")
    pagina.keyboard.press("Escape")
    empezar = pagina.get_by_role("button", name="Empezar")
    expect(empezar).to_be_focused(timeout=LARGO)
    expect(pagina.locator("#anuncio")).to_contain_text("Preparación cancelada")
    expect(pagina.get_by_role("switch", name="Proxies")).to_be_enabled()


def test_errores_destacados_con_consejo(pagina, url, proyecto, monkeypatch):  # noqa: F811
    fallido = {"archivo": "IMG_0002.MOV", "paso": "Proxies", "motivo": "ffmpeg no ha podido procesar este archivo.",
               "consejo": "Ese clip se monta sin proxy: funciona igual, solo va más lento."}

    def con_error(ctx, entorno, pasos):
        ctx.incidencia("«IMG_0002.MOV»: no he podido hacer su proxy (ffmpeg no ha podido procesar este archivo).")
        ctx.incidencia("«IMG_0001.MOV»: la gráfica (hevc_nvenc) falló con este clip; lo he convertido con el procesador.")
        return {"cfr": ResultadoPaso(hechos=2),
                "proxies": ResultadoPaso(hechos=1, errores=["x"], datos={"fallidos": [fallido]}),
                "xml": ResultadoPaso(hechos=1, datos={"xml": None})}

    monkeypatch.setattr(modulo_preparar, "ejecutar_pasos", con_error)
    ir_a_preparar(pagina, url)
    pagina.get_by_role("button", name="Empezar").click()
    titulo = pagina.get_by_role("heading", name="Preparación terminada con errores")
    expect(titulo).to_be_focused(timeout=LARGO)
    expect(pagina.locator("#preparado-fallidos-titulo")).to_have_text("1 clip con error")
    expect(pagina.locator("#preparado-fallidos-lista")).to_contain_text("solo va más lento")
    expect(pagina.locator("#paso-proxies-estado")).to_have_text("1 hecho, 1 con error")
    incidencias = pagina.locator("#preparado-incidencias-lista li")
    expect(incidencias).to_have_count(1)   # el error no se repite en «Cosas a revisar»
    expect(incidencias).to_contain_text("procesador")
    expect(pagina.locator("#anuncio")).to_contain_text("1 clip con error")


# --- Fase 5: canción, ajustes de beats y clips sin sincronizar ------------------------------------------------

def _ficha_falsa(destino, tipo, segundos, camara, n):
    return {"ruta": destino, "tipo": tipo, "fps": "25" if tipo == "video" else None,
            "fotogramas": int(segundos * 25) if tipo == "video" else 0, "duracion": str(segundos), "ancho": 1920,
            "alto": 1080, "rotacion": 0, "tc_inicio": None, "canales_audio": 2, "frecuencia_audio": 48000,
            "fecha": f"2026-11-10T21:{n:02d}:00", "camara": camara, "vfr": False, "pistas_audio": [2]}


@pytest.fixture
def videoclip(tmp_path):
    """Un videoclip con la canción y dos tomas apuntadas en la base de datos (no hace falta material)."""
    import json
    from asistente import bd
    ruta = crear_proyecto(tmp_path / "Proyectos", "Luna de agosto", "videoclip", cargar_plantillas()["videoclip"])
    archivos = [("02_CANCION/luna.wav", "audio", 200, "Música"),
                ("01_VIDEO/2026-11-10/FX3/C0001.MP4", "video", 60, "FX3"),
                ("01_VIDEO/2026-11-10/FX3/C0002.MP4", "video", 60, "FX3")]
    con = bd.abrir_bd(ruta)
    with con:
        imp = con.execute("INSERT INTO importaciones(creada, origenes, modo, estado) VALUES "
                          "('2026-11-10', '[]', 'copiar', 'terminada')").lastrowid
        for n, (destino, tipo, segundos, camara) in enumerate(archivos):
            con.execute("INSERT INTO archivos(importacion_id, origen, tamano, mtime_ns, clase, destino, estado, ficha) "
                        "VALUES (?, ?, 1, 1, ?, ?, 'verificado', ?)",
                        (imp, f"E:/{destino}", tipo, destino,
                         json.dumps(_ficha_falsa(destino, tipo, segundos, camara, n))))
    con.close()
    anotar_reciente(ruta)
    return ruta


def preparar_videoclip(pagina, url):  # noqa: F811
    pagina.goto(url)
    pagina.get_by_role("button", name="Luna de agosto").click()
    pagina.get_by_role("button", name="Preparar", exact=True).click()
    expect(pagina.get_by_role("heading", level=1)).to_have_text("Preparar «Luna de agosto»")
    expect(pagina.locator("#sincronizar-plan")).to_have_text("Cada toma con la canción «luna.wav».")


_ENFOCADO = """(() => { const e = document.activeElement; const l = e.labels && e.labels[0];
  const t = e.getAttribute('aria-labelledby');
  return (l ? l.textContent : t ? document.getElementById(t).textContent : e.textContent).trim(); })()"""


def test_elegir_cancion_y_ajustes_de_beats_con_teclado(pagina, url, videoclip, monkeypatch):  # noqa: F811
    preparar_videoclip(pagina, url)
    cancion = pagina.get_by_label("Canción", exact=True)
    cancion.focus()
    cancion.select_option(label="Sin canción")           # como con las flechas: dispara «change»
    expect(pagina.locator("#sincronizar-plan")).to_have_text("La cámara y la grabadora.")   # la canción pasa a ser sonido de referencia
    expect(pagina.locator("#anuncio")).to_contain_text("La cámara y la grabadora.")
    expect(pagina.get_by_label("Canción", exact=True)).to_be_focused()     # el foco no se pierde al repintar
    expect(pagina.locator('[data-paso="beats"]')).to_contain_text("Elige una canción")
    expect(pagina.get_by_role("checkbox", name="Compactar pistas")).to_have_count(0)

    pagina.get_by_label("Canción", exact=True).select_option(label="luna.wav (02_CANCION)")
    expect(pagina.locator("#sincronizar-plan")).to_have_text("Cada toma con la canción «luna.wav».")
    expect(pagina.get_by_label("Canción", exact=True)).to_be_focused()
    # Tab desde la canción recorre todos los ajustes en orden.
    orden = ["Añadir canción…", "Compactar pistas", "Beats de la canción", "Marcadores", "Tempo",
             "El compás empieza en el beat", "Desplazar (milisegundos)"]
    for nombre in orden:
        pagina.keyboard.press("Tab")
        enfocado = pagina.evaluate(_ENFOCADO)
        assert enfocado.startswith(nombre), (nombre, enfocado)

    desplazar = pagina.get_by_label("Desplazar (milisegundos)")
    desplazar.fill("40")
    expect(pagina.locator("#beats-equivale")).to_have_text("= 1 fotograma a 25 fps")
    desplazar.fill("-120")
    desplazar.press("Tab")
    expect(pagina.locator("#beats-equivale")).to_have_text("= −3 fotogramas a 25 fps")
    expect(desplazar).to_have_attribute("aria-describedby", "beats-equivale beats-ayuda")
    pagina.get_by_label("Tempo").select_option(label="Al doble")
    pagina.get_by_label("Marcadores").select_option(label="Solo en cada compás")

    enviado = {}

    def preparar_falso(ctx, proyecto, pasos):
        enviado.update(pasos)
        return {"pasos": {}, "fallidos": []}

    monkeypatch.setattr(modulo_servidor, "preparar", preparar_falso)
    pagina.get_by_role("button", name="Empezar").click()
    expect(pagina.get_by_role("heading", name="Preparación terminada")).to_be_focused(timeout=LARGO)
    assert enviado["beats"]["desplazar_ms"] == -120
    assert enviado["beats"]["tempo"] == "doble" and enviado["beats"]["cada"] == 4


_DONDE = """(() => { const e = document.activeElement; const r = e.getBoundingClientRect();
  const b = document.querySelector('.barra').getBoundingClientRect();
  return {quien: e.tagName + '#' + e.id + ' ' + (e.getAttribute('aria-label') || e.textContent.trim().slice(0, 30)),
          arriba: Math.round(r.top), abajo: Math.round(r.bottom), barra: Math.round(b.bottom),
          fuera: e === document.body || !!e.closest('.barra') || e.matches('a[href="#principal"]'), alto: innerHeight}; })()"""


def test_el_foco_nunca_queda_debajo_de_la_barra(navegador, url, videoclip):  # noqa: F811
    """Al ir con Tab por una pantalla baja, la barra fija de arriba no tapa el control con el foco."""
    contexto = navegador.new_context(viewport={"width": 1000, "height": 420})
    pagina = contexto.new_page()
    try:
        preparar_videoclip(pagina, url)
        pagina.get_by_role("heading", level=1).focus()
        tapados = []
        for _ in range(25):
            pagina.keyboard.press("Tab")
            d = pagina.evaluate(_DONDE)
            if not d["fuera"] and (d["arriba"] < d["barra"] or d["abajo"] > d["alto"]):
                tapados.append(d)
        for _ in range(25):                                # y hacia atrás
            pagina.keyboard.press("Shift+Tab")
            d = pagina.evaluate(_DONDE)
            if not d["fuera"] and (d["arriba"] < d["barra"] or d["abajo"] > d["alto"]):
                tapados.append(d)
        assert tapados == [], tapados
    finally:
        contexto.close()


def test_anadir_cancion_desde_la_pantalla(pagina, url, videoclip, tmp_path):  # noqa: F811
    import wave
    from asistente.rutas import buscar_herramienta
    if buscar_herramienta("ffprobe") is None:
        pytest.skip("No hay ffprobe")
    origen = tmp_path / "Otra canción.wav"
    with wave.open(str(origen), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\1\0" * 8000 * 4)
    # El diálogo de Windows lo pone pywebview; aquí se simula que el montador ha elegido ese archivo.
    ruta_js = str(origen).replace("\\", "\\\\")
    pagina.add_init_script("window.pywebview = { api: { elegir_cancion: async () => \"" + ruta_js + "\" } };")
    preparar_videoclip(pagina, url)
    pagina.get_by_role("button", name="Añadir canción…").focus()
    pagina.keyboard.press("Enter")
    expect(pagina.locator("#sincronizar-plan")).to_have_text("Cada toma con la canción «Otra canción.wav».")
    expect(pagina.locator("#anuncio")).to_contain_text("Canción añadida: Otra canción.wav")
    expect(pagina.get_by_label("Canción", exact=True)).to_be_focused()
    assert origen.exists()


def test_resultado_con_clips_sin_sincronizar_se_ve_y_se_anuncia(pagina, url, videoclip, monkeypatch):  # noqa: F811
    datos = {"modo": "cancion", "cancion": "luna.wav", "secuencia": "01_Videoclip — luna", "total": 2, "grupos": 1,
             "colocados": [{"archivo": "C0001.MP4", "contra": "luna.wav", "tc": "00:00:10:00", "grupo": 1,
                            "confianza": 90, "deriva": None}],
             "fuera": [{"archivo": "C0002.MP4", "motivo": "No coincide con la canción.", "sin_sonido": False,
                        "tc": "00:01:12:08", "contra": "luna.wav", "confianza": 30, "otro_tc": None}]}
    monkeypatch.setattr(modulo_preparar, "ejecutar_pasos", lambda ctx, entorno, pasos: {
        "sincronizar": ResultadoPaso(hechos=1, datos=datos), "beats": ResultadoPaso(saltados=1, datos={}),
        "xml": ResultadoPaso(hechos=1, datos={"xml": None})})
    preparar_videoclip(pagina, url)
    pagina.get_by_role("button", name="Empezar").click()
    expect(pagina.get_by_role("heading", name="Preparación terminada")).to_be_focused(timeout=LARGO)
    expect(pagina.locator("#paso-sincronizar-estado")).to_have_text("Colocados 1 de 2")
    expect(pagina.locator("#preparado-sueltos-titulo")).to_have_text("1 clip sin sincronizar")
    expect(pagina.locator("#preparado-sueltos-lista")).to_contain_text("Creo que iría en 00:01:12:08 (poco seguro: 30 %)")
    expect(pagina.locator("#anuncio")).to_contain_text("1 clip sin sincronizar: están en «99_Sin sincronizar».")


def test_transcripcion_glosario_y_buscar_con_teclado(pagina, url, proyecto):  # noqa: F811
    """Fase 6: vista Transcripción desde Preparar; guardar el glosario y buscar, todo con teclado."""
    ir_a_preparar(pagina, url)
    expect(pagina.get_by_role("switch", name="Transcribir")).to_have_attribute("aria-checked", "true")
    expect(pagina.get_by_role("combobox", name="Idioma")).to_have_value("es")
    boton = pagina.get_by_role("button", name="Transcripción", exact=True)
    boton.focus()
    pagina.keyboard.press("Enter")
    titulo = pagina.get_by_role("heading", level=1)
    expect(titulo).to_have_text("Transcripción de «El último tren»")
    expect(titulo).to_be_focused()
    expect(pagina.locator("#voz-datos")).to_contain_text("Todavía no hay nada transcrito")
    glosario = pagina.get_by_role("textbox", name="Un nombre o palabra por línea")
    glosario.focus()
    pagina.keyboard.type("José\njose\nCastellarri")
    pagina.get_by_role("button", name="Guardar glosario").focus()
    pagina.keyboard.press("Enter")
    expect(pagina.locator("#glosario-estado")).to_have_text("Glosario guardado (2 términos).")
    expect(glosario).to_have_value("José\nCastellarri")
    buscar = pagina.get_by_role("textbox", name="Palabra o frase")
    buscar.focus()
    pagina.keyboard.press("Enter")
    expect(pagina.locator("#buscar-estado")).to_have_text("Escribe una palabra o frase para buscar.")
    pagina.keyboard.type("tren")
    pagina.keyboard.press("Enter")
    expect(pagina.locator("#buscar-estado")).to_have_text("No se dice «tren» en ningún clip.")


def test_analizar_nota_minima_con_teclado(pagina, url, proyecto):  # noqa: F811
    """Fase 7: «Analizar y Selects» encendido de serie; la nota mínima se cambia con teclado y se resume."""
    ir_a_preparar(pagina, url)
    expect(pagina.get_by_role("switch", name="Analizar y Selects")).to_have_attribute("aria-checked", "true")
    nota = pagina.get_by_role("spinbutton", name="Nota mínima para «Selects» (0 a 100)")
    expect(nota).to_have_value("70")
    nota.focus()
    pagina.keyboard.press("Control+a")
    pagina.keyboard.type("150")
    pagina.keyboard.press("Tab")
    expect(nota).to_have_value("100")
    pagina.get_by_role("button", name="Empezar").focus()
    pagina.keyboard.press("Enter")
    expect(pagina.get_by_role("heading", name="Preparación terminada")).to_be_focused(timeout=LARGO)
    expect(pagina.locator("#paso-analizar-estado")).to_contain_text("selects")   # clips de prueba perfectos: nota 100
