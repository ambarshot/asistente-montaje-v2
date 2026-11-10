"""Marco de la ventana (pywebview + WebView2). Solo esto sabe que hay una ventana:
toda la app vive detrás del servidor local. Si algún día hay que cambiar a Qt,
se cambia este archivo y nada más."""

import ctypes
import json
import logging
import secrets
import threading
import time

import uvicorn
import webview
from webview.dom import DOMEventHandler

from asistente import NOMBRE_APP, __version__
from asistente.registro import configurar_registro
from asistente.rutas import carpeta_datos
from asistente.servidor import config_servidor, crear_app, puerto_libre
from asistente.trabajos import GestorTrabajos

registro = logging.getLogger(__name__)
FONDO = "#02061A"  # mismo tono que --color-paper, para que no haya destello blanco


class ApiVentana:
    """Funciones que la página puede pedir a la ventana (window.pywebview.api)."""

    def __init__(self):
        self._ventana = None

    def elegir_carpeta(self):
        elegida = self._ventana.create_file_dialog(webview.FileDialog.FOLDER)
        return elegida[0] if elegida else None


def _al_soltar(ventana, evento) -> None:
    archivos = (evento.get("dataTransfer") or {}).get("files") or []
    rutas = [a.get("pywebviewFullPath") for a in archivos if a.get("pywebviewFullPath")]
    registro.info("Soltados %d elementos, %d con ruta", len(archivos), len(rutas))
    if rutas:
        # El segundo dato es cuántas se han quedado fuera, para decírselo al usuario.
        ventana.evaluate_js(f"window.asistente.recibirCarpeta({json.dumps(rutas[0])}, {len(rutas) - 1})")
    else:
        ventana.evaluate_js("window.asistente.soltadoSinRuta()")


def _preparar_soltar(ventana) -> None:
    registro.info("Ventana cargada: %s", ventana.evaluate_js("document.title"))
    documento = ventana.dom.document
    documento.events.dragover += DOMEventHandler(lambda e: None, True, False)
    documento.events.drop += DOMEventHandler(lambda e: _al_soltar(ventana, e), True, False)


def _mensaje(texto: str) -> None:
    """Aviso de Windows, para cuando la ventana de la app no puede abrirse."""
    ctypes.windll.user32.MessageBoxW(None, texto, NOMBRE_APP, 0x10)


def _aviso_sin_webview2(error: Exception) -> None:
    _mensaje(
        "La app necesita Microsoft Edge WebView2, que no está en este equipo.\n\n"
        "Instálalo desde https://go.microsoft.com/fwlink/p/?LinkId=2124703 y vuelve a abrir la app.\n\n"
        f"Detalle: {error}"
    )


def esperar_servidor(servidor, hilo, limite: float = 15) -> bool:
    fin = time.monotonic() + limite
    while not servidor.started and time.monotonic() < fin and hilo.is_alive():
        time.sleep(0.05)
    return bool(servidor.started)


def main() -> None:
    ruta_log = configurar_registro()
    registro.info("Arranca %s %s (registro en %s)", NOMBRE_APP, __version__, ruta_log)

    clave = secrets.token_urlsafe(32)
    puerto = puerto_libre()
    servidor = uvicorn.Server(config_servidor(crear_app(clave, GestorTrabajos()), puerto))
    hilo = threading.Thread(target=servidor.run, daemon=True, name="servidor")
    hilo.start()
    if not esperar_servidor(servidor, hilo):
        registro.error("El servidor local no ha arrancado")
        _mensaje(
            "La app no ha podido arrancar su parte interna.\n\n"
            "Ciérrala y vuelve a abrirla. Si se repite, reinicia el equipo.\n\n"
            f"Detalle en el registro: {ruta_log}"
        )
        servidor.should_exit = True
        return

    api = ApiVentana()
    ventana = webview.create_window(
        NOMBRE_APP, f"http://127.0.0.1:{puerto}/", js_api=api,
        width=1200, height=800, min_size=(900, 600), background_color=FONDO,
    )
    api._ventana = ventana
    ventana.events.loaded += lambda: _preparar_soltar(ventana)
    try:
        webview.start(gui="edgechromium", private_mode=True,
                      storage_path=str(carpeta_datos() / "webview"))
    except Exception as error:
        registro.exception("No se ha podido abrir la ventana")
        _aviso_sin_webview2(error)
    finally:
        servidor.should_exit = True
        hilo.join(5)
        registro.info("La app se ha cerrado")
