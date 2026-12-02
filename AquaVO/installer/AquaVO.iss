; Inno Setup script - produces Output\WSP VO Management System Setup <version>.exe
#define AppName "WSP VO Management System"
#define AppVersion "1.3.0"
#define AppPublisher "National Water Supply & Drainage Board"
#define AppExe "WSP VO Management System.exe"

[Setup]
AppId={{8E3C7A52-4B1D-4C8E-9F6A-2D7B5A1C0E91}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\NWSDB\{#AppName}
DefaultGroupName=NWSDB {#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\Output
OutputBaseFilename={#AppName} Setup {#AppVersion}
SetupIconFile=..\assets\AquaVO.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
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

[InstallDelete]
; files and shortcuts left by versions that were still called AquaVO
Type: files; Name: "{app}\AquaVO.exe"
Type: files; Name: "{autodesktop}\AquaVO.lnk"
Type: filesandordirs; Name: "{autoprograms}\NWSDB AquaVO"

[Files]
Source: "..\dist\WSP VO Management System\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; Comment: "Variation Order Monitoring System"; AppUserModelID: "NWSDB.AquaVO.1"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon; AppUserModelID: "NWSDB.AquaVO.1"

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; automatic update (silent install started by the program): start the new version again afterwards
Filename: "{app}\{#AppExe}"; Flags: nowait runasoriginaluser; Check: WizardSilent

