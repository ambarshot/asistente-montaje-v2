"""Pruebas de la pantalla contra el servidor real, con el Edge del sistema (mismo motor
que la ventana de la app). La ventana pywebview se simula con un objeto JS."""

import re
import threading
import time

import pytest
import uvicorn

pytestmark = pytest.mark.interfaz
sync_api = pytest.importorskip("playwright.sync_api")

from asistente import servidor  # noqa: E402
from asistente.trabajos import GestorTrabajos  # noqa: E402

CLAVE = "clave-interfaz"


@pytest.fixture(scope="module")
def url():
    app = servidor.crear_app(CLAVE, GestorTrabajos())
    puerto = servidor.puerto_libre()
    srv = uvicorn.Server(servidor.config_servidor(app, puerto))
    hilo = threading.Thread(target=srv.run, daemon=True)
    hilo.start()
    while not srv.started:
        time.sleep(0.02)
    yield f"http://127.0.0.1:{puerto}/"
    srv.should_exit = True
    hilo.join(5)


@pytest.fixture(scope="module")
def navegador():
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="msedge")
        except Exception as error:  # sin Edge no se pueden hacer estas pruebas
            pytest.skip(f"Edge no disponible: {error}")
        yield b
        b.close()


@pytest.fixture
def pagina(navegador, url):
    contexto = navegador.new_context(viewport={"width": 1200, "height": 800})
    p = contexto.new_page()
    p.add_init_script("window.__ruta = null; window.pywebview = { api: { elegir_carpeta: async () => window.__ruta } };")
    p.goto(url + "#suelta")  # la vista «sin proyecto» de las Fases 1 y 2
    yield p
    contexto.close()


@pytest.fixture
def carpeta(tmp_path):
    raiz = tmp_path / "Tarjeta Año 2º"
    raiz.mkdir()
    (raiz / "C0001.MP4").write_bytes(b"v" * 2048)
    (raiz / "ZOOM0001.WAV").write_bytes(b"a" * 10)
    return raiz


def elegir(pagina, ruta):
    pagina.evaluate("r => { window.__ruta = r; }", str(ruta))
    pagina.get_by_role("button", name="Elegir carpeta…").click()


def test_nombres_accesibles(pagina):
    expect = sync_api.expect
    expect(pagina.get_by_role("heading", level=1)).to_have_text("Trae el material")
    expect(pagina.get_by_role("button", name="Elegir carpeta…")).to_be_visible()
    expect(pagina.get_by_role("button", name="Acerca de")).to_be_visible()
    assert pagina.locator("[aria-live]").count() >= 1
    assert pagina.locator("h1:visible").count() == 1


def test_ingles_en_todas_las_pantallas(navegador, url):
    from asistente.idiomas import cambiar_idioma

    cambiar_idioma("en")
    pagina = navegador.new_page()
    try:
        pagina.goto(url + "#suelta")
        expect = sync_api.expect
        expect(pagina.locator("html")).to_have_attribute("lang", "en")
        expect(pagina.get_by_role("button", name="Choose folder…")).to_be_visible()
        for vista in pagina.locator("[data-vista]").all():
            # Inspecciona también las pantallas que normalmente requieren un proyecto.
            vista.evaluate("elemento => elemento.hidden = false")
            assert not re.search(r"[áéíóúñü¿¡]", vista.inner_text(), re.IGNORECASE), vista.inner_text()
            vista.evaluate("elemento => elemento.hidden = true")
    finally:
        pagina.close()


def test_selector_de_idioma_con_teclado(pagina):
    from asistente.idiomas import idioma_actual

    expect = sync_api.expect
    pagina.keyboard.press("Tab")
    pagina.keyboard.press("Tab")
    pagina.keyboard.press("Enter")
    expect(pagina.get_by_role("button", name="Cerrar")).to_be_focused()
    selector = pagina.get_by_role("combobox", name="Idioma")
    pagina.keyboard.press("Shift+Tab")
    pagina.keyboard.press("Shift+Tab")
    expect(selector).to_be_focused()
    pagina.keyboard.press("ArrowDown")
    pagina.keyboard.press("Tab")
    expect(pagina.get_by_role("button", name="Aplicar idioma")).to_be_focused()
    pagina.keyboard.press("Enter")
    expect(pagina.locator("html")).to_have_attribute("lang", "en")
    assert idioma_actual() == "en"


