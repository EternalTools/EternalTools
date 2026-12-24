# -*- mode: python ; coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# EternalTools.spec - receita do PyInstaller para gerar o EternalTools como programa (sem precisar de Python).
#
#   pyinstaller EternalTools.spec --noconfirm --clean     ->  dist\EternalTools\EternalTools.exe
#
# No Windows basta dar dois cliques em Gerar_EXE.bat. A pasta "sons" vai junto (efeitos e musica). O QtMultimedia
# e necessario (e o que toca os sons); o numpy nao (so o gerar_sons.py usa, e ele nao vai no .exe).
import sys

ICONE = "EternalTools.ico" if sys.platform == "win32" else None

# Partes do Qt que o EternalTools nao usa (deixam o programa muito maior sem servir para nada)
QT_QUE_NAO_USA = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtWebChannel",
    "PySide6.QtWebSockets", "PySide6.QtWebView", "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic", "PySide6.Qt3DAnimation", "PySide6.Qt3DExtras", "PySide6.QtQuick", "PySide6.QtQuickWidgets",
    "PySide6.QtQuickControls2", "PySide6.QtQml", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtGraphs", "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtSql", "PySide6.QtTest",
    "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtDesigner",
    "PySide6.QtHelp", "PySide6.QtLocation", "PySide6.QtPositioning", "PySide6.QtRemoteObjects",
    "PySide6.QtScxml", "PySide6.QtSpatialAudio", "PySide6.QtTextToSpeech", "PySide6.QtVirtualKeyboard",
    "PySide6.QtHttpServer", "PySide6.QtStateMachine", "PySide6.QtUiTools", "PySide6.QtXml",
    "PySide6.QtMultimediaWidgets", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
]

a = Analysis(
    ["EternalTools_gui.py"],
    pathex=["."],
    binaries=[],
    datas=[("icone.png", "."), ("sons", "sons"), ("icones", "icones"), ("LICENSE", "."),
           ("README.md", "."), ("README.pt-BR.md", "."), ("CHANGELOG.md", ".")],
    hiddenimports=["EternalTools_idioma", "EternalTools_en", "EternalTools_core", "EternalTools_arte", "EternalTools_ui",
                   "EternalTools_publicar", "EternalTools_github", "EternalTools_loja", "EternalTools_instalar",
                   "certifi", "PySide6.QtMultimedia"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "scipy", "pandas", "numpy", "IPython", "pytest", "PIL"] + QT_QUE_NAO_USA,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="EternalTools", debug=False, strip=False, upx=False,
          console=False, icon=ICONE)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="EternalTools")
