; The installer for Windows, for Inno Setup; `build.py` runs it.
[Setup]
AppId={{5C0B6C54-6B0D-4C6F-9C0A-3E0C6B2F7A11}
AppName=pyplek
AppVersion={#Version}
AppPublisherURL=https://github.com/sirlobardo/Elplek
DefaultDirName={autopf}\pyplek
DisableProgramGroupPage=yes
; for the user alone, which needs no administrator, unless another choice is made
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed={#Allowed}
ArchitecturesInstallIn64BitMode={#Allowed}
InfoBeforeFile=..\LICENSE-STATUS.txt
OutputDir=..\dist
OutputBaseFilename=pyplek-{#Version}-{#System}-setup
; not the icon of the program, which would make the two look the same in the taskbar
SetupIconFile=..\build\setup.ico
UninstallDisplayIcon={app}\pyplek-gui.exe
ChangesAssociations=yes
WizardStyle=modern

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
; what an older version had and this one has not
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\pyplek\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\build\diagram.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\pyplek"; Filename: "{app}\pyplek-gui.exe"
Name: "{autodesktop}\pyplek"; Filename: "{app}\pyplek-gui.exe"; Tasks: desktopicon

[Registry]
; pyplek is among the programs of "Open with"; what opens the diagrams now stays
Root: HKA; Subkey: "Software\Classes\.sld\OpenWithProgids"; ValueType: string; ValueName: "pyplek.sld"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\pyplek.sld"; ValueType: string; ValueData: "Elplek diagram"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\pyplek.sld\DefaultIcon"; ValueType: string; ValueData: "{app}\diagram.ico"
; the same when the program was chosen by its file
Root: HKA; Subkey: "Software\Classes\Applications\pyplek-gui.exe"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Applications\pyplek-gui.exe\DefaultIcon"; ValueType: string; ValueData: "{app}\diagram.ico"
Root: HKA; Subkey: "Software\Classes\Applications\pyplek-gui.exe\shell\open\command"; ValueType: string; ValueData: """{app}\pyplek-gui.exe"" ""%1"""
Root: HKA; Subkey: "Software\Classes\pyplek.sld\shell\open\command"; ValueType: string; ValueData: """{app}\pyplek-gui.exe"" ""%1"""

[Run]
Filename: "{app}\pyplek-gui.exe"; Description: "{cm:LaunchProgram,pyplek}"; Flags: nowait postinstall skipifsilent
