; SPDX-License-Identifier: MIT
; EternalTools.iss - receita do Inno Setup 6 para o EternalTools-Instalador.exe.
;
; Quem roda e o GitHub (.github\workflows\build-windows.yml). Para gerar aqui, com o dist\EternalTools pronto:
;     ISCC.exe /DVersao=1.6.3 EternalTools.iss   ->  dist\EternalTools-Instalador.exe
;
; Instala so para a pessoa, em %LOCALAPPDATA%\Programs\EternalTools: nao pede senha de administrador e o proprio
; EternalTools consegue se atualizar. As ferramentas ficam em %LOCALAPPDATA%\EternalTools, fora daqui.

#ifndef Versao
  #define Versao "1.6.3"
#endif

[Setup]
AppId={{6E1B7C0A-5D0B-4C59-9C1E-7A3F0E2B8D16}
AppName=EternalTools
AppVersion={#Versao}
AppVerName=EternalTools {#Versao}
AppPublisher=EternalTools
AppPublisherURL=https://github.com/EternalTools
VersionInfoVersion={#Versao}
DefaultDirName={localappdata}\Programs\EternalTools
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableWelcomePage=yes
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
ShowLanguageDialog=no
LanguageDetectionMethod=uilanguage
CloseApplications=force
RestartApplications=no
SetupIconFile=EternalTools.ico
UninstallDisplayIcon={app}\EternalTools.exe
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
OutputDir=dist
OutputBaseFilename=EternalTools-Instalador

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[CustomMessages]
pt.RemoverFerramentas=Apagar também as ferramentas que o EternalTools instalou?%n%nOs seus vídeos e projetos não são tocados.
en.RemoverFerramentas=Also delete the tools installed by EternalTools?%n%nYour videos and projects are not touched.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; arquivos de uma versao antiga nao ficam misturados com os da nova
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\EternalTools\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; So na instalacao feita pela pessoa: numa atualizacao, o atalho (e a tecla dele) fica como ela deixou nas Opcoes.
Name: "{autoprograms}\EternalTools"; Filename: "{app}\EternalTools.exe"; Check: AtalhoNovo
Name: "{autodesktop}\EternalTools"; Filename: "{app}\EternalTools.exe"; Tasks: desktopicon; Check: not WizardSilent

[Run]
Filename: "{app}\EternalTools.exe"; Description: "{cm:LaunchProgram,EternalTools}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\EternalTools.exe"; Flags: nowait; Check: WizardSilent

[UninstallDelete]
Type: files; Name: "{autoprograms}\EternalTools.lnk"

[Code]
function AtalhoNovo: Boolean;
begin
  Result := (not WizardSilent) and (not FileExists(ExpandConstant('{autoprograms}\EternalTools.lnk')));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Pasta: String;
begin
  Pasta := ExpandConstant('{localappdata}\EternalTools');
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent) and DirExists(Pasta) then
    if MsgBox(ExpandConstant('{cm:RemoverFerramentas}'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(Pasta, True, True, True);
end;
