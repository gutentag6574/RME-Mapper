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

[InstallDelete]
Type: files; Name: "{userdesktop}\GeoPoint Mapper 2 Preview.lnk"
Type: files; Name: "{userprograms}\GeoPoint Mapper 2 Preview\GeoPoint Mapper 2 Preview.lnk"
Type: dirifempty; Name: "{userprograms}\GeoPoint Mapper 2 Preview"

[Icons]
Name: "{group}\GeoPoint Mapper 2"; Filename: "{app}\GeoPointMapper2.exe"
Name: "{userdesktop}\GeoPoint Mapper 2"; Filename: "{app}\GeoPointMapper2.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\GeoPointMapper2.exe"; Description: "{cm:LaunchProgram,GeoPoint Mapper 2}"; Flags: nowait postinstall skipifsilent unchecked
