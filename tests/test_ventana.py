"""Marco de la ventana: lo que se puede probar sin abrirla."""

import json

import pytest

pytest.importorskip("webview")
from asistente import ventana  # noqa: E402


class VentanaFalsa:
    def __init__(self):
        self.js = []

    def evaluate_js(self, codigo):
        self.js.append(codigo)


def test_soltar_varias_carpetas_las_pasa_todas():
    v = VentanaFalsa()
    rutas = ["D:\Tarjeta A", "D:\Tarjeta B", "E:\Móvil Ana"]
    ventana._al_soltar(v, {"dataTransfer": {"files": [{"pywebviewFullPath": r} for r in rutas]}})
    assert v.js == [f"window.asistente.recibirCarpetas({json.dumps(rutas)})"]


def test_soltar_una_carpeta():
    v = VentanaFalsa()
    ventana._al_soltar(v, {"dataTransfer": {"files": [{"pywebviewFullPath": "D:\Año"}]}})
    assert v.js == [f"window.asistente.recibirCarpetas({json.dumps(['D:\Año'])})"]


def test_al_cerrar_cancela_y_espera(monkeypatch):
    llamadas = []
    gestor = type("G", (), {"cancelar_todos": lambda s, espera: llamadas.append(espera) or True})()
    ventana._al_cerrar(gestor)
    assert llamadas == [5]


def test_servidor_que_no_arranca_avisa_y_no_abre_ventana(monkeypatch):
    avisos = []
    monkeypatch.setattr(ventana, "esperar_servidor", lambda *a, **k: False)
    monkeypatch.setattr(ventana, "_mensaje", lambda texto: avisos.append(texto))
    monkeypatch.setattr(ventana.threading, "Thread", lambda **k: type("H", (), {
        "start": lambda s: None, "join": lambda s, t=None: None, "is_alive": lambda s: False})())

    def no_abrir(*a, **k):
        raise AssertionError("No debe abrir la ventana")

    monkeypatch.setattr(ventana.webview, "create_window", no_abrir)
    ventana.main()
    assert len(avisos) == 1 and "no ha podido arrancar" in avisos[0]


def test_esperar_servidor_se_rinde():
    class Servidor:
        started = False

    class Hilo:
        def is_alive(self):
            return True

    assert ventana.esperar_servidor(Servidor(), Hilo(), limite=0.1) is False


def test_appusermodelid_antes_que_nada(monkeypatch):
    """1.0.1: la barra de tareas, Alt+Tab y el menú Inicio enseñan el logo y no el de Python: el
    AppUserModelID se fija lo primero, antes del servidor y de crear la ventana."""
    orden = []
    monkeypatch.setattr(ventana, "_fijar_id_de_windows", lambda: orden.append("id"))
    monkeypatch.setattr(ventana, "configurar_registro", lambda: orden.append("registro") or "x.log")
    monkeypatch.setattr(ventana, "esperar_servidor", lambda *a, **k: orden.append("servidor") or False)
    monkeypatch.setattr(ventana, "_mensaje", lambda texto: None)
    monkeypatch.setattr(ventana.threading, "Thread", lambda **k: type("H", (), {
        "start": lambda s: None, "join": lambda s, t=None: None, "is_alive": lambda s: False})())
    ventana.main()
    assert orden[0] == "id"


def test_fijar_id_de_windows_usa_el_del_instalador(monkeypatch):
    llamadas = []
    falso = type("S", (), {"SetCurrentProcessExplicitAppUserModelID": lambda self, x: llamadas.append(x) or 0})()
    monkeypatch.setattr(ventana.ctypes, "windll", type("W", (), {"shell32": falso})(), raising=False)
    ventana._fijar_id_de_windows()
    assert llamadas == ["Ambarshot.AsistenteMontaje.2"]
