# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

# The agent now also runs the generic engine in-process (template quick tests,
# calibration, drawer vision), the evaluation module (Excel/PDF reports) and the
# sheet designer (reportlab PDF + pypdfium2 rasterising). Lazy imports inside
# functions are found by PyInstaller's bytecode scan; the collect_* calls below
# cover packages with data files or native libraries.
extra_datas = [('web/dist', 'ui'), ('templates', 'templates'),
               ('legal', 'legal'), ('licensing/schema/telemetry.v1.json', 'licensing/schema')]
if Path('src/generic/models').is_dir():
    extra_datas.append(('src/generic/models', 'src/generic/models'))
extra_datas += collect_data_files('reportlab')
extra_datas += collect_data_files('pypdfium2')
extra_binaries = collect_dynamic_libs('pypdfium2_raw') + collect_dynamic_libs('zxingcpp')
# reportlab builds its barcode widgets by exec'ing import strings when the
# package loads (any Code 128 / QR use imports code39, code93, usps, ...):
# invisible to the bytecode scan, so bundle every barcode module. A designer
# layout once failed on a client PC: "No module named
# 'reportlab.graphics.barcode.code93'". `CRATOR.exe --self-test` checks this.
extra_hidden = collect_submodules('reportlab.graphics.barcode')
try:
    import onnxruntime  # noqa: F401  (offline handwriting in template tests / run checks)

    extra_binaries += collect_dynamic_libs('onnxruntime')
    extra_hidden += collect_submodules('onnxruntime.capi')
except ImportError:
    pass

a = Analysis(
    ['agent\\run_server.py'],
    pathex=[],
    binaries=extra_binaries,
    datas=extra_datas,
    hiddenimports=collect_submodules('src.engine') + collect_submodules('src.generic') + collect_submodules('src.design') + collect_submodules('src.scoring') + collect_submodules('src.drawer') + extra_hidden + [
        'zxingcpp',
        'xlsxwriter',
        'openpyxl',
        'pypdfium2',
        'matplotlib.backends.backend_agg',
        'uvicorn',
        'uvicorn.config',
        'uvicorn.main',
        'uvicorn.server',
        'uvicorn.supervisors',
        'uvicorn.supervisors.statreload',
        'uvicorn.workers',
        'click',
        'fastapi',
        'starlette.applications',
        'starlette.routing',
        'starlette.responses',
        'starlette.middleware',
        'starlette.middleware.cors',
        'win32cred',
        'pywintypes',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # The local agent serves the UI, launches the runner EXE, handles
        # folder picking, JPG compression, file checks, and template preview.
        # These ML/GPU/scientific extras are present in the conda env but are
        # not used by the agent path; excluding them keeps CRATOR.exe small.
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
    name='CRATOR',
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
