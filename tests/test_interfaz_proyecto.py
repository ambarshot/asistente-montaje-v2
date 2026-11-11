"""Pruebas de las vistas Proyecto, Plantillas e Importar (Fase 3), con el Edge del sistema."""

import time
from pathlib import Path

import pytest

from ayudas import Ctx
from test_interfaz import navegador, url  # noqa: F401  (fixtures compartidas)

pytestmark = pytest.mark.interfaz
sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

from asistente import importar as modulo_importar, plan_importacion  # noqa: E402
from asistente.copia import FalloCopia  # noqa: E402
from asistente.importar import importar  # noqa: E402
from asistente.plantillas import cargar_plantillas  # noqa: E402
from asistente.proyecto import anotar_reciente, crear_proyecto  # noqa: E402

LARGO = 60000


@pytest.fixture
def pagina(navegador, url):  # noqa: F811
    contexto = navegador.new_context(viewport={"width": 1200, "height": 800})
    p = contexto.new_page()
    p.add_init_script("window.__ruta = null; window.pywebview = { api: { elegir_carpeta: async () => window.__ruta } };")
    yield p
    contexto.close()


@pytest.fixture
def proyecto(tmp_path):
    ruta = crear_proyecto(tmp_path / "Proyectos", "El último tren", "cortometraje", cargar_plantillas()["dia_camara"])
    anotar_reciente(ruta)
    return ruta


def abrir_reciente(pagina, url):  # noqa: F811
    pagina.goto(url)
    boton = pagina.get_by_role("button", name="El último tren")
    boton.focus()
    pagina.keyboard.press("Enter")
    expect(pagina.get_by_role("heading", level=1)).to_have_text("Importar a «El último tren»")


def soltar(pagina, *rutas):
    pagina.evaluate("r => window.asistente.recibirCarpetas(r)", [str(r) for r in rutas])


def revisar(pagina):
    pagina.get_by_role("button", name="Revisar antes de copiar").click()
    expect(pagina.get_by_role("heading", name="Esto es lo que he encontrado")).to_be_focused(timeout=LARGO)


def test_crear_proyecto_con_teclado(pagina, url, tmp_path):  # noqa: F811
    pagina.goto(url)
    expect(pagina.get_by_role("heading", level=1)).to_have_text("Proyecto")
    expect(pagina.locator("#nuevo-plantilla")).to_have_value("ficcion")  # Cortometraje → Ficción
    for _ in range(3):  # Saltar, Acerca de, Nombre
        pagina.keyboard.press("Tab")
    expect(pagina.get_by_role("textbox", name="Nombre")).to_be_focused()
    pagina.keyboard.type("Mi corto")
    pagina.keyboard.press("Tab")
    pagina.keyboard.type(str(tmp_path))
    pagina.keyboard.press("Tab")  # Elegir carpeta…
    pagina.keyboard.press("Tab")
    expect(pagina.get_by_label("Tipo de trabajo")).to_be_focused()
    pagina.keyboard.press("ArrowDown")  # Reel
    expect(pagina.locator("#nuevo-plantilla")).to_have_value("reel")
    expect(pagina.locator("#anuncio")).to_contain_text("Reel / redes")
    expect(pagina.locator("#plantilla-vista")).to_contain_text("Mi corto")
    pagina.keyboard.press("Tab")
    pagina.keyboard.press("ArrowUp")  # se puede cambiar a mano
    cambiada = pagina.locator("#nuevo-plantilla").input_value()
    assert cambiada != "reel"
    pagina.keyboard.press("Tab")  # Crear o editar plantillas…
    pagina.keyboard.press("Tab")
    expect(pagina.get_by_role("button", name="Crear proyecto")).to_be_focused()
    pagina.keyboard.press("Enter")
    titulo = pagina.get_by_role("heading", level=1)
    expect(titulo).to_have_text("Importar a «Mi corto»")
    expect(titulo).to_be_focused()
    assert (tmp_path / "Mi corto" / "XML").is_dir()


def test_titulo_en_una_linea(pagina, url, proyecto):  # noqa: F811
    abrir_reciente(pagina, url)
    alto, linea = pagina.evaluate("""() => { const h = document.getElementById('importar-titulo');
        return [h.getBoundingClientRect().height, parseFloat(getComputedStyle(h).lineHeight)]; }""")
    assert alto < linea * 1.5


def test_crear_proyecto_sin_nombre_avisa(pagina, url, tmp_path):  # noqa: F811
    pagina.goto(url)
    pagina.get_by_label("Dónde se guarda").fill(str(tmp_path))
    pagina.get_by_role("button", name="Crear proyecto").click()
    expect(pagina.locator("#aviso")).to_be_focused()
    expect(pagina.locator("#aviso-texto")).to_have_text("Escribe un nombre para el proyecto.")


def test_abrir_reciente(pagina, url, proyecto):  # noqa: F811
    abrir_reciente(pagina, url)
    expect(pagina.locator("#importar-datos")).to_contain_text(str(proyecto))
    expect(pagina.locator("#pendiente")).to_be_hidden()


