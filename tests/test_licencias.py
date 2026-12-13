"""El aviso de terceros del instalador debe nombrar todo lo que el instalador lleva."""

import importlib.util
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("licencias", RAIZ / "scripts" / "licencias.py")
licencias = importlib.util.module_from_spec(spec)
spec.loader.exec_module(licencias)


def test_raices_salen_de_pyproject():
    assert set(licencias.raices_del_proyecto()) >= {
        "fastapi", "uvicorn", "pywebview", "xxhash", "numpy", "faster-whisper", "python-docx", "openpyxl"}


def test_terceros_incluye_voz_documentos_y_pyav():
    texto = licencias.texto_terceros().lower()
    for paquete in ("faster-whisper", "ctranslate2", "onnxruntime", "tokenizers", "numpy", "xxhash",
                    "python-docx", "openpyxl", "av "):
        assert paquete in texto, paquete
    assert "lgpl" in texto          # PyAV lleva dentro bibliotecas de FFmpeg con licencia LGPL
