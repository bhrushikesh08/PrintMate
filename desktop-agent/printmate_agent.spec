# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['main.py'],
    pathex=['.'],
    binaries=[],
    datas=[],
    hiddenimports=[
        'win32print',
        'win32ui',
        'win32gui',
        'win32con',
        'win32timezone',
        'PIL.ImageWin',
        'fitz',
        'pymupdf',
        'tkinter',
        'tkinter.ttk',
        'tkinter.messagebox',
        'ui.app',
        'printing.windows_provider',
        'printing.mock_provider',
        'agent.startup',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PrintMateAgent',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
)
