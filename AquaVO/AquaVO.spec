# PyInstaller spec - builds "dist/WSP VO Management System/WSP VO Management System.exe" (one-folder, windowed)
# -*- mode: python ; coding: utf-8 -*-

EXCLUDES = [
    "numpy", "pandas", "matplotlib", "tkinter", "PIL", "scipy", "IPython", "pytest",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtQuickWidgets",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtMultimedia", "PySide6.QtPdf",
    "PySide6.QtPdfWidgets", "PySide6.QtNetwork", "PySide6.QtSql", "PySide6.QtTest",
    "PySide6.QtBluetooth", "PySide6.QtPositioning", "PySide6.QtLocation", "PySide6.QtDataVisualization",
    "PySide6.QtGraphs", "PySide6.QtSerialPort", "PySide6.QtDesigner", "PySide6.QtHelp",
    "PySide6.QtOpenGL", "PySide6.QtSvg", "PySide6.QtXml",
]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=[("assets/AquaVO.ico", "assets")],
    hiddenimports=["PySide6.QtCharts", "PySide6.QtPrintSupport"],
    excludes=EXCLUDES,
    noarchive=False,
)

# Drop large Qt pieces the program never uses (software OpenGL, QML/Quick, PDF, translations)
DROP = ("opengl32sw.dll", "qt6pdf", "qpdf.dll", "qt6quick", "qt6qml", "qt6virtualkeyboard",
        "qtvirtualkeyboard", "qt6network")


def _keep(entry):
    name = entry[0].replace("\\", "/").lower()
    if "/translations/" in name and not name.endswith(("qtbase_en.qm",)):
        return False
    return not any(d in name.rsplit("/", 1)[-1] for d in DROP)


a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="WSP VO Management System",
    console=False,
    icon="assets/AquaVO.ico",
    version="version_info.txt",
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="WSP VO Management System")

