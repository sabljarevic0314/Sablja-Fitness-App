; Inno Setup script for Sablja Fitness.
; Build the app first:  .venv\Scripts\flet build windows
; Then compile:        ISCC.exe installer\setup.iss      -> dist\SabljaFitness-Setup.exe
; Keep AppVersion in sync with calorie_app/config.py APP_VERSION and pyproject.toml.
; The in-app updater downloads the release asset named exactly SabljaFitness-Setup.exe.

#define AppName "Sablja Fitness"
#define AppVersion "2.1.0"
#define AppPublisher "Sablja"
#define AppExe "sablja-fitness-app.exe"
#ifndef BuildDir
  #define BuildDir "..\build\windows"
#endif

[Setup]
AppId={{7C2E5B1A-4F3D-4E8B-9A61-5D0C3B2F8E17}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UsePreviousGroup=no
; Per-user install by default (no admin needed); user may choose all users.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=SabljaFitness-Setup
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

[InstallDelete]
; shortcuts under the earlier name
Type: files; Name: "{autoprograms}\Sablja Fitness App\Sablja Fitness App.lnk"
Type: files; Name: "{autoprograms}\Sablja Fitness App\{cm:UninstallProgram,Sablja Fitness App}.lnk"
Type: dirifempty; Name: "{autoprograms}\Sablja Fitness App"
Type: files; Name: "{autodesktop}\Sablja Fitness App.lnk"

[Files]
Source: "{#BuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Lets the app know it was installed (enables "Download & install" updates).
Root: HKA; Subkey: "Software\SabljaFitnessApp"; ValueType: string; ValueName: "InstallDir"; ValueData: "{app}"; Flags: uninsdeletekey
; "Start with Windows" (set from the app's Settings) is removed on uninstall.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Sablja Fitness App"; Flags: uninsdeletevalue dontcreatekey
; Notification identity (name + icon for reminder toasts), registered by the app itself - removed on uninstall.
Root: HKCU; Subkey: "Software\Classes\AppUserModelId\Sablja.SabljaFitnessApp"; ValueType: none; Flags: uninsdeletekey dontcreatekey

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

; User data in %LOCALAPPDATA%\Sablja Fitness App is intentionally kept on uninstall.
