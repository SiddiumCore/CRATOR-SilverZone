# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import pyzbar
from PyInstaller.utils.hooks import collect_dynamic_libs, collect_submodules

pyzbar_dir = Path(pyzbar.__file__).resolve().parent
pyzbar_binaries = []
for dll_name in ("libiconv.dll", "libzbar-64.dll"):
    dll_path = pyzbar_dir / dll_name
    if dll_path.exists():
        pyzbar_binaries.append((str(dll_path), "pyzbar"))

# Generic runner: zone barcodes/QR (zxing-cpp), boxed ICR (cv2.dnn models in
# src/generic/models), local handwriting (onnxruntime, optional), xlsxwriter
# exports. The hybrid process pool uses multiprocessing spawn; main.py calls
# multiprocessing.freeze_support() so frozen workers start correctly.
runner_datas = [('legal', 'legal'), ('licensing/schema/telemetry.v1.json', 'licensing/schema')]
if Path('src/generic/models').is_dir():
    runner_datas.append(('src/generic/models', 'src/generic/models'))
runner_binaries = pyzbar_binaries + collect_dynamic_libs('zxingcpp')
runner_hidden = collect_submodules('src.engine') + collect_submodules('src.generic') + ['zxingcpp', 'xlsxwriter']
try:
    import onnxruntime  # noqa: F401  (optional: local handwriting reader)

    runner_binaries += collect_dynamic_libs('onnxruntime')
    runner_hidden += collect_submodules('onnxruntime.capi')
except ImportError:
    pass

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=runner_binaries,
    datas=runner_datas,
    hiddenimports=collect_submodules('win32com') + runner_hidden + [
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
