---
name: empaquetado-windows
description: Cómo convertir la app Python en un instalador .exe para usuarios no técnicos de Windows — PyInstaller (onedir), Inno Setup, incluir ffmpeg/ffprobe/exiftool, descarga en el primer uso del modelo Whisper y de las DLL de CUDA, NVIDIA vs CPU, rutas con espacios y tildes, SmartScreen y antivirus. Úsala siempre que se hable de empaquetar, instalador, "que funcione en otro PC", "build", .spec, rutas de recursos (sys._MEIPASS), descargas de primer arranque o errores que solo pasan en la versión instalada.
---

# Empaquetado para Windows

> **Estado:** la v1 no llegó a tener instalador. Lo marcado **(v1)** está probado allí;
> el resto es la práctica recomendada y hay que confirmarlo con la primera build real.
> Anota lo confirmado en "Comprobado".

## Lección principal de la v1
El empaquetado se dejó para el final y nunca se hizo. En la v2 se hace una **build
mínima pronto** (en cuanto haya una pantalla y un paso funcionando) y se repite en
cada fase: los fallos de empaquetado salen antes y son baratos de arreglar.

## Decisiones recomendadas
- **PyInstaller en modo carpeta (`onedir`), no `onefile`:** arranca más rápido, no se
  descomprime en temporales cada vez y da menos falsos positivos de antivirus.
  Sin UPX (también dispara antivirus).
- **Inno Setup** para el instalador: instalación por usuario en
  `%LOCALAPPDATA%\Programs\<App>` (`PrivilegesRequired=lowest`), sin pedir
  administrador. Acceso directo en el menú Inicio y desinstalador.
- Un archivo `.spec` en el repositorio; la build se lanza con un script
  (`scripts/build.ps1`) que el usuario pueda ejecutar con un paso.

## Recursos y rutas
- Base de recursos: `sys._MEIPASS` si `sys.frozen`, si no la carpeta del código
  **(v1: `rutas.py`)**. Toda ruta pasa por una función única (`ruta_recurso()`).
- Herramientas externas en `tools/` dentro de la app: ffmpeg, ffprobe, exiftool +
  `exiftool_files/` **(v1)**. Buscar primero en `tools/`, luego en el PATH. `tools/`
  fuera de git (se descarga en el script de build y se comprueba su SHA-256).
- Licencia de ffmpeg: **decidido: build LGPL** (p. ej. BtbN `ffmpeg-n*-win64-lgpl`
  o `lgpl-shared`). Incluir su aviso de licencia en el instalador. Ver la tabla de
  codificadores abajo: la LGPL **no trae libx264 ni libx265**.

## Codificadores con ffmpeg LGPL
Comprobado sobre la build GPL de este equipo (gyan 9.0.2) y las reglas de licencia:
libx264 y libx265 son GPL, así que una build LGPL no los incluye. El resto sí.

| Uso | Codificador | ¿En LGPL? | ¿Sin NVIDIA? |
|---|---|---|---|
| Proxy | `prores_ks` (ProRes Proxy) | Sí (nativo de ffmpeg) | Sí, CPU |
| Proxy | `h264_nvenc` | Sí | No |
| Proxy | `libx264` | **No** | — |
| VFR→CFR | `hevc_nvenc` | Sí | No |
| VFR→CFR | `libx265` | **No** | — |
| Alternativas | `hevc_qsv`/`h264_qsv` (Intel), `hevc_amf`/`h264_amf` (AMD) | Sí | Solo si hay esa GPU/iGPU |
| Alternativas | `h264_mf`/`hevc_mf` (Media Foundation de Windows) | Sí | H.264 sí (Windows lo trae); HEVC depende de las "Extensiones HEVC" o de GPU |
| Alternativas | `dnxhd` (DNxHR), `prores_ks` 422 | Sí | Sí, CPU |

**Orden recomendado (se elige probando cada uno una vez y guardando el resultado):**
- **Proxies:** `h264_nvenc` → `h264_qsv` → `h264_amf` → `prores_ks` perfil Proxy
  (CPU, siempre disponible; archivos algo mayores pero ligeros para montar).
  `h264_mf` queda como opción, pero su calidad/control es pobre.
- **VFR→CFR:** `hevc_nvenc` → `hevc_qsv` → `hevc_amf` → `prores_ks` 422 HQ por CPU
  (siempre funciona, máxima compatibilidad con Premiere, pero ~25× el tamaño del
  original). En ese último caso, avisar del espacio necesario antes de empezar.
  10 bits/HDR: `hevc_qsv`/`hevc_amf` admiten `main10` en GPUs recientes; ProRes ya es
  de 10 bits.
- Un PC sin ninguna GPU (raro: casi todos los Intel llevan iGPU con Quick Sync) cae
  siempre en ProRes. Si eso resultara un problema real, la alternativa sería llevar
  un ffmpeg GPL como programa aparte, que tiene obligaciones de licencia similares
  (aviso + oferta del código fuente de ffmpeg) — decisión del usuario.
- Test obligatorio del build: `ffmpeg -encoders` del ffmpeg empaquetado debe contener
  `prores_ks`, `h264_nvenc`, `hevc_nvenc`, `h264_qsv`, `hevc_qsv`, `h264_amf`,
  `hevc_amf`.
- Módulos que se cargan dinámicamente (perfiles de cámara, plugins internos) necesitan
  lista explícita o `hiddenimports` **(v1: lista `MODULOS`)**.
- Datos de usuario: ajustes, modelos, CUDA y log en `%APPDATA%\<App>` **(v1)**. Nunca
  escribir dentro de la carpeta de instalación.
- Probar siempre con el proyecto y el material en rutas con espacios, tildes, `ñ`, `º`
  y en otra unidad (D:, disco externo, unidad de red).

## Primer uso (descargas)
Nada pesado va en el instalador. El primer arranque descarga, con progreso y opción de
cancelar:
- Modelo Whisper (ver skill `transcripcion`).
- Solo si hay NVIDIA: ruedas de PyPI `nvidia-cublas-cu12==12.8.4.1` y
  `nvidia-cudnn-cu12==9.6.0.74` (`win_amd64.whl`, SHA-256 comprobado), extraer solo
  los `.dll` de `/bin/` (`cublas64_12`, `cublasLt64_12`, `cudnn_ops64_9`,
  `cudnn_cnn64_9`, `cudnn_graph64_9`) a `%APPDATA%\<App>\cuda` y activarlos con
  `os.add_dll_directory` + PATH **(v1)**.
- Descargas reanudables (`Range`, `.parte`, código 416, SHA-256) **(v1)**.
- Sin conexión: la app funciona igual para todo lo que no necesite el modelo y lo
  explica con un mensaje claro.

## SmartScreen y firma
Sin certificado de firma, Windows muestra "Windows protegió su PC". Mientras no se
firme, el manual del usuario debe incluir: 1) pulsar "Más información", 2) "Ejecutar
de todas formas". Comprar certificado es decisión del usuario (coste anual).

## Comprobación de cada build
1. Instalar en una cuenta o máquina limpia (Windows Sandbox sirve) sin Python.
2. Arrancar, importar una tarjeta de prueba pequeña, exportar XML.
3. Probar sin NVIDIA (CPU) y, si se puede, con la RTX 3060.
4. Desinstalar y comprobar que no queda nada en la carpeta de instalación (los datos
   de `%APPDATA%` sí se conservan, y se dice en el desinstalador).
5. Anotar tamaño del instalador y de la carpeta instalada.

## Comprobado
- (vacío: rellenar tras la primera build real)
