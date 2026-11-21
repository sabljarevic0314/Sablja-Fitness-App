; Inno Setup script for Sablja Calorie Counter.
; Build the app first:  .venv\Scripts\flet build windows
; Then compile:        ISCC.exe installer\setup.iss      -> dist\SabljaCalorieCounter-Setup.exe
; Keep AppVersion in sync with calorie_app/config.py APP_VERSION and pyproject.toml.
; The in-app updater downloads the release asset named exactly SabljaCalorieCounter-Setup.exe.

#define AppName "Sablja Calorie Counter"
#define AppVersion "1.0.0"
#define AppPublisher "Sablja"
#define AppExe "sablja-calorie-counter.exe"
#define BuildDir "..\build\windows"

[Setup]
AppId={{7C2E5B1A-4F3D-4E8B-9A61-5D0C3B2F8E17}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Per-user install by default (no admin needed); user may choose all users.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=SabljaCalorieCounter-Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Updates run while the app is open: let the installer close it.
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#AppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#BuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Lets the app know it was installed (enables "Download & install" updates).
Root: HKA; Subkey: "Software\SabljaCalorieCounter"; ValueType: string; ValueName: "InstallDir"; ValueData: "{app}"; Flags: uninsdeletekey
; "Start with Windows" (set from the app's Settings) is removed on uninstall.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Sablja Calorie Counter"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

; User data in %LOCALAPPDATA%\Sablja Calorie Counter is intentionally kept on uninstall.
