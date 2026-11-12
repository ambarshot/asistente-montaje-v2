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
