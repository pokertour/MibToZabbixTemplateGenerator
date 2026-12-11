# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

root = Path(SPECPATH)
metadata = []
for package in ['PySide6-Essentials', 'shiboken6', 'PyYAML', 'pysnmp', 'pyasn1', 'cryptography', 'cffi', 'pycparser']:
    metadata += copy_metadata(package)
a = Analysis(
    [str(root / 'main.py')],
    pathex=[str(root)],
    binaries=[],
    datas=[(str(root / 'mibstudio' / 'assets'), 'mibstudio/assets')]
          + collect_data_files('pysnmp') + metadata,
    # PySNMP dynamically loads transports, ASN.1 MIBs and v3 crypto providers.
    hiddenimports=collect_submodules('pysnmp') + collect_submodules('cryptography'),
    hookspath=[],
    runtime_hooks=[],
    excludes=['tkinter', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets',
              'PySide6.QtQml', 'PySide6.QtQuick'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name='MibToZabbixTemplateGenerator',
    debug=False, strip=False, upx=False, console=False,
)
