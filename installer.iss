; Inno Setup script for ShowList  (https://jrsoftware.org/isinfo.php)
; build.bat runs this automatically if Inno Setup 6 is installed.

#define AppName "ShowList"
#define AppVersion "2.0"

[Setup]
AppId={{406106CA-C0F9-4678-84D0-B0367C83ED98}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=ShowList
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Installs for the current user only - no administrator password needed
PrivilegesRequired=lowest
OutputDir=.
OutputBaseFilename=ShowList-Setup
SetupIconFile=showlist.ico
UninstallDisplayIcon={app}\ShowList.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "dist\ShowList.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\ShowList.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\ShowList.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ShowList.exe"; Description: "Open ShowList now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; remove the weekly email task if it was set up
Filename: "schtasks.exe"; Parameters: "/Delete /F /TN ""ShowList Weekly Email"""; Flags: runhidden; RunOnceId: "RemoveTask"
