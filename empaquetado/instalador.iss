; Instalador de Asistente de montaje (Inno Setup 6). Por usuario, sin administrador.
; Uso: scripts\build.ps1 (compila con .herramientas\innosetup\ISCC.exe)

#ifndef AppVersion
  #define AppVersion "0.4.0"
#endif
#define AppName "Asistente de montaje"
#define AppExe "AsistenteMontaje.exe"
#define WebView2Id "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"

[Setup]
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
OutputBaseFilename=AsistenteMontaje-{#AppVersion}-instalador
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile=..\assets\logo.ico
CloseApplications=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; Flags: unchecked

[InstallDelete]
; Al actualizar, borrar las bibliotecas de la versión anterior para que no se mezclen.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\AsistenteMontaje\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "Ambarshot.AsistenteMontaje.2"
Name: "{autoprograms}\{#AppName} - licencias"; Filename: "{app}\licencias"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: escritorio; AppUserModelID: "Ambarshot.AsistenteMontaje.2"

[Run]
Filename: "{app}\{#AppExe}"; Description: "Abrir {#AppName}"; Flags: nowait postinstall skipifsilent

[Code]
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
    if SuppressibleMsgBox('La app necesita Microsoft Edge WebView2 y no lo encuentro en este equipo.' + #13#10#13#10 +
        '¿Abro la página de Microsoft para descargarlo? Instálalo y luego abre la app.',
        mbConfirmation, MB_YESNO, IDNO) = IDYES then
      ShellExec('open', 'https://go.microsoft.com/fwlink/p/?LinkId=2124703', '', '', SW_SHOWNORMAL, ewNoWait, Codigo);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    SuppressibleMsgBox('La app se ha desinstalado. Tus ajustes y el registro se conservan en' + #13#10 +
      ExpandConstant('{userappdata}\AsistenteMontajeV2') + #13#10 + 'por si la vuelves a instalar. Puedes borrar esa carpeta si no la necesitas.',
      mbInformation, MB_OK, IDOK);
end;
