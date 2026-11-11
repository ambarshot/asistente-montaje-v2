from datetime import datetime
from fractions import Fraction
from pathlib import Path

import pytest

from asistente.fichas import FichaNoValida, ficha_a_dict, ficha_de_dict, ficha_desde_ffprobe
from asistente.rutas import buscar_herramienta
from asistente.sonda import sondear

MTIME = datetime(2026, 11, 10, 12, 0, 0).timestamp()


def video(**extra):
    base = {"index": 0, "codec_type": "video", "codec_name": "h264", "width": 3840, "height": 2160,
            "r_frame_rate": "25/1", "avg_frame_rate": "25/1", "duration": "10.000000",
            "nb_frames": "250", "tags": {}}
    base.update(extra)
    return base


def audio(canales=2, codec="aac", **extra):
    base = {"index": 1, "codec_type": "audio", "codec_name": codec, "codec_tag_string": codec,
            "channels": canales, "sample_rate": "48000", "r_frame_rate": "0/0",
            "avg_frame_rate": "0/0", "duration": "10.000000"}
    base.update(extra)
    return base


def datos(*streams, formato_tags=None, formato="mov,mp4,m4a,3gp,3g2,mj2", duracion="10.000000"):
    return {"streams": list(streams),
            "format": {"format_name": formato, "duration": duracion, "tags": formato_tags or {}}}


def test_sony_25p_con_tc():
    tmcd = {"index": 2, "codec_type": "data", "codec_tag_string": "tmcd",
            "tags": {"timecode": "10:20:30:12"}}
    f = ficha_desde_ffprobe(
        datos(video(), audio(), tmcd, formato_tags={"creation_time": "2026-11-10T09:15:00.000000Z"}),
        Path("D:/Rodaje/PRIVATE/M4ROOT/CLIP/C0001.MP4"), MTIME)
    assert f.tipo == "video"
    assert f.fps == Fraction(25)
    assert f.fotogramas == 250
    assert (f.ancho, f.alto, f.rotacion) == (3840, 2160, 0)
    assert f.tc_inicio == "10:20:30:12"
    assert (f.canales_audio, f.frecuencia_audio) == (2, 48000)
    assert f.duracion == Fraction(10)
    assert f.vfr is False
    assert f.camara == "Rodaje"  # sin marca: carpeta, saltando PRIVATE/M4ROOT/CLIP
    assert f.fecha == datetime.fromisoformat("2026-11-10T09:15:00+00:00").astimezone().replace(tzinfo=None)


def test_iphone_vertical_apac():
    v = video(width=1920, height=1080, r_frame_rate="30/1", avg_frame_rate="30/1", nb_frames="300",
              side_data_list=[{"side_data_type": "Display Matrix", "rotation": -90}])
    f = ficha_desde_ffprobe(
        datos(v, audio(2), audio(4, codec="apac", index=2), formato_tags={
            "com.apple.quicktime.make": "Apple", "com.apple.quicktime.model": "iPhone 17 Pro Max",
            "com.apple.quicktime.creationdate": "2026-11-10T10:12:13+0100"}),
        Path("D:/Rodaje/iPhone/IMG_0001.MOV"), MTIME)
    assert (f.ancho, f.alto, f.rotacion) == (1080, 1920, 270)
    assert f.canales_audio == 2
    assert f.camara == "Apple iPhone 17 Pro Max"
    assert f.fecha == datetime.fromisoformat("2026-11-10T10:12:13+01:00").astimezone().replace(tzinfo=None)


def test_apac_primero_se_salta():
    f = ficha_desde_ffprobe(datos(video(), audio(4, codec="apac"), audio(2, index=2)),
                            Path("D:/a/b.mov"), MTIME)
    assert f.canales_audio == 2


def test_vfr_detectado():
    v = video(r_frame_rate="30/1", avg_frame_rate="56400/1883", nb_frames="299")
    f = ficha_desde_ffprobe(datos(v, audio()), Path("D:/a/IMG_0002.MOV"), MTIME)
    assert f.vfr is True
    assert f.fps == Fraction(30)
    assert f.fotogramas == 300  # por la duración, no por nb_frames


def test_2997_no_es_vfr():
    v = video(r_frame_rate="30000/1001", avg_frame_rate="30000/1001", nb_frames="300")
    f = ficha_desde_ffprobe(datos(v, audio()), Path("D:/a/b.mov"), MTIME)
    assert f.vfr is False and f.fps == Fraction(30000, 1001)


def test_25i_no_es_vfr():
    v = video(r_frame_rate="50/1", avg_frame_rate="25/1", field_order="tt")
    f = ficha_desde_ffprobe(datos(v, audio()), Path("D:/a/00001.MTS"), MTIME)
    assert f.vfr is False
    assert f.fps == Fraction(25)


def test_mp4_solo_audio_es_audio():
    f = ficha_desde_ffprobe(datos(audio(2)), Path("D:/a/nota.mp4"), MTIME)
    assert f.tipo == "audio"
    assert f.fps is None and f.fotogramas == 0
    assert f.duracion == Fraction(10)


def test_foto():
    v = video(codec_name="mjpeg", duration="0.040000", nb_frames=None, width=4000, height=3000)
    f = ficha_desde_ffprobe(datos(v, formato="image2", duracion="0.040000"), Path("D:/a/IMG_1.JPG"), MTIME)
    assert f.tipo == "foto"


