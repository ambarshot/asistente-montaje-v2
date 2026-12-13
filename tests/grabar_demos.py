"""Graba las animaciones de la portada (docs/imagenes/*.gif) con la app real y un rodaje
de prueba generado con ffmpeg (nunca material real). No es un test: se lanza a mano.

Uso: .venv\\Scripts\\python -m pytest -q tests\\grabar_demos.py -p no:cacheprovider --basetemp C:\\Rodajes
(--basetemp: la carpeta que sale en pantalla; pytest la vacía al empezar, así que tiene que ser nueva)
"""

import base64
import importlib.util
import subprocess
import time
from pathlib import Path

import pytest

from test_interfaz import navegador, url  # noqa: F401  (fixtures compartidas)

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect

from asistente import importar as modulo_importar  # noqa: E402
from asistente.plantillas import cargar_plantillas  # noqa: E402
from asistente.proyecto import anotar_reciente, crear_proyecto  # noqa: E402
from asistente.rutas import buscar_herramienta  # noqa: E402
from conftest import _SONY_XML, _clip, _ffmpeg  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
IMAGENES = RAIZ / "docs" / "imagenes"
LARGO = 60000
spec = importlib.util.spec_from_file_location("video_a_gif", RAIZ / "scripts" / "video_a_gif.py")
gif = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gif)

PARTE_PEGADO = ("| escena | plano | toma | clip | valoracion | notas |\n|---|---|---|---|---|---|\n"
                "| 3 | 24 | 1 | C0001 | buena | foco perfecto |\n| 3 | 24 | 2 | C0002 | mala | se cruza alguien |\n"
                "| 3 | 25 | 1 | C0003 | buena | |\n")


def rodaje_ordenado(raiz: Path) -> Path:
    """Un rodaje pequeño y limpio para enseñar: tres clips de una Sony, un móvil y la grabadora."""
    ffmpeg = buscar_herramienta("ffmpeg")
    clip = raiz / "Tarjetas del rodaje" / "Sony A" / "PRIVATE" / "M4ROOT" / "CLIP"
    for n in (1, 2, 3):
        _clip(ffmpeg, clip / f"C000{n}.MP4", fecha=f"2026-11-10T09:{n}0:00Z", tono=300 + n * 100)
        (clip / f"C000{n}M01.XML").write_text(_SONY_XML.format(
            tc=f"10{n}00000", fecha=f"2026-11-10T10:{n}0:00+01:00", serie="1111111"), encoding="utf-8")
    movil = ("-metadata", "com.apple.quicktime.make=Apple", "-metadata", "com.apple.quicktime.model=iPhone 15",
             "-movflags", "use_metadata_tags")
    _clip(ffmpeg, raiz / "Tarjetas del rodaje" / "Móvil" / "IMG_0101.MOV", fps=30, fecha="2026-11-10T09:45:00Z",
          tono=800, extra=movil)
    (raiz / "Tarjetas del rodaje" / "Sonido").mkdir(parents=True)
    _ffmpeg(ffmpeg, "-f", "lavfi", "-i", "sine=duration=2:sample_rate=48000", "-c:a", "pcm_s24le",
            "-write_bext", "1", "-metadata", "encoded_by=ZOOM F6", "-metadata", "origination_date=2026-11-10",
            "-metadata", "origination_time=10:10:00", str(raiz / "Tarjetas del rodaje" / "Sonido" / "ZOOM0001.WAV"))
    return raiz / "Tarjetas del rodaje"


class Escenas:
    """Apunta en qué segundo de la grabación empieza y acaba cada escena."""

    def __init__(self):
        self.marcas: dict[str, list[float]] = {}

    def empieza(self, nombre):
        self.marcas[nombre] = [time.time()]

    def acaba(self, nombre):
        self.marcas[nombre].append(time.time())


class Pantalla:
    """Graba la página con el «screencast» de Edge (CDP): no hace falta el ffmpeg de Playwright."""

    def __init__(self, contexto, pagina, carpeta: Path):
        self.carpeta, self.fotos = carpeta, []
        carpeta.mkdir(parents=True, exist_ok=True)
        self.cdp = contexto.new_cdp_session(pagina)
        self.cdp.on("Page.screencastFrame", self._foto)
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "everyNthFrame": 1})

    def _foto(self, evento):
        ruta = self.carpeta / f"{len(self.fotos):05d}.jpg"
        ruta.write_bytes(base64.b64decode(evento["data"]))
        self.fotos.append((evento["metadata"]["timestamp"], ruta))
        self.cdp.send("Page.screencastFrameAck", {"sessionId": evento["sessionId"]})

    def video(self, fin: float) -> tuple[Path, float]:
        """Un vídeo a ritmo fijo con las fotos (cada una dura hasta la siguiente). Devuelve (vídeo, segundo 0)."""
        self.cdp.send("Page.stopScreencast")
        if not self.fotos:
            raise SystemExit("Edge no ha mandado ninguna imagen de la pantalla: ¿está minimizado o bloqueado?")
        lista = self.carpeta / "lista.txt"
        lineas = []
        for i, (t, ruta) in enumerate(self.fotos):
            siguiente = self.fotos[i + 1][0] if i + 1 < len(self.fotos) else fin
            lineas += [f"file '{ruta.name}'", f"duration {max(siguiente - t, 0.001):.3f}"]
        lineas.append(f"file '{self.fotos[-1][1].name}'")
        lista.write_text("\n".join(lineas) + "\n", encoding="utf-8")
        video = self.carpeta / "pantalla.mp4"
        subprocess.run([str(buscar_herramienta("ffmpeg")), "-v", "error", "-y", "-f", "concat", "-safe", "0",
                        "-i", str(lista), "-vf", "fps=25,scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264",
                        "-crf", "12", "-pix_fmt", "yuv420p", str(video)], check=True)
        return video, self.fotos[0][0]