def test_quitar_origen_con_teclado(pagina, url, proyecto, tmp_path):  # noqa: F811
    a, b = tmp_path / "Tarjeta A", tmp_path / "Tarjeta B"
    a.mkdir()
    b.mkdir()
    abrir_reciente(pagina, url)
    soltar(pagina, a, b)
    expect(pagina.locator("#origenes li")).to_have_count(2)
    expect(pagina.get_by_role("button", name="Revisar antes de copiar")).to_be_focused()
    pagina.get_by_role("button", name=f"Quitar {a}").focus()
    pagina.keyboard.press("Enter")
    expect(pagina.locator("#origenes li")).to_have_count(1)
    expect(pagina.get_by_role("button", name=f"Quitar {b}")).to_be_focused()


def test_donde_esta_muestra_aviso(pagina, url, proyecto, tmp_path):  # noqa: F811
    abrir_reciente(pagina, url)
    soltar(pagina, tmp_path)
    expect(pagina.locator("#aviso-donde-esta")).to_be_hidden()
    pagina.get_by_label("Usar el material donde está, sin copiar").check()
    expect(pagina.locator("#aviso-donde-esta")).to_be_visible()
    expect(pagina.locator("#aviso-donde-esta")).to_contain_text("no muevas ni renombres")
    expect(pagina.get_by_label("Hacer también una copia en otro disco")).to_be_hidden()


def test_importar_de_principio_a_fin(pagina, url, proyecto, rodaje):  # noqa: F811
    abrir_reciente(pagina, url)
    soltar(pagina, rodaje)
    pagina.keyboard.press("Enter")  # el foco ya está en «Revisar antes de copiar»
    expect(pagina.get_by_role("heading", name="Esto es lo que he encontrado")).to_be_focused(timeout=LARGO)
    resumen = pagina.locator("#resumen")
    expect(resumen.get_by_role("row", name="Vídeos")).to_be_visible()
    expect(resumen).to_contain_text("Sony ILME-FX3")
    expect(pagina.locator("#resumen-avisos")).to_contain_text("Apple iPhone 15")
    expect(pagina.locator("#espacio")).to_contain_text("✓ Cabe")
    pagina.get_by_role("button", name="Copiar y verificar").click()
    expect(pagina.get_by_role("heading", name="Importación terminada")).to_be_focused(timeout=LARGO)
    hecho = pagina.locator("#hecho")
    expect(hecho).to_contain_text("copiados y verificados")
    expect(hecho).to_contain_text("El material original no se ha modificado.")
    expect(hecho).to_contain_text("Premiere y DaVinci.xml")
    expect(pagina.locator("#hecho-fallidos")).to_be_hidden()
    assert list((proyecto / "XML").glob("*.xml"))


def test_errores_destacados_con_consejo(pagina, url, proyecto, rodaje, monkeypatch):  # noqa: F811
    real = modulo_importar.copiar_verificado

    def falla_el_wav(origen, destinos, avance, cancelado, **kw):
        if Path(origen).suffix == ".WAV":
            raise FalloCopia("lectura", "sector dañado")
        return real(origen, destinos, avance, cancelado, **kw)

    monkeypatch.setattr(modulo_importar, "copiar_verificado", falla_el_wav)
    abrir_reciente(pagina, url)
    soltar(pagina, rodaje)
    revisar(pagina)
    pagina.get_by_role("button", name="Copiar y verificar").click()
    titulo = pagina.get_by_role("heading", name="Importación terminada con errores")
    expect(titulo).to_be_focused(timeout=LARGO)
    fallidos = pagina.locator("#hecho-fallidos")
    expect(fallidos.get_by_role("heading")).to_have_text("1 archivo no se ha podido copiar")
    expect(fallidos).to_contain_text("ZOOM0001.WAV")
    expect(fallidos).to_contain_text("No formatees la tarjeta")
    # Los errores van antes que el resumen de lo copiado
    assert pagina.evaluate("""() => document.getElementById('hecho-fallidos')
        .compareDocumentPosition(document.getElementById('hecho-resumen')) & Node.DOCUMENT_POSITION_FOLLOWING""")
    expect(pagina.locator("#anuncio")).to_contain_text("No formatees la tarjeta")


def test_espacio_insuficiente_bloquea(pagina, url, proyecto, rodaje, monkeypatch):  # noqa: F811
    monkeypatch.setattr(plan_importacion, "_libre", lambda ruta: 1)
    abrir_reciente(pagina, url)
    soltar(pagina, rodaje)
    revisar(pagina)
    expect(pagina.locator("#espacio")).to_contain_text("⚠ No cabe")
    boton = pagina.get_by_role("button", name="Copiar y verificar")
    expect(boton).to_be_disabled()
    expect(boton).to_have_accessible_description(pagina.locator("#copiar-razon").inner_text())
    expect(pagina.locator("#copiar-razon")).to_contain_text("No cabe en")
    pagina.get_by_role("button", name="Cambiar algo").click()
    expect(pagina.get_by_role("button", name="Revisar antes de copiar")).to_be_focused()


