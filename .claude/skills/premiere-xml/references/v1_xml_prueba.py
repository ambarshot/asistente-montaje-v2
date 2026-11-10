"""XML mínimo para comprobar en Premiere: marcadores de clip y de secuencia, colores, subclip y rutas con tildes."""
import shutil
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

PROYECTO = Path(r"D:\WORK\BARBER\reels_jose_v2")
SALIDA = PROYECTO / "05_PROYECTO" / "Prueba XML ñ á"
SALIDA.mkdir(exist_ok=True)
COPIA = SALIDA / "Plano de prueba ñ á.MOV"
if not COPIA.exists():
    shutil.copy2(PROYECTO / "01_VIDEO" / "IMG_4955.MOV", COPIA)
FPS, W, H = 30, 2160, 3840
A = (PROYECTO / "01_VIDEO" / "IMG_5024.MOV", 290, 1)  # ruta, fotogramas, canales
B = (COPIA, 76, 2)  # la pista estéreo; la espacial del iPhone Premiere no la ve


def url(ruta: Path) -> str:
    return "file://localhost/" + urllib.parse.quote(ruta.as_posix(), safe="/")


def sub(padre, etiqueta, texto=None, **attrs):
    e = ET.SubElement(padre, etiqueta, attrs)
    if texto is not None:
        e.text = str(texto)
    return e


def rate(padre):
    r = sub(padre, "rate")
    sub(r, "timebase", FPS)
    sub(r, "ntsc", "FALSE")


def marcador(padre, nombre, ini, fin, color=None, ppro=None):
    m = sub(padre, "marker")
    sub(m, "comment", f"Comentario de: {nombre}")
    sub(m, "name", nombre)
    sub(m, "in", ini)
    sub(m, "out", fin)
    if color:
        c = sub(m, "color")
        for k, v in zip(("red", "green", "blue", "alpha"), color):
            sub(c, k, v)
    if ppro:
        sub(m, "pproColor", ppro)


vistos = set()


def archivo(padre, id_, ruta, frames, canales):
    if id_ in vistos:
        sub(padre, "file", id=id_)
        return
    vistos.add(id_)
    f = sub(padre, "file", id=id_)
    sub(f, "name", ruta.name)
    sub(f, "pathurl", url(ruta))
    rate(f)
    sub(f, "duration", frames)
    tc = sub(f, "timecode")
    rate(tc)
    sub(tc, "string", "00:00:00:00")
    sub(tc, "frame", 0)
    sub(tc, "displayformat", "NDF")
    media = sub(f, "media")
    v = sub(sub(media, "video"), "samplecharacteristics")
    rate(v)
    sub(v, "width", W)
    sub(v, "height", H)
    sub(v, "anamorphic", "FALSE")
    sub(v, "pixelaspectratio", "square")
    sub(v, "fielddominance", "none")
    a = sub(media, "audio")
    s = sub(a, "samplecharacteristics")
    sub(s, "depth", 16)
    sub(s, "samplerate", 48000)
    sub(a, "channelcount", canales)


def item(padre, id_, nombre, frames, ini, fin, start, master, fichero, ruta, canales, tipo, enlaces=()):
    c = sub(padre, "clipitem", id=id_)
    sub(c, "masterclipid", master)
    sub(c, "name", nombre)
    sub(c, "enabled", "TRUE")
    sub(c, "duration", frames)
    rate(c)
    sub(c, "start", start)
    sub(c, "end", start + fin - ini)
    sub(c, "in", ini)
    sub(c, "out", fin)
    archivo(c, fichero, ruta, frames, canales)
    if tipo == "audio":
        t = sub(c, "sourcetrack")
        sub(t, "mediatype", "audio")
        sub(t, "trackindex", 1)
    for otro, medio in enlaces:
        l = sub(c, "link")
        sub(l, "linkclipref", otro)
        sub(l, "mediatype", medio)
        sub(l, "trackindex", 1)
        sub(l, "clipindex", 1)
    return c


