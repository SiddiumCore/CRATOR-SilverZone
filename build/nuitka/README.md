# Windows v2 release builds

Run from the `launch` worktree with conda, Node/npm and MSVC 2022 installed:

```powershell
.\build\nuitka\make_build_env.ps1
.\build\nuitka\build_release.ps1 -Test -Entitlement paid -EvidenceDirectory <evidence-folder>
```

`crator_build` lives in conda's normal environment folder. Python is conda-forge
**3.10.22 `hc20f281_0_cpython`**, AMD64. `conda-win-64.txt` locks native dependencies;
`requirements-build.txt` pins all runtime/transitive packages and Nuitka 4.2.2.
The script checks every direct runtime pin against the untouched `omr` environment,
requires exactly `opencv-python==4.12.0.88`, and refuses to silently repair an existing
environment that differs from the lock. `pyzbar` remains installed to match requirements,
but it and its native libraries are excluded from the compiled release.

Allow about an hour for a first full build on this PC; the timed evidence gives the
actual duration. The first full attempt took 17m32s (15m36s compiling); final cached
2.0.0 steps took 9m12s (7m22s compiling), plus about 8–10s environment verification.
Compilation starts at **below-normal priority with 12 jobs**, using
`--msvc=latest`. This is a standalone multidist build, without onefile or UPX.
The source wrappers are lowercase `crator.py` and `cratorrunner.py`; Nuitka dispatch
on Windows requires this even though the distributed names are uppercase.

The script runs `npm ci` and `npm run build`, stages allow-listed tracked application
sources and resources, sets the build identity, encrypts six model copies, compiles
both entries into one shared dependency tree, builds the stable launcher, and signs
the final payload inventory. The launcher hash and immutable version manifest are
written **before** inventory generation, avoiding hash cycles. It writes the ZIP,
SHA-256 sidecar, a signed TEST feed, and an extracted fresh-install folder in
`dist/nuitka/`. Each step records its timing and separate command log.

The ZIP roots are exactly `CRATOR.exe`, `versions/`, `update-manifest.json`.
`package-<version>/current.json` and `current-<version>.json` are fresh-install pointers;
they are written after ZIP creation. An installer or the smoke harness initializes
this pointer after extraction. Update archives must never overwrite an installed pointer.

`-Test` bakes TEST public keys, channel `test`, local licence API `127.0.0.1:18791`,
site/feed server `127.0.0.1:18790`, and uses only repository TEST release fixtures.
The signed payload marker and signed feed notes say **TEST BUILD: NEVER PUBLISH**.
Frozen TEST builds ignore environment endpoint/key overrides, just as production does;
the loopback feed address is a staged constant available only in channel `test`.

`-Production` requires real public keys and HTTPS service addresses in checked-in
configuration, refuses `test-` ids, and currently stops because keys are not provisioned.
After provisioning, supply `-ReleaseKeyId <kid>` and optionally `-ReleaseKeyFile <encrypted-pem>`;
otherwise it asks for the encrypted release-key path. The signer prompts with `getpass`
for the passphrase. No production signing or publishing is part of TEST acceptance.

Model keys stay in memory and staged source outside the checkout. They never enter
command-line arguments, logs, manifests or reports. The staged metadata file is removed
even on failure. The compiled code necessarily contains the model decryption key.
Never archive the staging source/C build tree as a release. No Gemini config is staged.

Known pitfalls:

- **Activate `crator_build` before compiling.** Directly invoking its Python while base
  is active omits `Library/bin` from Nuitka's DLL search. `_ctypes` then lacks `ffi-8.dll`
  and compiled NumPy aborts. This was the earlier failure; NumPy was not downgraded.
- Keep `--force-dll-dependency-cache-update`: old scans can remember missing DLLs.
  The final payload audit also requires `ffi-8.dll`.
- Preserve the local Dependency Walker 2.2 cache in
  `CRATOR-nuitka/cache/downloads/depends/x86_64/`: `depends22_x64.zip`, `depends.exe`,
  `depends.dll`. Seed a new work directory from the successful local proof's cache.
  The builder pins archive SHA-256
  `35db68a613874a2e8c1422eb0ea7861f825fc71717d46dabf1f249ce9634b4f1`
  and checks extracted helper bytes against it. It refuses missing/different helpers
  before compilation and disables unattended helper downloads.
- The external work directory must be named `CRATOR-nuitka`. Default: the user's short
  normal temp directory. Compilation/cache paths use temporary **R:**, which must be
  free. Long physical temp/prefix paths can defeat SUBST during pip/conda extraction.
- Do not install overlapping OpenCV wheels or change `omr` packages.
- Use `--windows-console-mode=force` with `CREATE_NO_WINDOW` at each launch.
  The GUI bootstrap cannot provide a console for Nuitka's attach mode; that mode
  produced invalid Windows handles when the built agent started a batch. The launcher,
  updater and batch child processes suppress windows while retaining valid redirected
  output and a `DEVNULL` input handle.
- Source/model/API environment overrides cannot grant trust in frozen applications.
  `CRATOR_USER_DATA`, `CRATOR_AGENT_PORT` and `CRATOR_NO_BROWSER=1` isolate smoke runs.
- Nuitka gives `sys.executable` an 8.3 directory alias on Windows. Runner integrity
  checks normalize it to the payload's long path and still reject links before hashing.
  Compiled package discovery also needs the injected module inventory; filesystem
  scans alone see only package shells. The shipped-template check is mandatory.
- Keep production Authenticode signing before inventory signing when it is added.
  Ed25519 TEST signatures do not supply Authenticode or an installer.

Run the archive gates with `agent/smoke_release.ps1` and `agent/smoke_omr_release.ps1`
(free loopback port and evidence directory required). `tools/nuitka/release_gates.py`
provides `initial`, `samples`, `startup`, `speed`, `updates`, and separate `readonly` modes against the
local TEST Worker. Run throughput after compilation and the source suite have stopped.
For update tests, serve the second build's signed `release.json`, `.sig`, and ZIP at
`http://127.0.0.1:18790/releases/`. Source-suite evidence uses JUnit XML.

The installation probe must resolve Nuitka's short executable path as well as the
runner inventory lookup. Full payload verification hashes every file each time,
using four bounded workers with below-normal priority; it does not trust timestamps
or cache an earlier successful verification. Report both the reading timer and the
whole invocation in throughput evidence so preflight cost remains visible.

Current acceptance: seven artifact gates pass. The 300-sheet whole-command median
is 4.832463s built versus 4.347573s source (+11.153%), failing the +2% limit. Reading
is faster (3.780s versus 3.990s). TEST artifacts remain unsuitable for publication;
the speed gate and real-key/installer/Authenticode/clean-VM gates remain unresolved.
