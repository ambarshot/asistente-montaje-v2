import importlib.util
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("fuentes_gpl", RAIZ / "scripts" / "fuentes_gpl.py")
fg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fg)


def test_git_mini_clone_uno_y_varios():
    assert fg.fuentes_de('git-mini-clone "https://github.com/a/x264.git" "abc1234" .') == [
        fg.Fuente("git", "https://github.com/a/x264.git", "abc1234")]
    orden = ('git-mini-clone "https://github.com/K/OpenCL-Headers.git" "82f6" "headers" '
             'git-mini-clone "https://github.com/K/OpenCL-ICD-Loader.git" "5192" loader')
    assert [f.origen.rsplit("/", 1)[1] for f in fg.fuentes_de(orden)] == ["OpenCL-Headers.git",
                                                                       "OpenCL-ICD-Loader.git"]


def test_git_clone_y_checkout_emparejados_en_orden():
    orden = ('retry-tool sh -c "rm -rf iconv && git clone \'git://git.savannah.gnu.org/libiconv.git\' iconv" && '
             'git -C iconv checkout "b5a1735e" cd iconv && retry-tool sh -c "rm -rf gnulib && git clone '
             '--filter=blob:none \'https://github.com/coreutils/gnulib.git\' gnulib" && git -C gnulib checkout '
             '"5df606bb" && rm -rf gnulib/.git')
    assert fg.fuentes_de(orden) == [fg.Fuente("git", "git://git.savannah.gnu.org/libiconv.git", "b5a1735e"),
                                    fg.Fuente("git", "https://github.com/coreutils/gnulib.git", "5df606bb")]
    orden = 'git clone --filter=blob:none "https://github.com/M/x265.git" . && git checkout "5143a2a0"'
    assert fg.fuentes_de(orden) == [fg.Fuente("git", "https://github.com/M/x265.git", "5143a2a0")]


def test_svn_con_revision():
    orden = ("retry-tool sh -c \"rm -rf xvid && svn --non-interactive checkout --username 'anonymous' "
             "--password '' 'https://svn.xvid.org/trunk/xvidcore@2204' xvid\" && cd xvid")
    assert fg.fuentes_de(orden) == [fg.Fuente("svn", "https://svn.xvid.org/trunk/xvidcore", "2204")]


def test_orden_que_no_se_entiende_falla_claro():
    import pytest
    with pytest.raises(fg.OrdenDesconocida):
        fg.fuentes_de('curl -L "https://ejemplo.org/x.tar.gz" | tar xz')


def test_nombre_de_archivo_estable_y_sin_caracteres_raros():
    f = fg.Fuente("git", "https://github.com/M/x265.git", "5143a2a00ad0cc600831654a248b96ec7307eb4a")
    assert fg.nombre_archivo("50-x265", f) == "50-x265__x265-5143a2a00ad0.tar.gz"
    s = fg.Fuente("svn", "https://svn.code.sf.net/p/lame/svn/trunk/lame", "7113")
    assert fg.nombre_archivo("50-libmp3lame", s) == "50-libmp3lame__lame-r7113.zip"
    assert fg.nombre_archivo("47-vulkan/50-shaderc", f).startswith("47-vulkan-50-shaderc__")


def test_faltan_dice_cuales_y_comprueba_la_huella(tmp_path):
    (tmp_path / "a.tar.gz").write_bytes(b"hola")
    (tmp_path / "b.zip").write_bytes(b"cambiado")
    manifiesto = {"bibliotecas": [
        {"etapa": "50-a", "archivo": "a.tar.gz", "sha256": fg.sha256_de(tmp_path / "a.tar.gz")},
        {"etapa": "50-b", "archivo": "b.zip", "sha256": "0" * 64},
        {"etapa": "50-c", "archivo": "c.zip", "sha256": "0" * 64}]}
    assert fg.faltan(manifiesto, tmp_path) == ["50-b (b.zip)", "50-c (c.zip)"]


def test_descarga_ya_hecha_no_vuelve_a_bajar(tmp_path, monkeypatch):
    import pytest
    destino = tmp_path / "x.tar.gz"
    destino.write_bytes(b"ya estaba")
    monkeypatch.setattr(fg, "_descargar_git", lambda *a: pytest.fail("no debía descargar"))
    assert fg.guardar(fg.Fuente("git", "https://x/y.git", "abc"), destino) == destino


def test_descarga_a_medias_no_queda_como_buena(tmp_path, monkeypatch):
    import pytest
    destino = tmp_path / "x.tar.gz"

    def corta(fuente, tmp):
        tmp.write_bytes(b"medio")
        raise OSError("se cortó")
    monkeypatch.setattr(fg, "_descargar_git", corta)
    with pytest.raises(OSError):
        fg.guardar(fg.Fuente("git", "https://x/y.git", "abc"), destino)
    assert not destino.exists() and not list(tmp_path.glob("*.tmp"))


def test_manifiesto_del_repositorio_coherente():
    """Lo que se reparte: cada biblioteca con su origen, versión, archivo y huella."""
    datos = json.loads((RAIZ / "empaquetado" / "fuentes-gpl.json").read_text(encoding="utf-8"))
    libs = datos["bibliotecas"]
    assert len(libs) > 50 and {"50-x264", "50-x265"} <= {b["etapa"] for b in libs}
    for b in libs:
        assert b["origen"] and b["version"] and b["archivo"] and len(b["sha256"]) == 64, b
    assert len({b["archivo"] for b in libs}) == len(libs)


def test_version_por_etiqueta_nombre_completo_y_se_archiva_lo_bajado(tmp_path, monkeypatch):
    f = fg.Fuente("git", "https://github.com/openssl/openssl.git", "openssl-3.6.5")
    assert fg.nombre_archivo("25-openssl", f) == "25-openssl__openssl-openssl-3.6.5.tar.gz"
    ordenes = []
    monkeypatch.setattr(fg, "_git", lambda *a, cwd=None: ordenes.append(a))
    fg._descargar_git(f, tmp_path / "x.tar.gz")
    archivar = next(a for a in ordenes if a[0] == "archive")
    assert archivar[-1] == "FETCH_HEAD"       # una etiqueta bajada con --depth 1 no queda como referencia local
