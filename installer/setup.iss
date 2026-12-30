; Inno Setup Script for Mobile Data Backup Pro (Windows 10 / Windows 11 x64)
#define MyAppName "Mobile Data Backup Pro"
#define MyAppVersion "1.0.2"
#define MyAppPublisher "Mobile Data Backup Pro"
#define MyAppExeName "MobileDataBackupPro.exe"

[Setup]
AppId={{8D6E4A2C-9F31-4B5E-9A12-1E7C5D8A90F1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
VersionInfoVersion=1.0.2.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription=Authorized Android USB Backup, Verification, and Restore
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DefaultDirName={autopf}\Mobile Data Backup Pro
DefaultGroupName={#MyAppName}
DisableWelcomePage=no
DisableDirPage=no
DisableProgramGroupPage=no
DisableFinishedPage=no
AllowNoIcons=yes
LicenseFile=..\LICENSE
OutputDir=..\dist\installer
OutputBaseFilename=MobileDataBackupPro_Setup
SetupIconFile=assets\app_icon.ico
WizardImageFile=assets\wizard_banner.bmp
WizardSmallImageFile=assets\wizard_small.bmp
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
UsePreviousAppDir=yes
CloseApplications=yes
RestartApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Dirs]
Name: "{localappdata}\MobileDataBackupPro"
Name: "{userdocs}\MobileDataBackupPro"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce
Name: "startmenuicon"; Description: "Create a &Start Menu shortcut"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
Source: "..\dist\MobileDataBackupPro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\_internal\installer\assets\app_icon.ico"; Tasks: startmenuicon
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"; Tasks: startmenuicon
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\_internal\installer\assets\app_icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  AppDataDir, BackupDir: String;
begin
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent) then
  begin
    AppDataDir := ExpandConstant('{localappdata}\MobileDataBackupPro');
    BackupDir := ExpandConstant('{userdocs}\MobileDataBackupPro');
    if DirExists(AppDataDir) or DirExists(BackupDir) then
    begin
      if MsgBox(
        'Do you also want to delete your Mobile Data Backup Pro settings and backup data?' + #13#10 +
        'Choose NO (recommended) to keep all your backups and SQLite catalog intact.',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      begin
        if DirExists(AppDataDir) then DelTree(AppDataDir, True, True, True);
        if DirExists(BackupDir) then DelTree(BackupDir, True, True, True);
      end;
    end;
  end;
end;
