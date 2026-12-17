; Link Studio installer (Inno Setup). Built by tools/build.py:
;   ISCC /DVersion=1.0 /DSource=build\Link Studio /DRoot=. /Obuild tools\installer.iss
; Installs for the current user (no admin rights), so the app can update itself.
; Silent update, as the app runs it: setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /relaunch="--updated=1.0"

#ifndef Version
  #define Version "0.0"
#endif

[Setup]
AppId={{6B0E2F4A-8C1D-4E7B-9A35-2D6F0C1B7E94}
AppName=Link Studio
AppVersion={#Version}
AppVerName=Link Studio {#Version}
AppPublisher=Grapie
AppPublisherURL=https://github.com/RealGrapie/LinkStudio
AppSupportURL=https://github.com/RealGrapie/LinkStudio/issues
AppUpdatesURL=https://github.com/RealGrapie/LinkStudio/releases
VersionInfoVersion={#Version}
DefaultDirName={autopf}\Link Studio
DefaultGroupName=Link Studio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
SetupIconFile={#Root}\assets\link_studio.ico
UninstallDisplayIcon={app}\Link Studio.exe
UninstallDisplayName=Link Studio
OutputBaseFilename=LinkStudio-{#Version}-setup-x64
Compression=lzma2/ultra64
SolidCompression=yes
CloseApplications=force
RestartApplications=no

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Link Studio"; Filename: "{app}\Link Studio.exe"
Name: "{autodesktop}\Link Studio"; Filename: "{app}\Link Studio.exe"; Tasks: desktopicon

[Run]
; after an update started from the app: start it again (silent install)
Filename: "{app}\Link Studio.exe"; Parameters: "{param:relaunch|}"; Flags: nowait; Check: IsUpdate
Filename: "{app}\Link Studio.exe"; Description: "{cm:LaunchProgram,Link Studio}"; Flags: nowait postinstall skipifsilent

[Code]
function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:relaunch|}') <> '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  // "Start with Windows" is a value the app writes itself
  if CurUninstallStep = usPostUninstall then
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Link Studio');
end;
