# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

PROJECT_ROOT = Path(SPECPATH).resolve()

a = Analysis(
    ["main.py"],
    pathex=[str(Path(SPECPATH))],
    binaries=[],
    datas=[
        (str(PROJECT_ROOT / "assets" / "StyreneB-Regular.otf"), "assets"),
        (str(PROJECT_ROOT / "assets" / "TiemposText-400-Regular.otf"), "assets"),
        (str(PROJECT_ROOT / "assets" / "DejaVuSansMono.ttf"), "assets"),
        (str(PROJECT_ROOT / "assets" / "logo_80.png"), "assets"),
        (str(PROJECT_ROOT / "tools" / "claudepix_data"), "tools/claudepix_data"),
    ],
    hiddenimports=["PIL._tkinter_finder", "pystray._win32"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Clawdmeter",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[str(PROJECT_ROOT / "assets" / "clawdmeter.ico")],
)
