; Inno Setup script: per-user install (no admin rights), data kept in %APPDATA%\InviaBustePaga.
; Build: ISCC.exe /DAppVersion=2.4.0 installer\InviaCedolini.iss  (expects dist\InviaCedolini.exe)

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F1B7C2E-4D8A-4E8B-9B5C-1A2B3C4D5E6F}
AppName=InviaCedolini
AppVersion={#AppVersion}
VersionInfoVersion={#AppVersion}
VersionInfoProductName=InviaCedolini
VersionInfoProductVersion={#AppVersion}
VersionInfoProductTextVersion={#AppVersion}
VersionInfoDescription=InviaCedolini Setup
AppPublisher=Samuele Cucurnia
AppPublisherURL=https://github.com/dextsamu/InviaCedolini
AppSupportURL=https://github.com/dextsamu/InviaCedolini/issues
DefaultDirName={localappdata}\Programs\InviaCedolini
DefaultGroupName=InviaCedolini
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=InviaCedolini-Setup-v{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\InviaCedolini.exe
SetupIconFile=..\assets\icon.ico
CloseApplications=force
RestartApplications=no
LicenseFile=..\LICENSE

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\InviaCedolini.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\InviaCedolini-cli.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\ISTRUZIONI_USO.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "installed.flag"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\InviaCedolini"; Filename: "{app}\InviaCedolini.exe"
Name: "{group}\Istruzioni"; Filename: "{app}\ISTRUZIONI_USO.txt"
Name: "{group}\Disinstalla InviaCedolini"; Filename: "{uninstallexe}"
Name: "{userdesktop}\InviaCedolini"; Filename: "{app}\InviaCedolini.exe"; Tasks: desktopicon

[UninstallDelete]
; Browser profile used by the app window (no user data: that stays in %APPDATA%)
Type: filesandordirs; Name: "{localappdata}\InviaBustePaga\edge"

[Run]
; Interactive install: offer to start. Silent update (/RELAUNCH passed by the app): start again automatically.
Filename: "{app}\InviaCedolini.exe"; Description: "{cm:LaunchProgram,InviaCedolini}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\InviaCedolini.exe"; Flags: nowait; Check: IsRelaunch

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
