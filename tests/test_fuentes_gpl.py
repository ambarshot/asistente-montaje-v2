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
    orden = ('git-mini-clone "https://github.com/K/OpenCL-Headers.git" "82f6" "headers" ;; '
             'git-mini-clone "https://github.com/K/OpenCL-ICD-Loader.git" "5192" loader')
    assert [f.origen.rsplit("/", 1)[1] for f in fg.fuentes_de(orden)] == ["OpenCL-Headers.git",
                                                                       "OpenCL-ICD-Loader.git"]


def test_git_clone_y_checkout_emparejados_en_orden():
    orden = ('retry-tool sh -c "rm -rf iconv && git clone \'git://git.savannah.gnu.org/libiconv.git\' iconv" && '
             'git -C iconv checkout "b5a1735e" ;; cd iconv && retry-tool sh -c "rm -rf gnulib && git clone '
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


def test_pasos_que_bajan_algo_mas_se_apuntan_en_su_fuente():
    orden = ('git-mini-clone "https://github.com/openssl/openssl.git" "openssl-3.6.5" . ;; '
             'git submodule update --init --recursive --depth=1')
    assert fg.fuentes_de(orden) == [fg.Fuente("git", "https://github.com/openssl/openssl.git", "openssl-3.6.5",
                                              ("submodulos",))]
    orden = ('git-mini-clone "https://gitlab.gnome.org/GNOME/glib.git" "abc" . ;; git submodule update --init '
             '--recursive --depth=1 ;; meson subprojects download proxy-libintl')
    assert fg.fuentes_de(orden)[0].extras == ("submodulos", "meson:proxy-libintl")
    orden = ('git-mini-clone "https://gitlab.gnome.org/GNOME/librsvg.git" "abc" . ;; mkdir .cargo && '
             'CARGO_HOME="$(mktemp -d)" cargo vendor --versioned-dirs > .cargo/config.toml')
    assert fg.fuentes_de(orden)[0].extras == ("cargo",)
    assert fg.fuentes_de('git-mini-clone "https://g/opus.git" "abc" . ;; ./autogen.sh')[0].extras == ("modelo-opus",)
    assert fg.fuentes_de('git-mini-clone "https://g/shaderc.git" "abc" . ;; ./utils/git-sync-deps || exit 1'
                         )[0].extras == ("git-sync-deps",)


def test_pasos_inofensivos_no_cambian_nada():
    for paso in ("autoreconf -i", "git fetch --unshallow", "git fetch --unshallow --filter=blob:none",
                 "rm -rf .git Thirdparty", "true"):
        assert fg.fuentes_de(f'git-mini-clone "https://g/x.git" "abc" . ;; {paso}')[0].extras == ()


def test_un_paso_desconocido_para_en_vez_de_callarse():
    """Si BtbN añade una descarga que no entendemos, no se puede dar el código fuente por completo."""
    import pytest
    for paso in ("git submodule foreach git pull", "curl -LO https://x/y.tar.gz", "./otro-script.sh",
                 "pip download algo"):
        with pytest.raises(fg.OrdenDesconocida):
            fg.fuentes_de(f'git-mini-clone "https://g/x.git" "abc" . ;; {paso}')


def test_rav1e_baja_sus_crates_al_compilar():
    assert fg.fuentes_de('git-mini-clone "https://github.com/xiph/rav1e.git" "abc" .',
                         etapa="50-rav1e")[0].extras == ("cargo",)


def test_con_extras_el_archivo_se_llama_completo():
    f = fg.Fuente("git", "https://github.com/sekrit-twc/zimg.git", "e5b0de6bebbcbc66732ed5afaafef6b2c7dfef87",
                  ("submodulos",))
    assert fg.nombre_archivo("50-zimg", f) == "50-zimg__zimg-e5b0de6bebbc-completo.tar.gz"


def test_crates_del_cargo_lock(tmp_path):
    (tmp_path / "Cargo.lock").write_text('''version = 3
[[package]]
name = "libc"
version = "0.2.1"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "aa"

[[package]]
name = "rsvg"
version = "2.60.0"
''', encoding="utf-8")
    assert fg.crates_de(tmp_path / "Cargo.lock") == [
        ("libc", "0.2.1", "aa", "https://static.crates.io/crates/libc/libc-0.2.1.crate")]


def test_comprobar_para_si_la_receta_ha_cambiado(tmp_path, monkeypatch):
    manifiesto = tmp_path / "m.json"
    manifiesto.write_text(json.dumps({"receta": "viejo", "bibliotecas": []}), encoding="utf-8")
    herramientas = tmp_path / "h.json"
    herramientas.write_text(json.dumps({"ffmpeg_scripts": {"commit": "nuevo"}}), encoding="utf-8")
    monkeypatch.setattr(fg, "MANIFIESTO", manifiesto)
    monkeypatch.setattr(fg, "HERRAMIENTAS", herramientas)
    assert fg.comprobar() == 1


def test_el_codigo_guardado_trae_sus_submodulos():
    """El fallo que encontró la revisión: zimg, mbedtls y libjxl sin el código de sus submódulos."""
    import tarfile
    import pytest
    carpeta = fg.CARPETA
    if not carpeta.is_dir():
        pytest.skip("sin las fuentes descargadas en este equipo")
    for etapa, dentro in (("50-zimg", "/graphengine/"), ("50-librist-40-mbedtls", "/tf-psa-crypto/"),
                          ("50-libjxl-50-libjxl", "/third_party/highway/")):
        archivo = next(carpeta.glob(f"{etapa}__*-completo.tar.gz"))
        with tarfile.open(archivo) as t:
            assert any(dentro in n and n.endswith((".c", ".h", ".cpp")) for n in t.getnames()), etapa
