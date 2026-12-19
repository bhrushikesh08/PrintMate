; PrintMate Windows Local Installer (Inno Setup 6)
; Note: If changing AppPort below, update the firewall rule port to match.
#define AppName "PrintMate"
#define AppVersion "1.1.0"
#define AppPort "8000"

[Setup]
AppId={{8E8D9B7E-4D13-4B3C-9F6E-3D8B4C6D2A10}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=admin
; Use x64 instead of x64compatible if building with Inno Setup older than 6.3
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
AppMutex=Local\PrintMateSingleton
UninstallDisplayIcon={app}\PrintMate.exe
OutputDir=Output
OutputBaseFilename=PrintMate-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "autostart"; Description: "Start PrintMate automatically when Windows starts"; GroupDescription: "Additional options:"
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional options:"; Flags: unchecked

[Files]
Source: "..\desktop-agent\dist\PrintMate\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\PrintMate"; Filename: "{app}\PrintMate.exe"
Name: "{group}\Uninstall PrintMate"; Filename: "{uninstallexe}"
Name: "{autodesktop}\PrintMate"; Filename: "{app}\PrintMate.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "PrintMateDesktopAgent"; ValueData: """{app}\PrintMate.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
; Allow shop Wi-Fi devices (phones/tablets) to reach the local web portal on AppPort.
; If the operator changes the port in the PrintMate wizard, add/update this Windows Firewall rule for the new port.
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""PrintMate"" dir=in action=allow protocol=TCP localport={#AppPort}"; Flags: runhidden waituntilterminated
Filename: "{app}\PrintMate.exe"; Description: "Launch PrintMate"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""PrintMate"""; Flags: runhidden waituntilterminated

; IMPORTANT: Never delete %LOCALAPPDATA%\PrintMate during uninstall.
; That folder stores the SQLite database (printmate.db), uploaded PDFs (storage/),
; configuration (config.json), and the hashed operator password so data survives upgrades or reinstalls.
