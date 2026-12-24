@echo off
setlocal
chcp 65001 >nul
title EternalTools
cd /d "%~dp0"

rem  Dois cliques abre a tela inicial do EternalTools.
rem  Esta janela preta fecha sozinha assim que o EternalTools abrir.

for %%F in (EternalTools_gui.py EternalTools_idioma.py EternalTools_en.py EternalTools_core.py EternalTools_arte.py EternalTools_ui.py EternalTools_publicar.py EternalTools_github.py EternalTools_loja.py EternalTools_instalar.py sons\passar.wav) do if not exist "%%F" (
  echo.
  echo  Falta o arquivo: %%F
  echo  Missing file: %%F
  echo  %~dp0
  echo  Coloque todos os arquivos do EternalTools na mesma pasta.
  echo  Put all EternalTools files in the same folder.
  echo.
  pause
  exit /b 1
)

call :procurar
if defined PY goto :run

echo.
echo  Instalando o PySide6 (a parte da janela) - so na primeira vez...
echo  Installing PySide6, the windows library - first time only...
echo.
python -m pip install "PySide6==6.12.0"
if errorlevel 1 py -3 -m pip install "PySide6==6.12.0"
call :procurar
if defined PY goto :run

echo.
echo  Nao consegui instalar. Confira se o Python 3 esta instalado (python.org, marcando
echo  "Add python.exe to PATH") e rode este arquivo de novo.
echo  Could not install. Check that Python 3 is installed, from python.org with "Add python.exe to PATH" checked, and run this file again.
echo.
pause
exit /b 1

:run
rem  pythonw abre sem deixar esta janela preta aberta
if "%PY%"=="python" (
  where pythonw >nul 2>&1 && (start "" pythonw EternalTools_gui.py & exit /b 0)
)
if "%PY%"=="py -3" (
  where pyw >nul 2>&1 && (start "" pyw -3 EternalTools_gui.py & exit /b 0)
)
%PY% EternalTools_gui.py
if errorlevel 1 pause
exit /b

:procurar
set "PY="
python -c "import PySide6.QtMultimedia" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY exit /b 0
py -3 -c "import PySide6.QtMultimedia" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
exit /b 0
