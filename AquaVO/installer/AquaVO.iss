; Inno Setup script - produces Output\AquaVO-Setup-1.0.0.exe
#define AppName "AquaVO"
#define AppVersion "1.1.0"
#define AppPublisher "National Water Supply & Drainage Board"
#define AppExe "AquaVO.exe"

[Setup]
AppId={{8E3C7A52-4B1D-4C8E-9F6A-2D7B5A1C0E91}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion} - Variation Order Monitoring System
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\NWSDB\{#AppName}
DefaultGroupName=NWSDB AquaVO
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\Output
OutputBaseFilename=AquaVO-Setup-{#AppVersion}
SetupIconFile=..\assets\AquaVO.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName} - VO Monitoring System
WizardStyle=modern
WizardImageFile=..\assets\wizard.bmp
WizardSmallImageFile=..\assets\wizard_small.bmp
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} Setup

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\AquaVO\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; Comment: "Variation Order Monitoring System"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

