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


def test_ninguna_licencia_sin_nombre():
    assert "ver el paquete" not in licencias.texto_terceros()


def test_lgpl_para_las_bibliotecas_de_pyav():
    assert "LGPL-3.0.txt" in licencias.texto_terceros()
    assert "GNU LESSER GENERAL PUBLIC LICENSE" in (RAIZ / "licencias" / "LGPL-3.0.txt").read_text(encoding="utf-8")


def test_texto_de_licencia_de_cada_paquete(tmp_path):
    licencias.copiar_textos(tmp_path)
    for dist in licencias.paquetes_incluidos():
        carpeta = tmp_path / dist.metadata["Name"]
        assert carpeta.is_dir() and any(carpeta.iterdir()), dist.metadata["Name"]


def test_terceros_txt_al_dia():
    """licencias/terceros.txt es lo que va en el instalador: tiene que coincidir con lo que se genera."""
    assert (RAIZ / "licencias" / "terceros.txt").read_text(encoding="utf-8") == licencias.texto_terceros()
