"""Documentos de la transcripción completa (TXT y Word)."""

from asistente.documentos import FilaClip, escribir_transcripcion

FILAS = [FilaClip("C0001.MP4", "Sony FX3", "10/11/2026 21:40", "1 min 20 s",
                  [("10:00:01:05", "Hola, José."), ("10:00:04:00", "¿Empezamos?")]),
         FilaClip("C0002.MP4", "Sony FX3", "10/11/2026 21:45", "8 s")]


def test_txt_con_bom_y_formato(tmp_path):
    txt, _ = escribir_transcripcion(tmp_path, "Faro", FILAS)
    assert txt.name == "Transcripción — Faro.txt" and txt.read_bytes().startswith(b"\xef\xbb\xbf")
    texto = txt.read_text(encoding="utf-8-sig")
    assert texto.startswith("TRANSCRIPCIÓN · Faro\n2 clips, 1 con voz.")
    assert "== C0001.MP4 ==\nSony FX3 · 10/11/2026 21:40 · 1 min 20 s\n[10:00:01:05] Hola, José." in texto
    assert "== C0002.MP4 ==\nSony FX3 · 10/11/2026 21:45 · 8 s\n(sin voz)" in texto


def test_docx_se_abre_y_tiene_un_titulo_por_clip(tmp_path):
    from docx import Document
    _, docx = escribir_transcripcion(tmp_path, "Faro", FILAS)
    doc = Document(str(docx))
    titulos = [p.text for p in doc.paragraphs if p.style.name.startswith("Heading 2")]
    assert titulos == ["C0001.MP4", "C0002.MP4"]
    assert any(p.text == "[10:00:01:05] Hola, José." for p in doc.paragraphs)


def test_no_reescribe_si_no_cambia(tmp_path):
    txt, docx = escribir_transcripcion(tmp_path, "P", FILAS)
    antes = (txt.stat().st_mtime_ns, docx.stat().st_mtime_ns)
    escribir_transcripcion(tmp_path, "P", FILAS)
    assert (txt.stat().st_mtime_ns, docx.stat().st_mtime_ns) == antes
    escribir_transcripcion(tmp_path, "P", FILAS[:1])
    assert "C0002" not in txt.read_text(encoding="utf-8-sig")
    assert not list(tmp_path.rglob("*.tmp"))
