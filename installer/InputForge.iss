#define AppName "InputForge"
#ifndef AppVersion
  #define AppVersion "0.7.2"
#endif
#define AppExeName "InputForge.exe"
[Setup]
AppId={{C1D3683E-A845-47F7-A16D-8191B01FE0C1}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=InputForge contributors
AppPublisherURL=https://github.com/nickdilla-rdp/InputForge
AppSupportURL=https://github.com/nickdilla-rdp/InputForge/issues
AppUpdatesURL=https://github.com/nickdilla-rdp/InputForge/releases
DefaultDirName={localappdata}\Programs\InputForge
DefaultGroupName=InputForge
DisableDirPage=no
DisableProgramGroupPage=yes
DisableWelcomePage=no
LanguageDetectionMethod=none
UsePreviousLanguage=no
PrivilegesRequired=lowest
UsePreviousAppDir=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=InputForge-Setup-{#AppVersion}-x64
SetupIconFile=..\assets\inputforge.ico
WizardStyle=modern
WizardImageFile=..\assets\wizard.bmp
WizardSmallImageFile=..\assets\wizard-small.bmp
LicenseFile=..\LICENSE
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\{#AppExeName}
CloseApplications=yes
[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
[Files]
Source: "..\dist\InputForge.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion recursesubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{autoprograms}\InputForge"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\InputForge"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon
[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,InputForge}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Command: String;
begin
  if CurUninstallStep = usUninstall then
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'InputForge', Command) then
      if Pos(Lowercase(ExpandConstant('{app}\{#AppExeName}')), Lowercase(Command)) > 0 then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'InputForge');
end;
