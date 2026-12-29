# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['desktop/main.py'],
    pathex=['.'],
    binaries=[],
    datas=[
        ('android_companion/app/build/outputs/apk/debug/app-debug.apk', 'android_companion/app/build/outputs/apk/debug'),
    ],
    hiddenimports=['PySide6', 'cryptography', 'reportlab'],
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
    name='MobileDataBackupPro',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
)
