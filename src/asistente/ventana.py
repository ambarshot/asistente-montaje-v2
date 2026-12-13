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
from asistente.idiomas import t
from asistente.registro import configurar_registro
from asistente.rutas import ID_BARRA_DE_TAREAS, carpeta_datos, icono_app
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

    def elegir_tabla(self):
        tipos = (f'{t("ventana.filtro-tabla")} (*.xlsx;*.csv)', f'{t("ventana.filtro-todo")} (*.*)')
        elegida = self._ventana.create_file_dialog(webview.FileDialog.OPEN, file_types=tipos)
        return elegida[0] if elegida else None

    def elegir_cancion(self):
        tipos = (f'{t("ventana.filtro-audio")} (*.wav;*.mp3;*.aif;*.aiff;*.flac;*.m4a)',
                 f'{t("ventana.filtro-todo")} (*.*)')
        elegida = self._ventana.create_file_dialog(webview.FileDialog.OPEN, file_types=tipos)
        return elegida[0] if elegida else None


def _al_soltar(ventana, evento) -> None:
    archivos = (evento.get("dataTransfer") or {}).get("files") or []
    rutas = [a.get("pywebviewFullPath") for a in archivos if a.get("pywebviewFullPath")]
    registro.info("Soltados %d elementos, %d con ruta", len(archivos), len(rutas))
    if rutas:
        ventana.evaluate_js(f"window.asistente.recibirCarpetas({json.dumps(rutas)})")
    else:
        ventana.evaluate_js("window.asistente.soltadoSinRuta()")


def _al_cerrar(gestor) -> None:
    """Cerrar con una copia en marcha: se cancela y se espera a que borre sus «.parte».
    La importación queda «cancelada» y se puede continuar al volver a abrir el proyecto."""
    if not gestor.cancelar_todos(espera=5):
        registro.warning("Algún trabajo no ha terminado de limpiar al cerrar")


def _preparar_soltar(ventana) -> None:
    ventana.set_title(t("web.html.asistente-de-montaje"))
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


def _fijar_id_de_windows() -> None:
    """El AppUserModelID de la app (el mismo que ponen los accesos directos del instalador): así la barra de
    tareas, Alt+Tab y el menú Inicio la agrupan con su logo y no con el icono de Python."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ID_BARRA_DE_TAREAS)
    except (AttributeError, OSError):
        pass


def main() -> None:
    _fijar_id_de_windows()        # lo primero: antes de que exista ninguna ventana
    ruta_log = configurar_registro()
    registro.info("Arranca %s %s (registro en %s)", NOMBRE_APP, __version__, ruta_log)

    clave = secrets.token_urlsafe(32)
    puerto = puerto_libre()
    gestor = GestorTrabajos()
    servidor = uvicorn.Server(config_servidor(crear_app(clave, gestor), puerto))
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
        t("web.html.asistente-de-montaje"), f"http://127.0.0.1:{puerto}/", js_api=api,
        width=1200, height=800, min_size=(900, 600), background_color=FONDO,
    )
    api._ventana = ventana
    ventana.events.loaded += lambda: _preparar_soltar(ventana)
    ventana.events.closing += lambda: _al_cerrar(gestor)
    try:
        icono = icono_app()
        webview.start(gui="edgechromium", private_mode=True, icon=str(icono) if icono.is_file() else None,
                      storage_path=str(carpeta_datos() / "webview"))
    except Exception as error:
        registro.exception("No se ha podido abrir la ventana")
        _aviso_sin_webview2(error)
    finally:
        servidor.should_exit = True
        hilo.join(5)
        registro.info("La app se ha cerrado")
