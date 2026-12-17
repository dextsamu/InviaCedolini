; Inno Setup script: per-user install (no admin rights), data kept in %APPDATA%\InviaBustePaga.
; Build: ISCC.exe /DAppVersion=2.1.0 installer\InviaBustePaga.iss  (expects dist\InviaBustePaga.exe)

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F1B7C2E-4D8A-4E8B-9B5C-1A2B3C4D5E6F}
AppName=Invia Buste Paga
AppVersion={#AppVersion}
AppPublisher=InviaBustePaga contributors
DefaultDirName={localappdata}\Programs\InviaBustePaga
DefaultGroupName=Invia Buste Paga
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=InviaBustePaga-Setup-v{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\InviaBustePaga.exe
SetupIconFile=..\assets\icon.ico
CloseApplications=force
RestartApplications=no
LicenseFile=..\LICENSE

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\InviaBustePaga.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\ISTRUZIONI_USO.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "installed.flag"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Invia Buste Paga"; Filename: "{app}\InviaBustePaga.exe"
Name: "{group}\Istruzioni"; Filename: "{app}\ISTRUZIONI_USO.txt"
Name: "{group}\Disinstalla Invia Buste Paga"; Filename: "{uninstallexe}"
Name: "{userdesktop}\Invia Buste Paga"; Filename: "{app}\InviaBustePaga.exe"; Tasks: desktopicon

[UninstallDelete]
; Browser profile used by the app window (no user data: that stays in %APPDATA%)
Type: filesandordirs; Name: "{localappdata}\InviaBustePaga\edge"

[Run]
; Interactive install: offer to start. Silent update (/RELAUNCH passed by the app): start again automatically.
Filename: "{app}\InviaBustePaga.exe"; Description: "{cm:LaunchProgram,Invia Buste Paga}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\InviaBustePaga.exe"; Flags: nowait; Check: IsRelaunch

[Code]
function IsRelaunch(): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/RELAUNCH') = 0 then
      Result := WizardSilent();
end;