def test_caratula_no_cuenta_como_video():
    caratula = video(codec_name="mjpeg", disposition={"attached_pic": 1})
    f = ficha_desde_ffprobe(datos(audio(2, index=0), caratula), Path("D:/a/cancion.m4a"), MTIME)
    assert f.tipo == "audio"


def test_sin_fecha_usa_mtime():
    f = ficha_desde_ffprobe(datos(video(), audio()), Path("D:/a/b.mov"), MTIME)
    assert f.fecha == datetime(2026, 11, 10, 12, 0, 0)


def test_fecha_absurda_usa_mtime():
    f = ficha_desde_ffprobe(datos(video(), formato_tags={"creation_time": "1970-01-01T00:00:00Z"}),
                            Path("D:/a/b.mov"), MTIME)
    assert f.fecha == datetime(2026, 11, 10, 12, 0, 0)


def test_camara_desde_carpeta():
    f = ficha_desde_ffprobe(datos(video(), audio()), Path("D:/Boda/Cámara B/DCIM/100MSDCF/C0001.MP4"), MTIME)
    assert f.camara == "Cámara B"


def test_camara_android():
    f = ficha_desde_ffprobe(datos(video(), audio(), formato_tags={
        "com.android.manufacturer": "Google", "com.android.model": "Pixel 9"}), Path("D:/a/b.mp4"), MTIME)
    assert f.camara == "Google Pixel 9"


def test_sin_pistas_utiles():
    with pytest.raises(FichaNoValida):
        ficha_desde_ffprobe(datos({"index": 0, "codec_type": "data"}), Path("D:/a/b.bin"), MTIME)


def test_muestra_vertical_real(muestras):
    ruta = muestras / "vertical.mov"
    f = ficha_desde_ffprobe(sondear(ruta, buscar_herramienta("ffprobe")), ruta, ruta.stat().st_mtime)
    assert (f.ancho, f.alto) == (180, 320)
    assert f.canales_audio == 2
    assert f.fps == Fraction(30)


def test_muestra_2997_real(muestras):
    ruta = muestras / "n2997.mov"
    f = ficha_desde_ffprobe(sondear(ruta, buscar_herramienta("ffprobe")), ruta, ruta.stat().st_mtime)
    assert f.tc_inicio == "00:59:59;00"
    assert f.fotogramas == 60


def test_datos_de_audio_raros_no_rompen():
    f = ficha_desde_ffprobe(datos(video(), audio(sample_rate="N/A", channels="x")), Path("D:/a/b.mov"), MTIME)
    assert (f.canales_audio, f.frecuencia_audio) == (0, 0)


def test_video_sin_fps_no_es_valido():
    with pytest.raises(FichaNoValida):
        ficha_desde_ffprobe(datos(video(r_frame_rate="0/0", avg_frame_rate="0/0")), Path("D:/a/b.mov"), MTIME)


@pytest.mark.parametrize("tc", ["01:00:00", "abc", "   ", "25:00:00:00"])
def test_timecode_mal_formado_se_ignora(tc):
    f = ficha_desde_ffprobe(datos(video(tags={"timecode": tc})), Path("D:/a/b.mov"), MTIME)
    assert f.tc_inicio is None


def test_timelapse_15fps_constante():
    f = ficha_desde_ffprobe(datos(video(r_frame_rate="15/1", avg_frame_rate="15/1", nb_frames="150")),
                            Path("D:/a/b.mov"), MTIME)
    assert f.fps == Fraction(15) and f.vfr is False


@pytest.mark.parametrize("tags, esperado", [
    ({"encoded_by": "ZOOM F6", "coding_history": "A=PCM,T=Otro;"}, "ZOOM F6"),
    ({"originator": "TASCAM DR-40X"}, "TASCAM DR-40X"),
    ({"coding_history": "A=PCM,F=48000,W=24,M=mono,T=Sound Devices MixPre-6;\r\n"}, "Sound Devices MixPre-6"),
    ({"encoder": "Lavf63.1.102"}, "Grabadora"),
])
def test_camara_bwf(tags, esperado):
    f = ficha_desde_ffprobe(datos(audio(canales=1, codec="pcm_s24le"), formato_tags=tags, formato="wav"),
                            Path("D:/Rodaje/Grabadora/ZOOM0001.WAV"), MTIME)
    assert f.tipo == "audio" and f.camara == esperado


def test_bwf_no_afecta_al_video():
    f = ficha_desde_ffprobe(datos(video(), audio(), formato_tags={"encoded_by": "Lavf"}),
                            Path("D:/Rodaje/FX3/C0001.MP4"), MTIME)
    assert f.camara == "FX3"


def test_ficha_dict_ida_y_vuelta():
    f = ficha_desde_ffprobe(datos(video(r_frame_rate="30000/1001", avg_frame_rate="30000/1001", nb_frames="300",
                                        tags={"timecode": "00:59:59;00"}), audio()),
                            Path("D:/Año 2º/ñ & <b>/C0001.MP4"), MTIME)
    d = ficha_a_dict(f)
    import json
    assert ficha_de_dict(json.loads(json.dumps(d))) == f


def test_fecha_bwf_fecha_y_hora_separadas():
    f = ficha_desde_ffprobe(datos(audio(canales=1, codec="pcm_s24le"), formato="wav",
                                  formato_tags={"date": "2026-11-09", "creation_time": "18:30:05"}),
                            Path("D:/Sonido/ZOOM0001.WAV"), MTIME)
    assert f.fecha == datetime(2026, 11, 9, 18, 30, 5)