def test_recorrido_con_teclado(pagina, carpeta):
    expect = sync_api.expect
    pagina.evaluate("r => { window.__ruta = r; }", str(carpeta))
    orden = []
    for _ in range(4):
        pagina.keyboard.press("Tab")
        orden.append(pagina.evaluate("document.activeElement.textContent.trim()"))
    assert orden == ["Saltar al contenido", "Acerca de", "Volver a proyectos", "Elegir carpeta…"]
    pagina.keyboard.press("Enter")  # Elegir carpeta…
    expect(pagina.get_by_role("button", name="Crear XML")).to_be_focused()
    pagina.keyboard.press("Tab")
    expect(pagina.get_by_role("button", name="Revisar carpeta")).to_be_focused()
    pagina.keyboard.press("Enter")  # Revisar carpeta
    expect(pagina.get_by_role("heading", name="Qué hay en la carpeta")).to_be_focused()


def test_revisar_y_ver_resultado(pagina, carpeta):
    expect = sync_api.expect
    elegir(pagina, carpeta)
    expect(pagina.locator("#elegida-nombre")).to_have_text("Tarjeta Año 2º")
    pagina.get_by_role("button", name="Revisar carpeta").click()
    tabla = pagina.get_by_role("table")
    expect(tabla).to_be_visible()
    expect(tabla.get_by_role("row", name="Vídeo")).to_contain_text("2,0 KB")
    expect(tabla.get_by_role("row", name="Total")).to_contain_text("2")
    expect(pagina.locator("#anuncio")).to_contain_text("Revisión terminada: 2 archivos.")
    expect(pagina.locator("#trabajo")).to_have_attribute("data-estado", "terminado")


def test_carpeta_inexistente_mensaje(pagina, tmp_path):
    expect = sync_api.expect
    elegir(pagina, tmp_path / "no existe")
    aviso = pagina.locator("#aviso")
    expect(aviso).to_be_visible()
    expect(aviso).to_contain_text("No encuentro esa carpeta.")
    expect(aviso).to_be_focused()
    expect(aviso.get_by_text("Ver detalles")).to_be_visible()


def test_ruta_escrita_sin_ventana(navegador, url, carpeta):
    expect = sync_api.expect
    contexto = navegador.new_context()
    p = contexto.new_page()
    p.goto(url + "#suelta")
    p.get_by_role("button", name="Elegir carpeta…").click()
    campo = p.get_by_label("Ruta de la carpeta")
    expect(campo).to_be_focused()
    campo.fill(str(carpeta))
    campo.press("Enter")
    expect(p.locator("#elegida-nombre")).to_have_text("Tarjeta Año 2º")
    contexto.close()


def test_cancelar_desde_interfaz(pagina, carpeta, monkeypatch):
    expect = sync_api.expect

    def lento(ctx, ruta):
        for i in range(1000):
            ctx.comprobar_cancelado()
            ctx.progreso(i, 1000, f"Revisando {i} de 1000")
            time.sleep(0.01)

    monkeypatch.setitem(servidor.TRABAJOS, "revisar", lento)
    elegir(pagina, carpeta)
    pagina.get_by_role("button", name="Revisar carpeta").click()
    cancelar = pagina.get_by_role("button", name="Cancelar")
    expect(cancelar).to_be_focused()
    expect(pagina.locator("#estado")).to_contain_text("de 1000")
    pagina.keyboard.press("Enter")
    expect(pagina.locator("#estado")).to_have_text("Cancelado. No se ha cambiado nada.")
    expect(cancelar).to_be_hidden()
    expect(pagina.get_by_role("button", name="Revisar carpeta")).to_be_focused()


def test_esc_cancela_el_trabajo(pagina, carpeta, monkeypatch):
    expect = sync_api.expect

    def lento(ctx, ruta):
        while True:
            ctx.comprobar_cancelado()
            time.sleep(0.01)

    monkeypatch.setitem(servidor.TRABAJOS, "revisar", lento)
    elegir(pagina, carpeta)
    pagina.get_by_role("button", name="Revisar carpeta").click()
    expect(pagina.get_by_role("button", name="Cancelar")).to_be_focused()
    pagina.keyboard.press("Escape")
    expect(pagina.locator("#trabajo")).to_have_attribute("data-estado", "cancelado")


