# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs
)

block_cipher = None

project_dir = Path(SPECPATH)

# Collect Kivy dependencies, resources and hidden imports.
kivy_datas = collect_data_files('kivy')
kivy_binaries = collect_dynamic_libs('kivy')

kivy_hiddenimports = [
    'kivy.core.window.window_sdl2',
    'kivy.core.audio.audio_sdl2',
    'kivy.core.text.text_sdl2',
    'kivy.core.image.img_sdl2',
    'kivy.graphics',
    'kivy.graphics.cgl_backend',
    'kivy.graphics.cgl_backend.cgl_sdl2',
    'kivy.graphics.cgl_backend.cgl_gl'
]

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
