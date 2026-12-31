[Setup]
AppId={{BC09E27A-EB0A-499C-A510-9DF674C16C1B}
AppName=GeoPoint Mapper 2
AppVersion=2.0.0
AppVerName=GeoPoint Mapper 2.0.0
AppPublisher=Кульдеев Вадим Алексеевич
VersionInfoVersion=2.0.0.0
DefaultDirName={localappdata}\Programs\GeoPoint Mapper 2
DefaultGroupName=GeoPoint Mapper 2
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
DisableProgramGroupPage=yes
DisableDirPage=yes
UsePreviousAppDir=yes
UsePreviousGroup=no
SetupIconFile=src-tauri\icons\icon.ico
UninstallDisplayIcon={app}\GeoPointMapper2.exe
OutputBaseFilename=GeoPointMapper-2.0.0-Setup-x64
OutputDir=output
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
ChangesAssociations=no
CreateUninstallRegKey=not IsIsolated
CloseApplications=no
RestartApplications=no

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: desktopicon; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "output\portable\GeoPointMapper2.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "output\portable\WebView2Loader.dll"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "output\portable\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "output\portable\NOTICE.txt"; DestDir: "{app}"; Flags: ignoreversion
; The old updater forces /DIR and starts the old executable after Setup exits.
Source: "{app}\GeoPointMapper.exe"; DestDir: "{app}"; DestName: "GeoPointMapper-1.5.3.exe"; Flags: external ignoreversion onlyifdoesntexist uninsneveruninstall; Check: Upgrade153
Source: "output\LegacyLauncher.exe"; DestDir: "{app}"; DestName: "GeoPointMapper.exe"; Flags: ignoreversion; Check: Upgrade153; BeforeInstall: VerifyBackup

[InstallDelete]
Type: files; Name: "{userdesktop}\GeoPoint Mapper 2 Preview.lnk"; Check: not IsIsolated
Type: files; Name: "{userprograms}\GeoPoint Mapper 2 Preview\GeoPoint Mapper 2 Preview.lnk"; Check: not IsIsolated
Type: dirifempty; Name: "{userprograms}\GeoPoint Mapper 2 Preview"; Check: not IsIsolated

[Icons]
Name: "{group}\GeoPoint Mapper 2"; Filename: "{app}\GeoPointMapper2.exe"; Check: not IsIsolated
Name: "{userdesktop}\GeoPoint Mapper 2"; Filename: "{app}\GeoPointMapper2.exe"; Tasks: desktopicon; Check: not IsIsolated

[Run]
Filename: "{app}\GeoPointMapper2.exe"; Description: "{cm:LaunchProgram,GeoPoint Mapper 2}"; Flags: nowait postinstall skipifsilent unchecked

[Code]
const
  LegacyHash = 'a36131620d60ca269d98735967f87a91ae8c52fad565b25f04eac857b345a6ab';
  LegacyPath = '{app}\GeoPointMapper.exe';
  BackupPath = '{app}\GeoPointMapper-1.5.3.exe';
var
  Migrating: Boolean;

function Upgrade153: Boolean;
begin
  Result := Migrating;
end;

function IsIsolated: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:ISOLATED|0}') = '1');
end;

function IsLegacy(Path: String): Boolean;
begin
  Result := FileExists(Path) and (CompareText(GetSHA256OfFile(Path), LegacyHash) = 0);
end;

procedure VerifyBackup;
begin
  if not IsLegacy(ExpandConstant(BackupPath)) then
    RaiseException('Cannot verify the GeoPoint Mapper 1.5.3 backup.');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Backup: String;
begin
  Result := '';
  Migrating := WizardSilent and IsLegacy(ExpandConstant(LegacyPath));
  Backup := ExpandConstant(BackupPath);
  if Upgrade153 and FileExists(Backup) and not IsLegacy(Backup) then
    Result := 'Cannot back up GeoPoint Mapper 1.5.3: ' + Backup;
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Backup, Original: String;
begin
  if Step <> usPostUninstall then Exit;
  Backup := ExpandConstant(BackupPath);
  Original := ExpandConstant(LegacyPath);
  if IsLegacy(Backup) and not FileExists(Original) and
     FileExists(ExpandConstant('{app}\unins000.exe')) then
    if not RenameFile(Backup, Original) then
      Log('Could not restore GeoPoint Mapper 1.5.3 from ' + Backup);
end;
