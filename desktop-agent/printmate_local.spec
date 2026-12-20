# -*- mode: python ; coding: utf-8 -*-
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

_BACKEND_DIR = Path(SPECPATH).resolve().parent / 'backend'
if not (_BACKEND_DIR / 'app' / 'main.py').is_file():
    raise SystemExit(f'backend not found at {_BACKEND_DIR}')
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

_app_modules = collect_submodules('app')
if 'app.main' not in _app_modules:
    raise SystemExit('backend package app was not collected - check _BACKEND_DIR')

hiddenimports = (
    [
        'app',
        'app.main',
        'app.core.config',
        'app.core.spa',
        'app.core.logging',
        'app.services.embedded_agent',
        'win32print',
        'win32ui',
        'win32gui',
        'win32con',
        'win32timezone',
        'win32event',
        'win32api',
        'winerror',
        'PIL.ImageWin',
        'PIL.ImageDraw',
        'PIL.ImageFont',
        'PIL.ImageTk',
        'qrcode',
        'qrcode.image.pil',
        'fitz',
        'pymupdf',
        'tkinter',
        'tkinter.ttk',
        'tkinter.messagebox',
        'tkinter.filedialog',
        'pystray',
        'pystray._win32',
        'app_paths',
        'app_config',
        'app_logging',
        'app_single_instance',
        'app_net',
        'app_qr',
        'ui.app',
        'ui.qr_window',
        'ui.setup_wizard',
        'ui.tray',
    ]
    + _app_modules
    + collect_submodules('uvicorn')
    + collect_submodules('agent')
    + collect_submodules('printing')
    + collect_submodules('communication')
    + collect_submodules('pdf')
)

a = Analysis(
    ['main.py'],
    pathex=['.', '../backend'],
    binaries=[],
    datas=[('assets', 'assets'), ('frontend_dist', 'frontend_dist')],
    hiddenimports=hiddenimports,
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
    [],
    exclude_binaries=True,
    name='PrintMate',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon='assets/printmate.ico',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='PrintMate',
)
