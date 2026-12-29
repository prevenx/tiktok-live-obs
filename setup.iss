; Installer Windows. Kredit: jiwandev, pembuat TikTok Studio Rust.
#define Nama "TikTok LIVE OBS"
#define Versi "1.2"

[Setup]
AppId={{7C1E5B0A-3B7E-4E5B-9B2F-6F1C2A9D4E11}
AppName={#Nama}
AppVersion={#Versi}
AppPublisher=prevenx
AppPublisherURL=https://github.com/prevenx/tiktok-live-obs
DefaultDirName={localappdata}\tiktok-live-obs
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
InfoBeforeFile=kredit.txt
OutputDir=dist
OutputBaseFilename=tiktok-live-obs-setup
WizardStyle=modern
Compression=lzma2
SolidCompression=yes

[Files]
Source: "tiktok_obs.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "tiktok_core.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "panel.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "qrcode_png.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "dock.html"; DestDir: "{app}"; Flags: ignoreversion
Source: "host.js"; DestDir: "{app}"; Flags: ignoreversion
Source: "pasang.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "install.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\Pasang TikTok LIVE OBS"; Filename: "{app}\install.bat"; WorkingDir: "{app}"

[Run]
Filename: "{app}\install.bat"; WorkingDir: "{app}"; Description: "Pasang ke OBS dan siapkan engine"; Flags: postinstall shellexec waituntilterminated skipifsilent
