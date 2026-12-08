; Inno Setup 6 script — built by packaging/build.py (iscc /DMyAppVersion=… /DSourceDir=… /DOutputDir=…)
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\build\desktop\dist\Tarjim"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist"
#endif

[Setup]
AppId={{8F0E3C51-6B0A-4C1E-9C8E-3A7D2F1B9A40}
AppName=Tarjim
AppVerName=Tarjim {#MyAppVersion}
AppVersion={#MyAppVersion}
AppPublisher=Tarjim
AppPublisherURL=https://github.com/munjid-zakkour/tarjim
DefaultDirName={autopf}\Tarjim
DefaultGroupName=Tarjim
DisableProgramGroupPage=yes
; Per-user install by default: no administrator prompt.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=Tarjim-{#MyAppVersion}-windows-x64-setup
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\Tarjim.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
LicenseFile=..\..\LICENSE

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Tarjim"; Filename: "{app}\Tarjim.exe"
Name: "{group}\{cm:UninstallProgram,Tarjim}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Tarjim"; Filename: "{app}\Tarjim.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Tarjim.exe"; Description: "{cm:LaunchProgram,Tarjim}"; Flags: nowait postinstall skipifsilent