def test_acerca_esc_devuelve_foco(pagina):
    expect = sync_api.expect
    boton = pagina.get_by_role("button", name="Acerca de")
    boton.click()
    dialogo = pagina.get_by_role("dialog", name="Acerca de")
    expect(dialogo).to_be_visible()
    expect(dialogo).to_contain_text("Versión")
    expect(pagina.get_by_role("button", name="Cerrar")).to_be_focused()
    pagina.keyboard.press("Escape")
    expect(dialogo).to_be_hidden()
    expect(boton).to_be_focused()


def test_sondeo_una_peticion_a_la_vez(pagina, carpeta, monkeypatch):
    """Si el servidor tarda en responder, no se acumulan peticiones ni se vuelve atrás."""
    expect = sync_api.expect

    def lento(ctx, ruta):
        for i in range(20):
            ctx.comprobar_cancelado()
            ctx.progreso(i, 20, f"Revisando {i} de 20")
            time.sleep(0.05)
        return {"archivos": 0, "bytes": 0, "por_tipo": {"otros": {"archivos": 0, "bytes": 0}}}

    monkeypatch.setitem(servidor.TRABAJOS, "revisar", lento)
    vuelo = {"ahora": 0, "maximo": 0}

    def retrasar(ruta):
        vuelo["ahora"] += 1
        vuelo["maximo"] = max(vuelo["maximo"], vuelo["ahora"])
        respuesta = ruta.fetch()
        pagina.wait_for_timeout(700)
        vuelo["ahora"] -= 1
        ruta.fulfill(response=respuesta)

    pagina.route("**/api/trabajos/*", retrasar)
    elegir(pagina, carpeta)
    pagina.get_by_role("button", name="Revisar carpeta").click()
    expect(pagina.locator("#trabajo")).to_have_attribute("data-estado", "terminado", timeout=15000)
    pagina.wait_for_timeout(1500)
    expect(pagina.locator("#trabajo")).to_have_attribute("data-estado", "terminado")
    assert vuelo["maximo"] == 1


def test_servidor_no_responde(pagina, carpeta, monkeypatch):
    """Si el servidor deja de responder, se avisa y se desbloquean los botones."""
    expect = sync_api.expect

    def eterno(ctx, ruta):  # acaba solo a los 15 s para no dejar hilos vivos
        fin = time.monotonic() + 15
        while time.monotonic() < fin:
            ctx.comprobar_cancelado()
            time.sleep(0.01)

    monkeypatch.setitem(servidor.TRABAJOS, "revisar", eterno)
    elegir(pagina, carpeta)
    pagina.route("**/api/trabajos/*", lambda r: r.fulfill(status=500, body="{}"))
    pagina.get_by_role("button", name="Revisar carpeta").click()
    aviso = pagina.locator("#aviso")
    expect(aviso).to_contain_text("He perdido el contacto con la revisión", timeout=10000)
    expect(pagina.get_by_role("button", name="Revisar carpeta")).to_be_enabled()
    expect(pagina.get_by_role("button", name="Cancelar")).to_be_hidden()
    pagina.unroute("**/api/trabajos/*")


def test_aviso_se_lee_una_sola_vez(pagina, tmp_path):
    """El aviso recibe el foco (y así se lee); si además fuera role=alert se leería dos veces."""
    expect = sync_api.expect
    elegir(pagina, tmp_path / "no existe")
    aviso = pagina.locator("#aviso")
    expect(aviso).to_be_focused()
    assert pagina.get_by_role("alert").count() == 0
    expect(aviso).to_have_accessible_name(
        "No encuentro esa carpeta. Puede que se haya desconectado el disco o la tarjeta.")


def test_boton_elegir_explica_que_solo_se_ven_carpetas(pagina):
    expect = sync_api.expect
    boton = pagina.get_by_role("button", name="Elegir carpeta…")
    expect(boton).to_have_accessible_description(
        "En esta ventana solo se ven carpetas: entra en la del material y pulsa «Seleccionar carpeta».")
    expect(pagina.get_by_text("En esta ventana solo se ven carpetas")).to_be_visible()


