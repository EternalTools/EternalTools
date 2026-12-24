@echo off
setlocal
chcp 65001 >nul
title Gerar o EternalTools.exe
cd /d "%~dp0"

rem  Uso:  Gerar_EXE.bat   -> pasta dist\EternalTools com o EternalTools.exe
rem  O .exe procura as ferramentas subindo as pastas a partir dele, entao pode ficar em dist\EternalTools.

for %%F in (EternalTools_gui.py EternalTools_idioma.py EternalTools_en.py EternalTools_core.py EternalTools_arte.py EternalTools_ui.py EternalTools_publicar.py EternalTools_github.py EternalTools_loja.py EternalTools_instalar.py EternalTools.spec icone.png EternalTools.ico sons\passar.wav) do if not exist "%%F" (
  echo.
  echo  Falta o arquivo: %%F
  echo  Missing file: %%F
  echo  Coloque todos os arquivos do EternalTools na mesma pasta.
  echo  Put all EternalTools files in the same folder.
  echo.
  pause
  exit /b 1
)

set "PY="
python -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=python"
if not defined PY (
  py -3 -c "import sys" >nul 2>&1
  if not errorlevel 1 set "PY=py -3"
)
if not defined PY (
  echo.
  echo  Python 3 nao encontrado. Instale em python.org marcando "Add python.exe to PATH".
  echo  Python 3 not found. Install it from python.org with "Add python.exe to PATH" checked.
  echo.
  pause
  exit /b 1
)

echo.
echo  Instalando os componentes (so demora na primeira vez)...
echo  Installing the components, only slow the first time...
%PY% -m pip install pyinstaller certifi "PySide6==6.12.0"
if errorlevel 1 goto :erro

echo.
echo  Gerando o programa (pode levar alguns minutos)...
echo  Building the program, this may take a few minutes...
%PY% -m PyInstaller EternalTools.spec --noconfirm --clean
if errorlevel 1 goto :erro

echo.
echo  Conferindo o programa gerado...
echo  Checking the built program...
start "" /wait dist\EternalTools\EternalTools.exe --autoteste "%TEMP%\eternaltools_autoteste.txt"
type "%TEMP%\eternaltools_autoteste.txt"
echo.
echo  Pronto!  dist\EternalTools\EternalTools.exe
echo  Done!  dist\EternalTools\EternalTools.exe
echo  Dica: clique com o botao direito no EternalTools.exe e escolha "Enviar para > Area de trabalho
echo  (criar atalho)" para abrir o EternalTools direto da Area de Trabalho.
echo  Tip: right-click EternalTools.exe and choose "Send to > Desktop" to open it from the Desktop.
explorer dist\EternalTools
echo.
pause
exit /b 0

:erro
echo.
echo  Deu erro. Copie o texto acima para pedir ajuda.
echo  Something went wrong. Copy the text above to ask for help.
echo.
pause
exit /b 1
