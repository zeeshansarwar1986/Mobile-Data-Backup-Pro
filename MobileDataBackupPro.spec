# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

datas = [
    ('installer/assets/app_icon.png', 'installer/assets'),
    ('installer/assets/app_icon.ico', 'installer/assets'),
    ('desktop/translations', 'desktop/translations'),
    ('desktop/database/migrations', 'desktop/database/migrations'),
    ('docs', 'docs'),
    ('README.md', '.'),
    ('LICENSE', '.'),
    ('pyproject.toml', '.'),
    ('requirements.txt', '.'),
]

apk_path = Path('android_companion/app/build/outputs/apk/debug/app-debug.apk')
if apk_path.exists():
    datas.append((str(apk_path), 'android_companion/app/build/outputs/apk/debug'))
if Path('platform-tools').exists():
    datas.append(('platform-tools', 'platform-tools'))

a = Analysis(
    ['desktop/main.py'],
    pathex=['.'],
    binaries=[],
    datas=datas,
    hiddenimports=['PySide6', 'cryptography', 'reportlab', 'sqlite3'],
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
    name='MobileDataBackupPro',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon='installer/assets/app_icon.ico',
    version='installer/version_info.txt',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='MobileDataBackupPro',
)
