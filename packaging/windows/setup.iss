[Setup]
AppId=Zinverno.Sareo
AppName=Sareo
AppVersion={#SareoVersion}
AppPublisher=Zinverno Labs
VersionInfoVersion=0.2.0.8
VersionInfoProductTextVersion={#SareoVersion}
DefaultDirName={localappdata}\Programs\Sareo
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
DisableProgramGroupPage=yes
DisableDirPage=yes
UninstallDisplayIcon={app}\Sareo.exe
SetupIconFile=Sareo.ico
OutputDir=..\..\dist\installer
OutputBaseFilename=Sareo-Setup-{#SareoVersion}-windows-x64
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ChangesAssociations=no
LicenseFile=..\..\LICENSE

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "..\..\dist\app\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Sareo"; Filename: "{app}\Sareo.exe"; WorkingDir: "{app}"

[Run]
Filename: "{app}\Sareo.exe"; Description: "{cm:LaunchProgram,Sareo}"; Flags: nowait postinstall skipifsilent
