# Copia segura y verificación

Diseño que funcionó en la v1 (`app/core/ingesta.py`):

1. **Leer el original una sola vez** ("rb", bloques de 8 MB) y escribir a la vez en
   todos los destinos (proyecto + copia de seguridad) como `nombre.parte`.
2. Al terminar cada destino: `flush` + `os.fsync`, `os.utime` con las fechas del
   original, y `os.replace(.parte → final)`.
3. **Verificar releyendo** cada copia desde disco y comparando huella **xxh64**
   (xxhash; md5 opcional para quien lo pida). Calcular la huella del original durante
   la lectura única.
4. Reanudar: si el destino ya existe con mismo tamaño, se verifica por huella y se
   marca "ya copiado" en vez de copiar otra vez.
5. Espacio: exigir margen del 2 %, sumando por unidad de destino (dos destinos en la
   misma unidad suman).
6. Mismo disco físico: D: y E: pueden ser particiones del mismo disco. Detectarlo con
   `IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS` y avisar (la copia de seguridad no protege).
7. Errores por archivo (lectura / escritura / verificación) al informe y seguir. Solo
   `ENOSPC` o cancelar abortan. Al cancelar, borrar los `.parte` propios.
8. Organización: copiar directo a la carpeta final (sin `00_INGESTA` intermedia);
   subcarpetas por cámara/día solo si hay más de una cámara o más de un día. Tener
   "deshacer" que devuelva a `SIN_ORGANIZAR`.
9. Informe final en HTML y CSV. Datos internos en `_asistente/` dentro del proyecto
   (oculta con `SetFileAttributesW`); ajustes, modelos y log en
   `%APPDATA%\<NombreApp>`.

## Test obligatorio
`huella_carpeta(origen)` (tamaño + mtime_ns + md5 de cada archivo) antes y después de
cada operación: debe ser idéntica. Así se demuestra que el original no se toca.