def _sin_datos_personales(pagina):
    """Nada de la carpeta de usuario en pantalla: la animación se publica."""
    texto = pagina.evaluate("() => document.body.innerText + [...document.querySelectorAll('input,textarea')].map(c => c.value).join(' ')")
    assert str(Path.home()) not in texto and Path.home().name not in texto, "Graba con --basetemp C:\\Rodajes"


def _ir(pagina, nombre):
    pagina.locator(".vista:not([hidden])").get_by_role("button", name=nombre, exact=True).click()


def test_grabar_demos(navegador, url, tmp_path_factory, tmp_path, monkeypatch):  # noqa: F811
    base = tmp_path_factory.getbasetemp()
    rodaje = rodaje_ordenado(base)
    proyecto = crear_proyecto(base / "Proyectos", "El último tren", "cortometraje",
                              cargar_plantillas()["dia_camara"])
    anotar_reciente(proyecto)

    real = modulo_importar.copiar_verificado

    def pausado(origen, destinos, avance, cancelado, fase=lambda f: None):
        time.sleep(0.4)  # para que se vea el progreso: el rodaje de prueba pesa unos KB
        return real(origen, destinos, avance, cancelado, fase=fase)

    monkeypatch.setattr(modulo_importar, "copiar_verificado", pausado)

    contexto = navegador.new_context(viewport={"width": 1200, "height": 800})
    pagina = contexto.new_page()
    pagina.add_init_script("window.pywebview = { api: { elegir_carpeta: async () => null } };")
    pantalla = Pantalla(contexto, pagina, tmp_path / "fotos")
    e = Escenas()

    # 1. Traer el material: se suelta la carpeta del rodaje y la app lo revisa sin copiar nada
    pagina.goto(url)
    pagina.get_by_role("button", name="El último tren").click()
    expect(pagina.get_by_role("heading", level=1)).to_have_text("Importar a «El último tren»")
    e.empieza("1-importar")
    pagina.wait_for_timeout(700)
    pagina.evaluate("r => window.asistente.recibirCarpetas(r)", [str(rodaje)])
    pagina.wait_for_timeout(900)
    pagina.get_by_role("button", name="Revisar antes de copiar").click()
    expect(pagina.get_by_role("heading", name="Esto es lo que he encontrado")).to_be_visible(timeout=LARGO)
    pagina.wait_for_timeout(1800)
    _sin_datos_personales(pagina)
    e.acaba("1-importar")

    # 2. Copiar y verificar, con progreso y botón de cancelar
    e.empieza("2-copiar")
    pagina.get_by_role("button", name="Copiar y verificar").click()
    expect(pagina.get_by_role("heading", name="Importación terminada")).to_be_visible(timeout=LARGO)
    pagina.wait_for_timeout(1500)
    _sin_datos_personales(pagina)
    e.acaba("2-copiar")

    # 3. El parte de script: se pega la tabla que da cualquier IA y la app la casa con los clips
    _ir(pagina, "Preparar")
    expect(pagina.get_by_role("switch", name="Proxies")).to_be_visible(timeout=LARGO)
    _ir(pagina, "Partes y guion")
    expect(pagina.get_by_role("heading", level=1)).to_have_text("Partes y guion de «El último tren»")
    e.empieza("3-partes")
    pagina.wait_for_timeout(500)
    pagina.get_by_label("O pega aquí la tabla que te ha dado tu IA como texto").fill(PARTE_PEGADO)
    pagina.wait_for_timeout(700)
    pagina.get_by_role("button", name="Revisar el texto pegado").click()
    expect(pagina.get_by_role("heading", name="Esto es lo que he entendido")).to_be_visible(timeout=LARGO)
    pagina.get_by_role("heading", name="Esto es lo que he entendido").scroll_into_view_if_needed()
    pagina.wait_for_timeout(1500)
    pagina.get_by_role("button", name="Usar este parte").click()
    expect(pagina.locator("#parte-estado")).to_contain_text("Hecho", timeout=LARGO)
    pagina.wait_for_timeout(700)
    _sin_datos_personales(pagina)
    e.acaba("3-partes")

    # 4. Visionado: la nota del parte junto a cada clip, y la tuya
    _ir(pagina, "Visionado")
    expect(pagina.get_by_role("heading", level=1)).to_have_text("Visionado de «El último tren»")
    e.empieza("4-visionado")
    pagina.wait_for_timeout(900)
    pagina.get_by_label("Mi nota de C0003.MP4").select_option("buena")
    pagina.wait_for_timeout(500)
    comentario = pagina.get_by_label("Comentario de C0003.MP4")
    comentario.click()
    comentario.press_sequentially("Para el arranque", delay=60)
    comentario.press("Tab")
    pagina.wait_for_timeout(1300)
    _sin_datos_personales(pagina)
    e.acaba("4-visionado")

    video, cero = pantalla.video(time.time())
    contexto.close()
    for nombre, (inicio, fin) in e.marcas.items():
        destino = gif.video_a_gif(video, IMAGENES / f"{nombre}.gif", inicio=inicio - cero, duracion=fin - inicio)
        print(f"{destino.name}: {fin - inicio:.1f} s, {destino.stat().st_size // 1024} KB")
