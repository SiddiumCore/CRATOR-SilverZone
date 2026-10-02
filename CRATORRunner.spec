# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import pyzbar
from PyInstaller.utils.hooks import collect_submodules

pyzbar_dir = Path(pyzbar.__file__).resolve().parent
pyzbar_binaries = []
for dll_name in ("libiconv.dll", "libzbar-64.dll"):
    dll_path = pyzbar_dir / dll_name
    if dll_path.exists():
        pyzbar_binaries.append((str(dll_path), "pyzbar"))

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=pyzbar_binaries,
    datas=[],
    hiddenimports=collect_submodules('win32com') + [
        'pythoncom',
        'pywintypes',
        'win32timezone',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # The OMR runner uses OpenCV, pandas, matplotlib, pyzbar, and Access
        # COM support. These optional ML/GPU/test packages are present in the
        # build environment but are not part of CRATOR's runtime path.
        'cupy',
        'cupyx',
        'scipy',
        'skimage',
        'sklearn',
        'tensorflow',
        'torch',
        'torchaudio',
        'torchvision',
        'transformers',
        'IPython',
        'jupyter',
        'notebook',
        'pytest',
    ],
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
    name='CRATORRunner',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    icon='web\\public\\icon.ico',
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
