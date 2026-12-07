# -*- mode: python ; coding: utf-8 -*-

import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

block_cipher = None
is_mac = sys.platform == 'darwin'

datas = [
    ('smartnote/assets', 'smartnote/assets'),
]
datas += collect_data_files('latex2mathml')
datas += collect_data_files('docx')

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=[
        'PySide6.QtWebEngineWidgets',
        'PySide6.QtWebEngineCore',
        'PySide6.QtWebChannel',
        'latex2mathml',
        'markdown_it',
        'mdit_py_plugins',
        'bleach',
        'lxml',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

icon_file = 'smartnote/assets/icon.icns' if is_mac else 'smartnote/assets/icon.ico'

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SmartNote',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=not is_mac,
    console=False,
    icon=icon_file,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=not is_mac,
    upx_exclude=[],
    name='SmartNote',
)

if is_mac:
    app = BUNDLE(
        coll,
        name='SmartNote.app',
        icon=icon_file,
        bundle_identifier='com.smartnote.app',
        info_plist={
            'CFBundleName': 'SmartNote',
            'CFBundleDisplayName': 'SmartNote',
            'CFBundleShortVersionString': '1.0.0-beta.1',
            'CFBundleVersion': '1.0.0b1',
            'NSHighResolutionCapable': True,
        },
    )
