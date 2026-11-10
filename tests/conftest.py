import pytest


@pytest.fixture(autouse=True)
def datos_temporales(tmp_path, monkeypatch):
    """Los datos de usuario de la app van a una carpeta temporal en cada test."""
    carpeta = tmp_path / "datos_app"
    monkeypatch.setenv("ASISTENTE_DATOS", str(carpeta))
    return carpeta
