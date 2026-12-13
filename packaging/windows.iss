; Build with scripts/build_windows_installer.py or compile an existing --onedir build.
#ifndef BundleDir
  #define BundleDir SourcePath + "..\dist\ASCII-Next"
#endif
#define AppExe "ASCII-Next.exe"
#define AppVersion GetFileProductVersion(BundleDir + "\" + AppExe)

[Setup]
; Keep this ID across releases so Windows has one uninstall entry.
AppId={{FB4B444A-F747-47A6-B35F-2A845A9B78F7}
AppName=ASCII Next
AppVersion={#AppVersion}
AppPublisher=ASCII Next
AppPublisherURL=https://github.com/drizzle-mizzle/ASCII-Next
AppUpdatesURL=https://github.com/drizzle-mizzle/ASCII-Next/releases
VersionInfoVersion={#AppVersion}
VersionInfoDescription=ASCII Next Setup
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\ASCII Next
DisableProgramGroupPage=yes
UninstallDisplayName=ASCII Next
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile=ascii-next.ico
WizardStyle=modern dynamic
CloseApplications=yes
RestartApplications=no
Compression=lzma2
SolidCompression=yes
OutputDir=..\dist
OutputBaseFilename=ASCII-Next-Setup-x64

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[CustomMessages]
en.AutoUpdate=Download updates from GitHub and install them when I exit ASCII Next
ru.AutoUpdate=Скачивать обновления с GitHub и устанавливать их при выходе из ASCII Next
en.Updates=Updates:
ru.Updates=Обновления:

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "autoupdate"; Description: "{cm:AutoUpdate}"; GroupDescription: "{cm:Updates}"; Check: OfferUpdates

[Registry]
Root: HKCU; Subkey: "Software\ASCII-Next\ASCII-Next\updates"; ValueType: dword; ValueName: "install"; ValueData: "1"; Tasks: autoupdate; Flags: createvalueifdoesntexist

[Files]
Source: "{#BundleDir}\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#BundleDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{userprograms}\ASCII Next"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{userdesktop}\ASCII Next"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,ASCII Next}"; Flags: nowait postinstall skipifsilent

[Code]
function OfferUpdates: Boolean;
begin
  Result := not WizardSilent and
    not RegValueExists(HKCU, 'Software\ASCII-Next\ASCII-Next\updates', 'install');
end;