def test_soltar_varias_carpetas_avisa(pagina, carpeta):
    expect = sync_api.expect
    pagina.evaluate("r => window.asistente.recibirCarpetas([r, 'C:/otra', 'C:/otra2'])", str(carpeta))
    expect(pagina.locator("#elegida-nombre")).to_have_text("Tarjeta Año 2º")
    expect(pagina.locator("#elegida-nota")).to_have_text(
        "Has soltado 3 carpetas y solo uso la primera. Para revisar otra, suéltala sola.")
    pagina.evaluate("r => window.asistente.recibirCarpetas([r])", str(carpeta))
    expect(pagina.locator("#elegida-nota")).to_be_hidden()


def test_crear_xml_con_teclado(pagina, muestras):
    expect = sync_api.expect
    pagina.evaluate("r => { window.__ruta = r; }", str(muestras))
    for _ in range(4):  # Saltar, Acerca de, Volver a proyectos, Elegir carpeta…
        pagina.keyboard.press("Tab")
    pagina.keyboard.press("Enter")  # Elegir carpeta…
    expect(pagina.get_by_role("button", name="Crear XML")).to_be_focused()
    pagina.keyboard.press("Enter")
    titulo = pagina.get_by_role("heading", name="XML creado")
    expect(titulo).to_be_focused(timeout=20000)
    expect(pagina.locator("#anuncio")).to_contain_text("XML creado")


def test_xml_resultado_y_abrir_carpeta(pagina, muestras, monkeypatch):
    expect = sync_api.expect
    abiertas = []
    monkeypatch.setattr(servidor, "abrir_en_explorador", abiertas.append)
    elegir(pagina, muestras)
    pagina.get_by_role("button", name="Crear XML").click()
    resultado = pagina.locator("#xml")
    expect(resultado.get_by_role("heading", name="XML creado")).to_be_visible(timeout=20000)
    expect(resultado).to_contain_text("Rodaje día 1 — Premiere y DaVinci.xml")
    expect(resultado).to_contain_text("Rodaje día 1 — Final Cut y DaVinci.fcpxml")
    expect(resultado).to_contain_text("Premiere Pro y DaVinci Resolve")
    expect(resultado.get_by_role("list", name="Cosas a revisar")).to_contain_text("roto.mp4")
    resultado.get_by_role("button", name="Abrir carpeta").click()
    expect(pagina.locator("#anuncio")).to_contain_text("Abriendo la carpeta")
    assert len(abiertas) == 1


def test_xml_error_sin_videos(pagina, tmp_path):
    expect = sync_api.expect
    (tmp_path / "Notas").mkdir()
    (tmp_path / "Notas" / "guion.txt").write_text("hola", encoding="utf-8")
    elegir(pagina, tmp_path / "Notas")
    pagina.get_by_role("button", name="Crear XML").click()
    aviso = pagina.locator("#aviso")
    expect(aviso).to_be_focused(timeout=10000)
    expect(aviso).to_contain_text("No he encontrado vídeos en esta carpeta.")
    expect(pagina.locator("#xml")).to_be_hidden()
    expect(pagina.get_by_role("button", name="Crear XML")).to_be_enabled()


def test_logo_en_la_cabecera(pagina):
    """A la izquierda del nombre, 28 px de alto, con los colores del logo y oculto al lector de pantalla."""
    logo = pagina.locator(".marca__logo")
    caja, texto = logo.bounding_box(), pagina.locator(".marca").bounding_box()
    assert round(caja["height"]) == 28 and caja["x"] <= texto["x"] + 1
    assert logo.get_attribute("aria-hidden") == "true"
    rellenos = pagina.evaluate("""() => ['.marca__fondo', '.marca__azul', '.marca__naranja'].map(
        s => getComputedStyle(document.querySelector(s)).fill)""")
    assert rellenos[0] != rellenos[1] != rellenos[2] and all(r not in ("none", "rgb(0, 0, 0)") for r in rellenos)
    assert pagina.get_by_text("Asistente de montaje", exact=True).is_visible()
