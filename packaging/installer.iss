; Inno Setup Script for GeoPoint Mapper
; Tested with Inno Setup 6/7

#define MyAppName "GeoPoint Mapper"
#ifndef MyAppVersion
#define MyAppVersion "1.5.2"
#endif
#define MyAppPublisher "Кульдеев Вадим Алексеевич"
#define MyAppURL "https://github.com/gutentag6574/RME-Mapper"
#define MyAppExeName "GeoPointMapper.exe"
#define MyAppIcon "GeoPointMapper-1.5.ico"

[Setup]
; Unique application GUID for GeoPoint Mapper
AppId={{5E9A8874-C35A-4DF8-8DA1-68F485B891A4}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
VersionInfoVersion={#MyAppVersion}.0
VersionInfoDescription={#MyAppName} {#MyAppVersion} Setup
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Per-user installation does not require administrator privileges
PrivilegesRequired=lowest
CloseApplications=yes
CloseApplicationsFilter=*.exe,*.dll,*.pyd
RestartApplications=no
OutputDir=..\release\installer
OutputBaseFilename=GeoPointMapper-{#MyAppVersion}-Setup-x64
SetupIconFile=..\src\rme_mapper\resources\icon.ico
UninstallDisplayIcon={app}\{#MyAppIcon}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ChangesAssociations=not IsIsolated
CreateUninstallRegKey=not IsIsolated
SetupLogging=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; A separate icon path avoids stale EXE thumbnails after a branding change.
Source: "..\src\rme_mapper\resources\icon.ico"; DestDir: "{app}"; DestName: "{#MyAppIcon}"; Flags: ignoreversion
Source: "..\dist\GeoPointMapper\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Remove the incompatible runtime left by an earlier installation.
Type: files; Name: "{app}\_internal\icuuc.dll"

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppIcon}"; Check: not IsIsolated
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"; Check: not IsIsolated
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppIcon}"; Tasks: desktopicon; Check: not IsIsolated

[Registry]
; File association for *.gpmap and *.rmeproject
Root: HKCU; Subkey: "Software\Classes\.gpmap"; ValueType: string; ValueName: ""; ValueData: "GeoPointMapper.Project"; Flags: uninsdeletevalue; Check: not IsIsolated
Root: HKCU; Subkey: "Software\Classes\.rmeproject"; ValueType: string; ValueName: ""; ValueData: "GeoPointMapper.Project"; Flags: uninsdeletevalue; Check: not IsIsolated
Root: HKCU; Subkey: "Software\Classes\GeoPointMapper.Project"; ValueType: string; ValueName: ""; ValueData: "GeoPoint Mapper Project"; Flags: uninsdeletekey; Check: not IsIsolated
Root: HKCU; Subkey: "Software\Classes\GeoPointMapper.Project\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppIcon}"",0"; Check: not IsIsolated
Root: HKCU; Subkey: "Software\Classes\GeoPointMapper.Project\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Check: not IsIsolated

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
// Test installations keep a real uninstaller but leave the user's shortcuts,
// file associations and installed-app entry untouched.
function IsIsolated: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:ISOLATED|0}') = '1');
end;