def clip_bin(padre, id_, nombre, datos, master, fichero, ini, fin, es_master, marcadores=()):
    ruta, frames, canales = datos
    c = sub(padre, "clip", id=id_)
    sub(c, "masterclipid", master)
    sub(c, "ismasterclip", "TRUE" if es_master else "FALSE")
    sub(c, "duration", fin - ini)
    rate(c)
    sub(c, "in", ini)
    sub(c, "out", fin)
    sub(c, "name", nombre)
    if not es_master:
        s = sub(c, "subclipinfo")
        sub(s, "startoffset", ini)
        sub(s, "endoffset", frames - fin)
    media = sub(c, "media")
    item(sub(sub(media, "video"), "track"), id_ + "-v", nombre, frames, ini, fin, 0, master, fichero, ruta, canales, "video")
    item(sub(sub(media, "audio"), "track"), id_ + "-a", nombre, frames, ini, fin, 0, master, fichero, ruta, canales, "audio")
    for m in marcadores:
        marcador(c, *m)
    return c


ROJO = 4281740498  # el rojo con que Premiere parece escribir sus marcadores (ABGR de D22C36)
raiz = ET.Element("xmeml", version="4")
hijos = sub(sub(raiz, "bin"), "children")
raiz[0].insert(0, ET.Element("name"))
raiz[0][0].text = "PRUEBA ASISTENTE"
clip_bin(hijos, "master-a", "A IMG_5024 clip", A, "master-a", "file-a", 0, A[1], True, [
    ("CLIP 1 sin color", 30, 45),
    ("CLIP 2 color FCP rojo", 60, 75, (255, 0, 0, 255)),
    ("CLIP 3 pproColor rojo", 90, 105, None, ROJO)])
clip_bin(hijos, "sub-a", "B SUBCLIP del segundo 2 al 5", A, "master-a", "file-a", 60, 150, False)
clip_bin(hijos, "master-b", "C clip con tildes ñ á", B, "master-b", "file-b", 0, B[1], True)

s = sub(hijos, "sequence", id="seq-1")
sub(s, "name", "D SECUENCIA vertical 30p")
total = A[1] + B[1]
sub(s, "duration", total)
rate(s)
tc = sub(s, "timecode")
rate(tc)
sub(tc, "string", "00:00:00:00")
sub(tc, "frame", 0)
sub(tc, "displayformat", "NDF")
media = sub(s, "media")
v = sub(media, "video")
fmt = sub(sub(v, "format"), "samplecharacteristics")
rate(fmt)
sub(fmt, "width", W)
sub(fmt, "height", H)
sub(fmt, "anamorphic", "FALSE")
sub(fmt, "pixelaspectratio", "square")
sub(fmt, "fielddominance", "none")
pista_v = sub(v, "track")
a_ = sub(media, "audio")
sc = sub(sub(a_, "format"), "samplecharacteristics")
sub(sc, "depth", 16)
sub(sc, "samplerate", 48000)
pista_a = sub(a_, "track")
c = item(pista_v, "seq-v1", "A IMG_5024 clip", A[1], 0, A[1], 0, "master-a", "file-a", A[0], A[2], "video",
         [("seq-a1", "audio")])
marcador(c, "EN CLIP DE SECUENCIA", 15, 30)
item(pista_a, "seq-a1", "A IMG_5024 clip", A[1], 0, A[1], 0, "master-a", "file-a", A[0], A[2], "audio",
     [("seq-v1", "video")])
item(pista_v, "seq-v2", "C clip con tildes ñ á", B[1], 0, B[1], A[1], "master-b", "file-b", B[0], B[2], "video",
     [("seq-a2", "audio")])
item(pista_a, "seq-a2", "C clip con tildes ñ á", B[1], 0, B[1], A[1], "master-b", "file-b", B[0], B[2], "audio",
     [("seq-v2", "video")])
marcador(s, "SECUENCIA 1 sin color", 30, 60)
marcador(s, "SECUENCIA 2 color FCP rojo", 90, 120, (255, 0, 0, 255))
marcador(s, "SECUENCIA 3 pproColor rojo", 150, 180, None, ROJO)

ET.indent(raiz)
destino = SALIDA / "prueba_premiere.xml"
destino.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n' + ET.tostring(raiz, encoding="unicode"),
                   encoding="utf-8", newline="\n")
ET.parse(destino)
print(destino, destino.stat().st_size)
print(url(COPIA))
sys.stdout.flush()
