#ifndef SourceDir
  #error SourceDir must point to the staged application directory.
#endif
#ifndef OutputDir
  #error OutputDir must point to the installer output directory.
#endif
#ifndef AppVersion
  #error AppVersion must be provided by the packaging script.
#endif

[Setup]
; Independent product identity for the NC State edition.
AppId={{E114EE12-799E-4180-9C37-154BCB88C139}
AppName=Wolfpack Today
AppVersion={#AppVersion}
AppVerName=Wolfpack Today {#AppVersion}
AppPublisher=Wolfpack Today
DefaultDirName={localappdata}\Programs\Wolfpack Today
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; The WPF release ran as DesktopKanban.App; either one must be closed before files are replaced.
AppMutex=Local\WolfpackToday.App
CloseApplications=yes
RestartApplications=no
OutputDir={#OutputDir}
OutputBaseFilename=WolfpackToday-{#AppVersion}-win-x64-setup
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\WolfpackToday.exe
VersionInfoProductName=Wolfpack Today
VersionInfoVersion={#AppVersion}

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Wolfpack Today"; Filename: "{app}\WolfpackToday.exe"; WorkingDir: "{app}"
Name: "{userprograms}\Uninstall Wolfpack Today"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\WolfpackToday.exe"; Description: "Launch Wolfpack Today"; Flags: nowait postinstall skipifsilent

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';
  RunValue = 'WolfpackToday';

function PointsInto(Command, Path: string): Boolean;
begin
  Result := (Pos(Lowercase(Path), Lowercase(Command)) > 0);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Existing: string;
begin
  if CurUninstallStep <> usUninstall then Exit;
  if RegQueryStringValue(HKCU, RunKey, RunValue, Existing) and PointsInto(Existing, ExpandConstant('{app}\WolfpackToday.exe')) then
    RegDeleteValue(HKCU, RunKey, RunValue);
end;
