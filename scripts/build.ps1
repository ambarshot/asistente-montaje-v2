# Construye el instalador de Asistente de montaje en un paso.
# Uso (desde la carpeta del proyecto):  powershell -ExecutionPolicy Bypass -File scripts\build.ps1
# Resultado: dist\instalador\AsistenteMontaje-<versión>-instalador.exe
#            dist\instalador\codigo-fuente-ffmpeg\ (obligatorio repartirlo con la GPL)

param([switch]$SinInternet)

$ErrorActionPreference = "Stop"
$Raiz = Split-Path -Parent $PSScriptRoot
Set-Location $Raiz

# Todo dentro del proyecto: nada de cachés en el sistema.
$env:UV_CACHE_DIR = Join-Path $Raiz ".herramientas\uv-cache"
$env:PYINSTALLER_CONFIG_DIR = Join-Path $Raiz ".herramientas\pyinstaller"
$Python = Join-Path $Raiz ".venv\Scripts\python.exe"
$Version = (& $Python -c "import sys; sys.path.insert(0, 'src'); import asistente; print(asistente.__version__)").Trim()

function Paso($texto) { Write-Host ""; Write-Host "== $texto" }
function Comprobar($codigo, $texto) { if ($codigo -ne 0) { throw "Ha fallado: $texto (código $codigo)" } }

Paso "1/7 Tests"
& $Python -m pytest -q -p no:cacheprovider
Comprobar $LASTEXITCODE "los tests"

Paso "2/7 Herramientas (ffmpeg GPL, Inno Setup)"
if ($SinInternet) {
    & $Python scripts\preparar_herramientas.py --sin-internet
} else {
    & $Python scripts\preparar_herramientas.py
}
Comprobar $LASTEXITCODE "preparar herramientas"

Paso "3/7 Avisos de licencia"
& $Python scripts\licencias.py
Comprobar $LASTEXITCODE "licencias"

Paso "4/7 PyInstaller (versión $Version)"
& $Python -m PyInstaller --noconfirm --clean --log-level WARN --distpath dist --workpath build empaquetado\asistente.spec
Comprobar $LASTEXITCODE "PyInstaller"
$App = Join-Path $Raiz "dist\AsistenteMontaje"
Copy-Item -Recurse -Force tools (Join-Path $App "tools")
Copy-Item -Recurse -Force licencias (Join-Path $App "licencias")

Paso "5/7 Comprobación de la app empaquetada (sin ventana)"
$Informe = Join-Path $Raiz "build\comprobacion.json"
Remove-Item $Informe -ErrorAction SilentlyContinue
$env:ASISTENTE_DATOS = Join-Path $Raiz "build\datos-comprobacion"
$p = Start-Process -FilePath (Join-Path $App "AsistenteMontaje.exe") -ArgumentList "--comprobar", "`"$Informe`"" -Wait -PassThru -WindowStyle Hidden
Remove-Item Env:\ASISTENTE_DATOS
Get-Content $Informe -Encoding UTF8
Comprobar $p.ExitCode "la comprobación del .exe"

Paso "6/7 Instalador (Inno Setup)"
& (Join-Path $Raiz ".herramientas\innosetup\ISCC.exe") /Q "/DAppVersion=$Version" empaquetado\instalador.iss
Comprobar $LASTEXITCODE "Inno Setup"

Paso "7/7 Código fuente de ffmpeg junto al instalador"
$Fuentes = Join-Path $Raiz "dist\instalador\codigo-fuente-ffmpeg"
New-Item -ItemType Directory -Force $Fuentes | Out-Null
$datos = Get-Content empaquetado\herramientas.json -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($clave in "ffmpeg_fuente", "ffmpeg_scripts") {
    Copy-Item -Force (Join-Path ".herramientas\descargas" $datos.$clave.archivo) $Fuentes
}
Copy-Item -Force licencias\ffmpeg-AVISO.txt $Fuentes
& $Python scripts\fuentes_gpl.py comprobar
Comprobar $LASTEXITCODE "el código fuente de las bibliotecas de ffmpeg (GPL)"
$Bibliotecas = Join-Path $Fuentes "bibliotecas"
New-Item -ItemType Directory -Force $Bibliotecas | Out-Null
$lista = Get-Content empaquetado\fuentes-gpl.json -Raw -Encoding UTF8 | ConvertFrom-Json
$nombres = @($lista.bibliotecas | ForEach-Object { $_.archivo }) + "lista.json"
Get-ChildItem $Bibliotecas -File | Where-Object { $nombres -notcontains $_.Name } | Remove-Item -Force
foreach ($b in $lista.bibliotecas) {
    $origen = Get-Item (Join-Path ".herramientas\fuentes-gpl" $b.archivo)
    $destino = Join-Path $Bibliotecas $b.archivo
    # Una copia cortada a medias tiene otro tamaño: se repite.
    if (-not (Test-Path $destino) -or (Get-Item $destino).Length -ne $origen.Length) {
        Copy-Item -Force $origen.FullName $destino
    }
}
Copy-Item -Force empaquetado\fuentes-gpl.json (Join-Path $Bibliotecas "lista.json")
Copy-Item -Force docs\Guia-de-instalacion.md (Join-Path $Raiz "dist\instalador\Cómo instalar y usar.txt")
Copy-Item -Force docs\Installation-guide.md (Join-Path $Raiz "dist\instalador\Installation guide.txt")

$Instalador = Join-Path $Raiz "dist\instalador\AsistenteMontaje-$Version-instalador.exe"
$mb = [math]::Round((Get-Item $Instalador).Length / 1MB, 1)
Write-Host ""
Write-Host "Listo: $Instalador ($mb MB)"
