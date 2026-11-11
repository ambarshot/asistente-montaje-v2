# PyInstaller: app en modo carpeta (onedir), sin consola y sin UPX.
# Uso: scripts\build.ps1 (no lanzar a mano salvo para depurar).
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

RAIZ = Path(SPECPATH).parent
SRC = RAIZ / "src"

a = Analysis(
    [str(RAIZ / "empaquetado" / "lanzador.py")],
    pathex=[str(SRC)],
    datas=[(str(SRC / "asistente" / "web"), "web"),
           (str(SRC / "asistente" / "plantillas_serie"), "plantillas_serie")],
    hiddenimports=collect_submodules("uvicorn") + ["asistente.ventana", "asistente.comprobar"],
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
    console=False,
    upx=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="AsistenteMontaje")
