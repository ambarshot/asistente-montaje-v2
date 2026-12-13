"""Comprobación de arranque sin ventana: `AsistenteMontaje.exe --comprobar salida.json`.

Sirve para probar la versión instalada de forma automática: arranca el servidor,
pide la pantalla y la API, mira ffmpeg/ffprobe y escribe el resultado.
"""

import json
import secrets
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn

from asistente import __version__, acerca
from asistente.servidor import config_servidor, crear_app, puerto_libre
from asistente.trabajos import GestorTrabajos


def _pedir(url: str, clave: str | None = None) -> str:
    peticion = urllib.request.Request(url, headers={"X-Clave": clave} if clave else {})
    with urllib.request.urlopen(peticion, timeout=5) as respuesta:
        return respuesta.read().decode("utf-8")


def _sonido_ok() -> bool:
    """numpy está dentro y encaja dos sonidos de prueba (el segundo empieza 1,5 s después)."""
    try:
        import numpy as np

        from asistente.sincronia import encajar
        from asistente.sonido import HZ, huella
        ruido = (np.random.default_rng(7).standard_normal(HZ * 20) * 3000).astype(np.int16)
        e = encajar(huella(ruido), huella(ruido[int(HZ * 1.5):int(HZ * 12)]))
        return e.estado == "seguro" and abs(e.desfase - 1.5) < 0.05
    except Exception:
        return False


def _voz_ok() -> bool:
    """faster-whisper y ctranslate2 están dentro y se pueden cargar (el modelo se descarga aparte)."""
    try:
        import ctranslate2  # noqa: F401
        import faster_whisper  # noqa: F401
        from faster_whisper.vad import get_vad_model
        get_vad_model()                    # carga el filtro de voz: prueba que onnxruntime va dentro
        from docx import Document
        Document()
        return True
    except Exception:
        return False


def comprobar(destino: Path) -> bool:
    clave = secrets.token_urlsafe(16)
    puerto = puerto_libre()
    servidor = uvicorn.Server(config_servidor(crear_app(clave, GestorTrabajos()), puerto))
    hilo = threading.Thread(target=servidor.run, daemon=True)
    hilo.start()
    limite = time.monotonic() + 15
    while not servidor.started and time.monotonic() < limite and hilo.is_alive():
        time.sleep(0.05)

    base = f"http://127.0.0.1:{puerto}"
    try:
        servidor_ok = json.loads(_pedir(f"{base}/api/salud", clave)).get("version") == __version__
    except Exception:
        servidor_ok = False
    try:
        catalogo = json.loads(_pedir(f"{base}/api/textos", clave))
        interfaz_ok = (
            "catalogo-idioma" in _pedir(f"{base}/")
            and bool(catalogo["textos"].get("web.html.trae-el-material"))
            and "function t(" in _pedir(f"{base}/web/i18n.js")
            and "function" in _pedir(f"{base}/web/app.js")
        )
    except Exception:
        interfaz_ok = False
    servidor.should_exit = True
    hilo.join(5)

    resultado = {
        "version": __version__,
        "ffmpeg": acerca.version_herramienta("ffmpeg"),
        "ffprobe": acerca.version_herramienta("ffprobe"),
        "servidor_ok": servidor_ok,
        "interfaz_ok": interfaz_ok,
        "sonido_ok": _sonido_ok(),
        "voz_ok": _voz_ok(),
    }
    resultado["ok"] = bool(servidor_ok and interfaz_ok and resultado["sonido_ok"] and resultado["voz_ok"] and resultado["ffmpeg"] and resultado["ffprobe"])
    Path(destino).write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    return resultado["ok"]