def test_copiando_muestra_archivo_y_esc_cancela(pagina, url, proyecto, rodaje, monkeypatch):  # noqa: F811
    real = modulo_importar.copiar_verificado

    def lento(origen, destinos, avance, cancelado, fase=lambda f: None):
        fase("copiando")
        for _ in range(100):  # hasta 10 s, o hasta que se cancele
            if cancelado():
                break
            time.sleep(0.1)
        return real(origen, destinos, avance, cancelado, fase=fase)

    monkeypatch.setattr(modulo_importar, "copiar_verificado", lento)
    abrir_reciente(pagina, url)
    soltar(pagina, rodaje)
    revisar(pagina)
    pagina.get_by_role("button", name="Copiar y verificar").click()
    expect(pagina.get_by_role("button", name="Cancelar")).to_be_focused()
    expect(pagina.locator("#estado-imp")).to_contain_text("Copiando «", timeout=LARGO)
    expect(pagina.locator("#estado-imp")).to_contain_text("Archivo 1 de ")
    pagina.keyboard.press("Escape")
    continuar = pagina.get_by_role("button", name="Continuar la importación")
    expect(continuar).to_be_focused(timeout=LARGO)
    expect(pagina.locator("#anuncio")).to_contain_text("Lo ya copiado está verificado")


def test_continuar_importacion(pagina, url, proyecto, rodaje):  # noqa: F811
    resultado = plan_importacion.analizar(Ctx(), proyecto, [rodaje], "copiar", None)
    with pytest.raises(Exception):
        importar(Ctx(cancelar_tras=2), proyecto, resultado["importacion"])
    abrir_reciente(pagina, url)
    expect(pagina.locator("#pendiente")).to_be_visible()
    pagina.get_by_role("button", name="Continuar la importación").click()
    expect(pagina.get_by_role("heading", name="Importación terminada")).to_be_focused(timeout=LARGO)
    expect(pagina.locator("#pendiente")).to_be_hidden()


def test_editor_plantillas_con_teclado(pagina, url):  # noqa: F811
    pagina.goto(url)
    abrir = pagina.get_by_role("button", name="Crear o editar plantillas…")
    abrir.focus()
    pagina.keyboard.press("Enter")
    dialogo = pagina.get_by_role("dialog", name="Plantillas de carpetas")
    expect(dialogo).to_be_visible()
    expect(pagina.get_by_label("Plantilla", exact=True)).to_be_focused()
    expect(pagina.locator("#plantilla-tipo")).to_contain_text("Viene con la app")
    expect(dialogo.get_by_role("button", name="Borrar")).to_be_disabled()
    nombre = dialogo.get_by_label("Nombre")
    nombre.focus()
    pagina.keyboard.press("Control+a")
    pagina.keyboard.type("Mis cortos")
    video = dialogo.get_by_label("Vídeo")
    video.focus()
    pagina.keyboard.press("Control+a")
    pagina.keyboard.type("BRUTOS/")
    dialogo.get_by_role("button", name="Insertar {camara}").click()
    expect(video).to_have_value("BRUTOS/{camara}")
    expect(pagina.locator("#pl-vista")).to_contain_text("BRUTOS/Sony ILME-FX3/C0001.MP4")
    dialogo.get_by_role("button", name="Guardar").focus()
    pagina.keyboard.press("Enter")
    expect(pagina.locator("#anuncio")).to_contain_text("Plantilla «Mis cortos» guardada.")
    expect(pagina.locator("#plantilla-elegida option:checked")).to_have_text("Mis cortos")
    expect(dialogo.get_by_role("button", name="Borrar")).to_be_enabled()
    pagina.keyboard.press("Escape")
    expect(dialogo).to_be_hidden()
    expect(abrir).to_be_focused()
    expect(pagina.locator("#nuevo-plantilla option:checked")).to_have_text("Mis cortos")
    expect(pagina.locator("#plantilla-vista")).to_contain_text("BRUTOS")


def test_editor_plantillas_errores(pagina, url):  # noqa: F811
    pagina.goto(url)
    pagina.get_by_role("button", name="Crear o editar plantillas…").click()
    dialogo = pagina.get_by_role("dialog", name="Plantillas de carpetas")
    dialogo.get_by_label("Vídeo").fill("C:/fuera")
    dialogo.get_by_role("button", name="Guardar").click()
    expect(pagina.locator("#pl-errores")).to_be_visible()
    expect(dialogo).to_be_visible()


def test_doble_clic_lanza_una_sola_copia(pagina, url, proyecto, rodaje):  # noqa: F811
    abrir_reciente(pagina, url)
    soltar(pagina, rodaje)
    revisar(pagina)
    peticiones = []
    pagina.on("request", lambda r: peticiones.append(r) if r.method == "POST" and r.url.endswith("/api/trabajos") else None)
    pagina.get_by_role("button", name="Copiar y verificar").dblclick()
    expect(pagina.get_by_role("heading", name="Importación terminada")).to_be_focused(timeout=LARGO)
    assert len(peticiones) == 1
    expect(pagina.locator("#aviso")).to_be_hidden()
