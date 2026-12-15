# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
from PyInstaller.utils.hooks import collect_all

block_cipher = None

project_dir = Path(SPECPATH)

# Collect Kivy dependencies, resources and hidden imports.
kivy_datas, kivy_binaries, kivy_hiddenimports = collect_all('kivy')

# Application resources.
app_datas = [
    (str(project_dir / 'Concerto.kv'), '.'),
    (str(project_dir / 'ui'), 'ui'),
    (str(project_dir / 'res'), 'res'),
]

a = Analysis(
    [str(project_dir / 'concerto.py')],
    pathex=[str(project_dir)],

    binaries=kivy_binaries,

    datas=kivy_datas + app_datas,

    hiddenimports=kivy_hiddenimports,

    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],

    excludes=[
        'winreg',
        'winpty',
        'pywinpty',
    ],

    noarchive=False,
    optimize=0,
)

pyz = PYZ(
    a.pure,
    a.zipped_data,
    cipher=block_cipher,
)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],

    name='Concerto',

    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,

    runtime_tmpdir=None,

    console=False,

    disable_windowed_traceback=False,
)
