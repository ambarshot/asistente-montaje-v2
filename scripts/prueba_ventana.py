import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
"""Prueba manual de la ventana real (uso: .venv\Scripts\python scripts\prueba_ventana.py).
Simula lo que hace Python al soltar una carpeta y lee el resultado en la página.
No prueba el arrastre del sistema: eso se comprueba a mano."""
import sys
import threading
import os
import tempfile
import time
from pathlib import Path

from asistente import ventana as v

BASE = Path(tempfile.mkdtemp(prefix="prueba_ventana_"))
SALIDA = BASE / "resultado_ventana.txt"
os.environ["ASISTENTE_DATOS"] = str(BASE / "datos")
CARPETA = BASE / "Tarjeta Año 2º"
CARPETA.mkdir(exist_ok=True)
(CARPETA / "C0001.MP4").write_bytes(b"x" * 10)

original = v._preparar_soltar


def texto(ventana, id_):
    return ventana.evaluate_js(f"document.getElementById('{id_}').textContent")


def preparar(ventana):
    original(ventana)

    def probar():
        lineas = [f"titulo={ventana.evaluate_js('document.title')}"]
        lineas.append(f"pywebview_api={ventana.evaluate_js('typeof window.pywebview.api.elegir_carpeta')}")
        v._al_soltar(ventana, {"dataTransfer": {"files": [{"name": CARPETA.name, "pywebviewFullPath": str(CARPETA)}]}})
        time.sleep(1.5)
        lineas.append(f"elegida={texto(ventana, 'elegida-nombre')}")
        ventana.evaluate_js("document.getElementById('revisar').click()")
        time.sleep(2)
        lineas.append(f"total={texto(ventana, 'total-archivos')}")
        v._al_soltar(ventana, {"dataTransfer": {"files": [{"name": "x"}]}})
        time.sleep(0.5)
        lineas.append(f"sin_ruta={texto(ventana, 'aviso-texto')}")
        SALIDA.write_text("\n".join(lineas), encoding="utf-8")
        ventana.destroy()

    threading.Thread(target=probar, daemon=True).start()


v._preparar_soltar = preparar
v.main()
print(SALIDA.read_text(encoding="utf-8"))
sys.exit(0)
