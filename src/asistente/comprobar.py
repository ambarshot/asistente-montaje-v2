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
        interfaz_ok = "Trae el material" in _pedir(f"{base}/") and "function" in _pedir(f"{base}/web/app.js")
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
    }
    resultado["ok"] = bool(servidor_ok and interfaz_ok and resultado["ffmpeg"] and resultado["ffprobe"])
    Path(destino).write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    return resultado["ok"]
