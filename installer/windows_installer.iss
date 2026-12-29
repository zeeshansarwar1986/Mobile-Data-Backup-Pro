; Inno Setup Script for Mobile Data Backup Pro (Windows Installer)
[Setup]
AppName=Mobile Data Backup Pro
AppVersion=1.0.0
DefaultDirName={autopf}\MobileDataBackupPro
DefaultGroupName=Mobile Data Backup Pro
OutputBaseFilename=MobileDataBackupPro_Setup_1.0.0
Compression=lzma2
SolidCompression=yes

[Files]
Source: "..\dist\MobileDataBackupPro.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Mobile Data Backup Pro"; Filename: "{app}\MobileDataBackupPro.exe"
Name: "{commondesktop}\Mobile Data Backup Pro"; Filename: "{app}\MobileDataBackupPro.exe"

[Run]
Filename: "{app}\MobileDataBackupPro.exe"; Description: "Launch Mobile Data Backup Pro"; Flags: nowait postinstall skipifsilent
