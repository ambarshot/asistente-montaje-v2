; Instalador de Mise, antes «Asistente de montaje» (Inno Setup 6). Por usuario, sin administrador.
; Uso: scripts\build.ps1 (compila con .herramientas\innosetup\ISCC.exe)

#ifndef AppVersion
  #define AppVersion "1.1.0"
#endif
#define AppName "Mise"
#define AppExe "Mise.exe"
; Nombres de la 1.0 (se quitan al actualizar y sirven para reconocer instalaciones antiguas)
#define NombreViejo "Asistente de montaje"
#define ExeViejo "AsistenteMontaje.exe"
#define WebView2Id "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"

[Setup]
; El AppId es siempre este (nunca cambiarlo): así cada versión nueva actualiza la anterior y en
; «Aplicaciones instaladas» hay una sola entrada, con su número de versión.
AppId={{6B0F2B7E-4C1D-4E8A-9A57-3D2C0E8F1A42}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\instalador
OutputBaseFilename=Mise-{#AppVersion}-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName={#AppName} {#AppVersion}
AppPublisher=Ambarshot
; Avisa a Windows de que refresque los iconos (si no, puede seguir enseñando uno viejo en caché).
ChangesAssociations=yes
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile=..\assets\logo.ico
CloseApplications=yes

[Languages]
; Inglés primero: si Windows no está en español ni en inglés, propone inglés (como la app).
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[CustomMessages]
es.AccesoEscritorio=Crear un acceso directo en el escritorio
en.AccesoEscritorio=Create a desktop shortcut
es.AbrirApp=Abrir Mise
en.AbrirApp=Open Mise
es.Licencias=licencias
en.Licencias=licenses
es.OtraInstalacion=Hay otra instalación del programa:
en.OtraInstalacion=Another installation was found:
es.QuitarOtra=¿La desinstalo antes de seguir? Así solo te queda la versión nueva.
en.QuitarOtra=Uninstall it before continuing?
es.ConservarProyectos=Tus proyectos y tu material no se tocan.
en.ConservarProyectos=Your projects and media will be kept.
es.NoDesinstalada=No he podido desinstalar «%1». Quítala luego desde Configuración > Aplicaciones > Aplicaciones instaladas.
en.NoDesinstalada=Could not uninstall “%1”. You can remove it later in Settings > Apps > Installed apps.
es.FaltaWebView=La app necesita Microsoft Edge WebView2 y no lo encuentro en este equipo.
en.FaltaWebView=Mise needs Microsoft Edge WebView2, which was not found on this computer.
es.DescargarWebView=¿Abro la página de Microsoft para descargarlo? Instálalo y luego abre la app.
en.DescargarWebView=Open Microsoft's download page? Install WebView2 and then open the app.
es.Desinstalada=La app se ha desinstalado. Tus ajustes y el registro se conservan en
en.Desinstalada=The app was uninstalled. Your settings and log are kept in
es.ConservarDatos=por si la vuelves a instalar. Puedes borrar esa carpeta si no la necesitas.
en.ConservarDatos=in case you reinstall the app. You can delete that folder if you no longer need it.

[Tasks]
Name: "escritorio"; Description: "{cm:AccesoEscritorio}"; Flags: unchecked

[InstallDelete]
; Al actualizar, borrar las bibliotecas de la versión anterior para que no se mezclen.
Type: filesandordirs; Name: "{app}\_internal"
; De la 1.0 (con otro nombre): el .exe viejo y sus accesos directos.
Type: files; Name: "{app}\{#ExeViejo}"
Type: files; Name: "{autoprograms}\{#NombreViejo}.lnk"
Type: files; Name: "{autoprograms}\{#NombreViejo} - *.lnk"
Type: files; Name: "{autodesktop}\{#NombreViejo}.lnk"

[Files]
Source: "..\dist\Mise\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "Ambarshot.AsistenteMontaje.2"
Name: "{autoprograms}\{#AppName} - {cm:Licencias}"; Filename: "{app}\licencias"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: escritorio; AppUserModelID: "Ambarshot.AsistenteMontaje.2"

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:AbrirApp}"; Flags: nowait postinstall skipifsilent

[Code]
const
  MiClave = '{6B0F2B7E-4C1D-4E8A-9A57-3D2C0E8F1A42}_is1';
  Desinstalar = 'Software\Microsoft\Windows\CurrentVersion\Uninstall';

// «"C:\...\unins000.exe" /SILENT» → programa y parámetros por separado.
procedure Partir(Linea: String; var Programa, Parametros: String);
var
  Fin: Integer;
begin
  Linea := Trim(Linea);
  if Copy(Linea, 1, 1) = '"' then
  begin
    Delete(Linea, 1, 1);
    Fin := Pos('"', Linea);
    Programa := Copy(Linea, 1, Fin - 1);
    Parametros := Trim(Copy(Linea, Fin + 1, Length(Linea)));
  end else
  begin
    Fin := Pos(' ', Linea);
    if Fin = 0 then begin Programa := Linea; Parametros := ''; end
    else begin Programa := Copy(Linea, 1, Fin - 1); Parametros := Trim(Copy(Linea, Fin + 1, Length(Linea))); end;
  end;
end;

function EsDeEstaApp(Nombre: String): Boolean;
begin
  Nombre := Lowercase(Nombre);
  Result := (Pos('asistente de montaje', Nombre) = 1) or (Pos('asistentemontaje', Nombre) = 1)
    or (Pos('mise ', Nombre + ' ') = 1);
end;

// Una instalación antigua con otro AppId (de antes de fijarlo, o hecha a mano): se ofrece quitarla.
// Su desinstalador solo borra la carpeta del programa: los proyectos y el material no se tocan nunca.
procedure OtrasInstalaciones(Raiz: Integer; NombreRaiz: String);
var
  Claves: TArrayOfString;
  I, Codigo: Integer;
  Clave, Nombre, Version, Carpeta, Quitar, Programa, Parametros: String;
begin
  if not RegGetSubkeyNames(Raiz, Desinstalar, Claves) then
    exit;
  for I := 0 to GetArrayLength(Claves) - 1 do
  begin
    Clave := Desinstalar + '\' + Claves[I];
    if (CompareText(Claves[I], MiClave) = 0) or not RegQueryStringValue(Raiz, Clave, 'DisplayName', Nombre) then
      continue;
    if not EsDeEstaApp(Nombre) or not RegQueryStringValue(Raiz, Clave, 'UninstallString', Quitar) then
      continue;
    RegQueryStringValue(Raiz, Clave, 'DisplayVersion', Version);
    RegQueryStringValue(Raiz, Clave, 'InstallLocation', Carpeta);
    // Solo si de verdad es este programa (su .exe está ahí): «Asistente de montaje» y «Mise» son palabras corrientes.
    if not FileExists(AddBackslash(Carpeta) + '{#AppExe}') and not FileExists(AddBackslash(Carpeta) + '{#ExeViejo}') then
      continue;
    Log('Otra instalación (' + NombreRaiz + '): ' + Nombre + ' ' + Version + ' en ' + Carpeta);
    if SuppressibleMsgBox(CustomMessage('OtraInstalacion') + #13#10#13#10 + Nombre + ' ' + Version + #13#10 +
        Carpeta + #13#10#13#10 + CustomMessage('QuitarOtra') + #13#10 + CustomMessage('ConservarProyectos'),
        mbConfirmation, MB_YESNO, IDNO) = IDYES then
    begin
      Partir(Quitar, Programa, Parametros);
      if Pos('unins', Lowercase(ExtractFileName(Programa))) = 1 then
        Parametros := '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART';
      if not Exec(Programa, Parametros, '', SW_SHOW, ewWaitUntilTerminated, Codigo) or (Codigo <> 0) then
        SuppressibleMsgBox(FmtMessage(CustomMessage('NoDesinstalada'), [Nombre]), mbInformation, MB_OK, IDOK);
    end;
  end;
end;

function InitializeSetup: Boolean;
begin
  OtrasInstalaciones(HKCU, 'HKCU');
  if IsWin64 then
  begin
    OtrasInstalaciones(HKLM64, 'HKLM64');
    OtrasInstalaciones(HKLM32, 'HKLM32');
  end else
    OtrasInstalaciones(HKLM, 'HKLM');
  Result := True;
end;

function TieneVersion(Raiz: Integer; Clave: String): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(Raiz, Clave, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0');
end;

function WebView2Instalado: Boolean;
begin
  Result := TieneVersion(HKLM32, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{#WebView2Id}')
         or TieneVersion(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{#WebView2Id}');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Codigo: Integer;
begin
  if (CurStep = ssPostInstall) and not WebView2Instalado then
  begin
    if SuppressibleMsgBox(CustomMessage('FaltaWebView') + #13#10#13#10 + CustomMessage('DescargarWebView'),
        mbConfirmation, MB_YESNO, IDNO) = IDYES then
      ShellExec('open', 'https://go.microsoft.com/fwlink/p/?LinkId=2124703', '', '', SW_SHOWNORMAL, ewNoWait, Codigo);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    SuppressibleMsgBox(CustomMessage('Desinstalada') + #13#10 +
      ExpandConstant('{userappdata}\AsistenteMontajeV2') + #13#10 + CustomMessage('ConservarDatos'),
      mbInformation, MB_OK, IDOK);
end;
