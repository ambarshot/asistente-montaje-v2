# PyInstaller: app en modo carpeta (onedir), sin consola y sin UPX.
# Uso: scripts\build.ps1 (no lanzar a mano salvo para depurar).
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

RAIZ = Path(SPECPATH).parent
SRC = RAIZ / "src"

# Voz (Fase 6) y documentos: llevan datos y DLL propias (VAD de faster-whisper, plantillas de Word…).
_datos, _binarios, _ocultos = [], [], []
for paquete in ("faster_whisper", "ctranslate2", "onnxruntime", "tokenizers", "av", "docx", "openpyxl"):
    d, b, h = collect_all(paquete)
    _datos += d
    _binarios += b
    _ocultos += h

a = Analysis(
    [str(RAIZ / "empaquetado" / "lanzador.py")],
    pathex=[str(SRC)],
    datas=[(str(SRC / "asistente" / "web"), "web"), (str(RAIZ / "assets" / "logo.ico"), "assets"),
           (str(SRC / "asistente" / "plantillas_serie"), "plantillas_serie"),
           (str(SRC / "asistente" / "idiomas"), "idiomas")] + _datos,
    binaries=_binarios,
    hiddenimports=collect_submodules("uvicorn") + ["asistente.ventana", "asistente.comprobar"] + _ocultos,
    excludes=["tkinter", "pytest", "playwright", "PyInstaller", "_pytest", "IPython"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AsistenteMontaje",
    icon=str(RAIZ / "assets" / "logo.ico"),
    console=False,
    upx=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="AsistenteMontaje")
