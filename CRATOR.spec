# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['agent\\run_server.py'],
    pathex=[],
    binaries=[],
    datas=[('web/dist', 'ui'), ('templates', 'templates')],
    hiddenimports=[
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
