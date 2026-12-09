"""Línea de tiempo neutra: bins, clips, secuencias y marcadores, en fotogramas exactos.

Los escritores (xmeml, fcpxml) solo traducen este modelo; aquí no se escribe XML.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from fractions import Fraction

from asistente.fichas import Ficha
from asistente.tiempo import fotogramas_completos

INICIO_DEL_DIA = timedelta(hours=5)  # lo grabado de madrugada cuenta como el día anterior
STRINGOUTS = ("dia", "camara")      # secuencias extra que se crean por defecto
# Bin «Secuencias», en el orden del montaje (visionado → sincronía → selección → assembly). Los editores
# ordenan por nombre: el número delante mantiene ese orden.
CARPETA_STRINGOUTS = "00_Stringouts"
CARPETA_DIA, CARPETA_CAMARA = "Por día", "Por cámara"   # sub-bins dentro de «00_Stringouts»
NOMBRE_TODO = "Todo el material"
NOMBRE_SINCRONIZADO, NOMBRE_MULTICAMARA, PREFIJO_VIDEOCLIP = "01_Sincronizado", "01_Multicámara", "01_Videoclip"
NOMBRE_SELECTS, NOMBRE_ASSEMBLY, NOMBRE_FUERA = "02_Selects", "03_Assembly", "99_Sin sincronizar"
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


@dataclass
class Marcador:
    nombre: str
    comentario: str = ""
    entrada: int = 0
    salida: int = -1            # -1 = marcador de un solo punto
    color: str | None = None    # "rojo" o "azul"; None o "verde" = el verde por defecto del editor


@dataclass
class Clip:
    id: str
    ficha: Ficha
    nombre: str
    marcadores: list[Marcador] = field(default_factory=list)
    subclip: tuple[int, int] | None = None   # (entrada, salida) en fotogramas del clip


@dataclass
class Item:
    """Un clip colocado en la secuencia. Todo en fotogramas de la secuencia."""
    clip: Clip
    inicio: int
    entrada: int
    salida: int
    marcadores: list[Marcador] = field(default_factory=list)
    audio_activo: bool | None = None   # None: lo que diga su pista; False: su audio está pero no suena


@dataclass
class Pista:
    """Una pista de la secuencia: sus clips de vídeo (con su audio debajo) o de solo audio."""
    nombre: str
    items: list[Item] = field(default_factory=list)
    audio_activo: bool = True   # False: el audio está en la secuencia pero no suena


@dataclass(frozen=True)
class Formato:
    ancho: int
    alto: int
    fps: Fraction


@dataclass
class Secuencia:
    id: str
    nombre: str
    fps: Fraction
    ancho: int
    alto: int
    items: list[Item] = field(default_factory=list)   # vídeo, con su audio enlazado si lo tiene
    marcadores: list[Marcador] = field(default_factory=list)
    carpeta: tuple[str, ...] = ()   # sub-bin dentro del bin de secuencias
    pistas: list[Pista] = field(default_factory=list)   # varias pistas (Fase 5); vacío = solo `items`

    def todas_las_pistas(self) -> list[Pista]:
        if self.pistas:
            return self.pistas
        return [Pista("", self.items)] if self.items else []

    @property
    def duracion(self) -> int:
        return max((i.inicio + i.salida - i.entrada for p in self.todas_las_pistas() for i in p.items),
                   default=0)


def canales_de(ficha: Ficha) -> list[tuple[int, int, str]]:
    """Las pistas de la secuencia que ocupa el audio de un clip: (pista del archivo, canal, tipo).
    Una pista mono → 1; estéreo → la pareja; de más de 2 canales → un mono por canal."""
    pistas = ficha.pistas_audio or ((ficha.canales_audio,) if ficha.canales_audio else ())
    canales = []
    for numero, cuantos in enumerate(pistas, start=1):
        tipo = "stereo" if cuantos == 2 else "mono"
        canales += [(numero, canal, tipo) for canal in range(1, cuantos + 1)]
    return canales


@dataclass
class Bin:
    nombre: str
    hijos: list = field(default_factory=list)   # Bin | Clip


@dataclass
class Proyecto:
    nombre: str
    bins: list[Bin] = field(default_factory=list)
    secuencias: list[Secuencia] = field(default_factory=list)
    bin_secuencias: str | None = "Secuencias"   # las secuencias de la app van a este bin (el último)


def _clave_rodaje(f: Ficha):
    return (f.fecha, f.tc_inicio or "", f.ruta.name.lower(), str(f.ruta).lower())


def dia_de_rodaje(fecha: datetime) -> date:
    """El día de rodaje empieza a las 05:00: lo grabado de madrugada cuenta para el día anterior."""
    return (fecha - INICIO_DEL_DIA).date()


def _dia_de_rodaje(f: Ficha) -> date:
    return dia_de_rodaje(f.fecha)


def _nombre_dia(numero: int, dia: date) -> str:
    return f"Día {numero} — {dia.day} {MESES[dia.month - 1]} {dia.year}"


def _formato_mayoritario(videos: list[Ficha]) -> Formato:
    cuenta = Counter((f.ancho, f.alto, f.fps) for f in videos)
    mas_repetido = max(cuenta.values())
    for f in videos:  # en empate, el del primer clip rodado
        if cuenta[(f.ancho, f.alto, f.fps)] == mas_repetido:
            return Formato(f.ancho, f.alto, f.fps)
    raise ValueError("sin vídeos")


def _bins_por_carpetas(clips: list[Clip], carpetas: dict, vacios) -> list[Bin]:
    """Bins iguales a las carpetas del proyecto en el disco (más las vacías de la plantilla)."""
    raiz = Bin("")

    def bajar(partes) -> Bin:
        actual = raiz
        for parte in partes:
            siguiente = next((h for h in actual.hijos if isinstance(h, Bin) and h.nombre.lower() == parte.lower()),
                             None)
            if siguiente is None:
                siguiente = Bin(parte)
                actual.hijos.append(siguiente)
            actual = siguiente
        return actual

    for partes in vacios:
        bajar(partes)
    for clip in clips:  # ya vienen en orden de rodaje
        bajar(tuple(carpetas.get(clip.ficha.ruta) or ()) or ("Sin carpeta",)).hijos.append(clip)

    def ordenar(b: Bin) -> None:
        subs = sorted((h for h in b.hijos if isinstance(h, Bin)), key=lambda h: h.nombre.lower())
        for s in subs:
            ordenar(s)
        b.hijos = subs + [h for h in b.hijos if not isinstance(h, Bin)]

    ordenar(raiz)
    return raiz.hijos


def nombre_relleno(nombre_bin: str) -> str:
    return f"(vacío) {nombre_bin}, puedes borrarla"


def _rellenar_vacios(bins: list[Bin], formato: Formato) -> None:
    """Premiere 27.0 borra los bins vacíos de un XML (probado 2026-11-11), pero conserva un bin con una
    secuencia dentro: cada bin vacío lleva una secuencia mínima que el montador puede borrar. Cada una
    con nombre único: Premiere junta las que se llaman igual y los demás bins se quedan vacíos."""
    numero = 0
    usados: dict[str, int] = {}

    def recorrer(lista):
        nonlocal numero
        for b in lista:
            if not b.hijos:
                numero += 1
                usados[b.nombre.lower()] = usados.get(b.nombre.lower(), 0) + 1
                repetido = usados[b.nombre.lower()]
                nombre = nombre_relleno(b.nombre if repetido == 1 else f"{b.nombre} {repetido}")
                b.hijos.append(Secuencia(f"relleno-{numero}", nombre, formato.fps, formato.ancho, formato.alto))
            recorrer([h for h in b.hijos if isinstance(h, Bin)])

    recorrer(bins)


def _secuencia_seguida(id_: str, nombre: str, clips: list[Clip], formato: Formato | None,
                       carpeta: tuple[str, ...] = ()) -> Secuencia | None:
    """Los clips de vídeo uno detrás de otro, sin huecos (los de duración 0 no entran)."""
    videos = [c for c in clips if c.ficha.tipo == "video" and c.ficha.fps]
    if not videos:
        return None
    formato = formato or _formato_mayoritario([c.ficha for c in videos])
    secuencia = Secuencia(id_, nombre, formato.fps, formato.ancho, formato.alto, carpeta=carpeta)
    inicio = 0
    for clip in videos:
        f = clip.ficha
        largo = f.fotogramas if f.fps == formato.fps else fotogramas_completos(f.duracion, formato.fps)
        if largo <= 0:
            continue
        secuencia.items.append(Item(clip, inicio, 0, largo))
        inicio += largo
    return secuencia if secuencia.items else None


def _dias(clips: list[Clip]) -> dict:
    """Clip → su día de rodaje, o None si su fecha no es de fiar (grabadora sin la fecha puesta)."""
    from asistente.fechas import fechas_dudosas
    dudosas = fechas_dudosas([c.ficha for c in clips])
    return {id(c): None if c.ficha.ruta in dudosas else _dia_de_rodaje(c.ficha) for c in clips}


def _numeros_de_dia(dia_de: dict) -> dict:
    return {d: n for n, d in enumerate(sorted({d for d in dia_de.values() if d is not None}), start=1)}


def _nombre_del_dia(numero_dia: dict, dia) -> str:
    from asistente.fechas import CARPETA_SIN_FECHA
    return CARPETA_SIN_FECHA if dia is None else _nombre_dia(numero_dia[dia], dia)


def _orden_dias(dias):
    return sorted(dias, key=lambda d: (d is None, d or date.min))


def _stringouts(clips: list[Clip], formato: Formato | None, que) -> list[Secuencia]:
    """Por día (todas las cámaras) y por cámara (todos los días), en orden de rodaje. Si solo hay un
    día o una cámara no se crean: serían iguales que «Todo el material». Los días se cuentan sin las
    fechas que no son de fiar (una grabadora sin la fecha puesta no crea un «Día 1» falso)."""
    dia_de = _dias(clips)
    numero_dia = _numeros_de_dia(dia_de)
    secuencias = []
    if "dia" in que:
        dias: dict = {}
        for clip in clips:
            dias.setdefault(dia_de[id(clip)], []).append(clip)
        candidatas = [_secuencia_seguida("", _nombre_del_dia(numero_dia, d), dias[d], formato,
                                          (CARPETA_STRINGOUTS, CARPETA_DIA))
                      for d in _orden_dias(dias)]
        candidatas = [s for s in candidatas if s]
        if len(candidatas) > 1:
            for n, s in enumerate(candidatas, start=1):
                s.id = f"secuencia-dia-{n}"
            secuencias += candidatas
    if "camara" in que:
        camaras: dict[str, list[Clip]] = {}
        for clip in clips:
            if clip.ficha.tipo == "video":
                camaras.setdefault(clip.ficha.camara, []).append(clip)
        candidatas = [_secuencia_seguida("", c, camaras[c], formato, (CARPETA_STRINGOUTS, CARPETA_CAMARA))
                      for c in sorted(camaras, key=str.lower)]
        candidatas = [s for s in candidatas if s]
        if len(candidatas) > 1:
            for n, s in enumerate(candidatas, start=1):
                s.id = f"secuencia-camara-{n}"
                dias_de_s = {dia_de[id(i.clip)] for i in s.items}
                if len(dias_de_s) > 1:
                    anterior = None
                    for item in s.items:
                        dia = dia_de[id(item.clip)]
                        if dia != anterior:
                            s.marcadores.append(Marcador(_nombre_del_dia(numero_dia, dia), entrada=item.inicio))
                            anterior = dia
            secuencias += candidatas
    return secuencias


def construir_proyecto(fichas: list[Ficha], nombre: str, formato: Formato | None = None,
                       carpetas: dict | None = None, bins_vacios=(), stringouts=STRINGOUTS) -> Proyecto:
    """`carpetas` (ruta → partes de su carpeta en el proyecto): bins como en el disco, más
    `bins_vacios` (las carpetas fijas de la plantilla). Sin `carpetas`: bins por día y cámara.
    `stringouts`: qué secuencias extra crear («dia», «camara»); vacío = solo «Todo el material»."""
    utiles = sorted((f for f in fichas if f.tipo in ("video", "audio")), key=_clave_rodaje)
    clips = [Clip(f"clip-{n}", f, f.ruta.name) for n, f in enumerate(utiles, start=1)]

    proyecto = Proyecto(nombre)
    if carpetas is not None:
        proyecto.bins = _bins_por_carpetas(clips, carpetas, bins_vacios)
    else:
        dia_de = _dias(clips)
        numero_dia = _numeros_de_dia(dia_de)
        dias: dict = {}
        for clip in clips:
            dias.setdefault(dia_de[id(clip)], {}).setdefault(clip.ficha.camara, []).append(clip)
        for dia in _orden_dias(dias):
            camaras = dias[dia]
            proyecto.bins.append(Bin(_nombre_del_dia(numero_dia, dia),
                                     [Bin(c, camaras[c]) for c in sorted(camaras, key=str.lower)]))

    videos = [c for c in clips if c.ficha.tipo == "video" and c.ficha.fps]
    if videos:
        todo = _secuencia_seguida("secuencia-1", NOMBRE_TODO, videos,
                                  formato or _formato_mayoritario([c.ficha for c in videos]),
                                  carpeta=(CARPETA_STRINGOUTS,))
        if todo:
            proyecto.secuencias.append(todo)
            proyecto.secuencias += _stringouts(clips, formato, stringouts)
    if carpetas is not None:
        s = proyecto.secuencias[0] if proyecto.secuencias else None
        _rellenar_vacios(proyecto.bins, Formato(ancho=s.ancho, alto=s.alto, fps=s.fps) if s
                         else Formato(ancho=1920, alto=1080, fps=Fraction(25)))
    return proyecto


def incidencias_de(fichas: list[Ficha]) -> list[str]:
    avisos = []
    for f in sorted(fichas, key=_clave_rodaje):
        if f.tipo != "video":
            continue
        if f.vfr:
            avisos.append(f"«{f.ruta.name}» tiene velocidad de fotogramas variable (típico de móviles): "
                          "en el editor el sonido puede desfasarse. Más adelante la app podrá convertirlo.")
        # Fallo conocido (skill premiere-xml): por XML, Premiere no aplica el giro del móvil.
        if f.rotacion in (90, 270):
            avisos.append(f"«{f.ruta.name}»: vídeo vertical de móvil; puede salir tumbado en Premiere. "
                          "Gíralo a mano.")
        elif f.rotacion == 180:
            avisos.append(f"«{f.ruta.name}»: vídeo grabado con el móvil del revés; puede salir boca abajo "
                          "en Premiere. Gíralo a mano.")
    return avisos
