"""Pantallas «Partes y guion» y «Visionado» (Fase 8), con el Edge del sistema y todo con teclado."""

import re

import pytest

from test_interfaz import navegador, url  # noqa: F401  (fixtures compartidas)
from test_interfaz_preparar import ir_a_preparar, pagina, proyecto, sin_grafica  # noqa: F401

pytestmark = pytest.mark.interfaz
sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect


def _ir(pagina, nombre):
    boton = pagina.locator(".vista:not([hidden])").get_by_role("button", name=nombre, exact=True)
    boton.focus()
    pagina.keyboard.press("Enter")


def test_partes_revisar_y_usar_con_teclado(pagina, url, proyecto, tmp_path):  # noqa: F811
    ir_a_preparar(pagina, url)
    _ir(pagina, "Partes y guion")
    titulo = pagina.get_by_role("heading", level=1)
    expect(titulo).to_have_text("Partes y guion de «El último tren»")
    expect(titulo).to_be_focused()

    # El prompt se copia (o queda seleccionado para Ctrl+C si el portapapeles no deja)
    pagina.get_by_role("button", name="Copiar prompt para tu IA").focus()
    pagina.keyboard.press("Enter")
    expect(pagina.locator("#partes-copiado")).to_contain_text("C")
    expect(pagina.locator("#partes-prompt")).to_have_value(re.compile("dudoso"))

    # Una tabla de otro rodaje: se explica y no se deja usar
    mala = tmp_path / "otro.csv"
    mala.write_text("escena;plano;toma;clip;valoracion\n1;1;1;C9999;buena\n", encoding="utf-8")
    campo = pagina.get_by_label("Tabla del parte (Excel o CSV)")
    campo.fill(str(mala))
    campo.press("Enter")
    expect(pagina.get_by_role("heading", name="Esto es lo que he entendido")).to_be_focused()
    expect(pagina.locator("#parte-avisos")).to_contain_text("Ninguna fila del parte corresponde")
    expect(pagina.get_by_role("button", name="Usar este parte")).to_be_hidden()

    # Texto pegado de la IA (tabla markdown): se revisa igual, con su «dudoso»
    pegado = pagina.get_by_label("O pega aquí la tabla que te ha dado tu IA como texto")
    pegado.fill("Aquí la tienes:\n| escena | plano | toma | clip | valoracion | dudoso |\n|---|---|---|---|---|---|\n"
                "| 3 | 24 | 1 | IMG_0001 | buena | ¿toma 7? |\n")
    pagina.get_by_role("button", name="Revisar el texto pegado").focus()
    pagina.keyboard.press("Enter")
    expect(pagina.get_by_role("heading", name="Esto es lo que he entendido")).to_be_focused()
    expect(pagina.locator("#parte-resumen")).to_contain_text("1 con su clip en este proyecto")
    expect(pagina.locator("#parte-filas")).to_contain_text("¿toma 7?")
    expect(campo).to_have_value(re.compile(r"Parte pegado\.csv$"))

    # La buena: el clip con su nota; «Usar este parte» con Enter
    buena = tmp_path / "parte.csv"
    buena.write_text("escena;plano;toma;clip;valoracion;notas\n3;24;1;IMG_0001;BUENA;foco ok\n"
                     "3;24;2;C9999;mala;\n", encoding="utf-8")
    campo.fill(str(buena))
    campo.press("Enter")
    expect(pagina.locator("#parte-filas")).not_to_contain_text("¿toma 7?")
    expect(pagina.locator("#parte-resumen")).to_contain_text("1 con su clip en este proyecto")
    expect(pagina.locator("#parte-filas")).to_contain_text("IMG_0001")
    usar = pagina.get_by_role("button", name="Usar este parte")
    usar.focus()
    pagina.keyboard.press("Enter")
    expect(pagina.locator("#parte-estado")).to_contain_text("Hecho: 1 clips")

    # Visionado: la nota del parte se ve; la tuya se pone con el teclado y se guarda
    _ir(pagina, "Visionado")
    expect(pagina.get_by_role("heading", level=1)).to_have_text("Visionado de «El último tren»")
    fila = pagina.get_by_role("row", name=re.compile("IMG_0001"))
    expect(fila).to_contain_text("buena — foco ok")
    nota = pagina.get_by_label("Mi nota de IMG_0001.MOV")
    nota.focus()
    nota.select_option("mala")
    expect(pagina.locator("#visionado-estado")).to_contain_text("Guardado: IMG_0001.MOV, mala")
    comentario = pagina.get_by_label("Comentario de IMG_0001.MOV")
    comentario.fill("Se mueve al final")
    comentario.press("Tab")
    expect(pagina.locator("#visionado-estado")).to_contain_text("Guardado: IMG_0001.MOV")
