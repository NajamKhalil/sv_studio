#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#ifndef SourceDir
  #error SourceDir must name the standalone application directory
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist"
#endif

[Setup]
AppId={{A52094D1-9D61-4B1F-9762-C425A38DD63D}
AppName=SV Studio
AppVersion={#AppVersion}
AppPublisher=SV Studio
DefaultDirName={localappdata}\Programs\SVStudio
DefaultGroupName=SV Studio
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=SVStudio-{#AppVersion}-windows-x64-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ChangesEnvironment=yes
UninstallDisplayIcon={app}\svstudio-desktop.exe
LicenseFile={#SourceDir}\LICENSE
CloseApplications=yes

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Dirs]
Name: "{userdocs}\SV Studio"; Flags: uninsneveruninstall

[Icons]
Name: "{group}\SV Studio"; Filename: "{app}\svstudio-desktop.exe"; WorkingDir: "{userdocs}\SV Studio"
Name: "{group}\Uninstall SV Studio"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\svstudio-desktop.exe"; Description: "Launch SV Studio"; WorkingDir: "{userdocs}\SV Studio"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  PathValue, AppPath: string;
begin
  if CurStep = ssPostInstall then begin
    AppPath := ExpandConstant('{app}');
    RegQueryStringValue(HKCU, 'Environment', 'Path', PathValue);
    if Pos(';' + Uppercase(AppPath) + ';', ';' + Uppercase(PathValue) + ';') = 0 then begin
      if (PathValue <> '') and (Copy(PathValue, Length(PathValue), 1) <> ';') then
        PathValue := PathValue + ';';
      RegWriteExpandStringValue(HKCU, 'Environment', 'Path', PathValue + AppPath);
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  PathValue, AppPath, NewPath, Item: string;
  Separator: Integer;
begin
  if CurUninstallStep = usPostUninstall then begin
    AppPath := ExpandConstant('{app}');
    RegQueryStringValue(HKCU, 'Environment', 'Path', PathValue);
    NewPath := '';
    while PathValue <> '' do begin
      Separator := Pos(';', PathValue);
      if Separator = 0 then Separator := Length(PathValue) + 1;
      Item := Copy(PathValue, 1, Separator - 1);
      Delete(PathValue, 1, Separator);
      if (Item <> '') and (CompareText(Item, AppPath) <> 0) then begin
        if NewPath <> '' then NewPath := NewPath + ';';
        NewPath := NewPath + Item;
      end;
    end;
    RegWriteExpandStringValue(HKCU, 'Environment', 'Path', NewPath);
  end;
end;
