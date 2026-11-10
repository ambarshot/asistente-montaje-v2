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


def test_soltar_varias_carpetas_lo_dice():
    v = VentanaFalsa()
    evento = {"dataTransfer": {"files": [
        {"pywebviewFullPath": "D:\Tarjeta A"}, {"pywebviewFullPath": "D:\Tarjeta B"},
        {"pywebviewFullPath": "D:\Tarjeta C"}]}}
    ventana._al_soltar(v, evento)
    assert v.js == [f"window.asistente.recibirCarpeta({json.dumps('D:\Tarjeta A')}, 2)"]


def test_soltar_una_carpeta():
    v = VentanaFalsa()
    ventana._al_soltar(v, {"dataTransfer": {"files": [{"pywebviewFullPath": "D:\Año"}]}})
    assert v.js == [f"window.asistente.recibirCarpeta({json.dumps('D:\Año')}, 0)"]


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
