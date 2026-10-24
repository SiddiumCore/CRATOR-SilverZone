---
type: runbook
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-23
tags: [crator, runbook/setup, recovery]
---

# Recreate CRATOR from scratch

How to rebuild the whole working setup on a new Windows PC from GitHub plus the owner's offline secrets, and what
cannot be rebuilt from the repository. Atlas wrote this note unasked on 23 October 2026; reviewed and corrected with
the owner's approval on 2026-10-24. The tool and environment versions were read on the owner's PC on
23 October and read again on 24 October 2026 (they matched; MSVC, the exact Inno Setup version and the Mac
environments were not re-read). Detailed procedures stay in their canonical notes; this note links to them.

Heavy steps (release builds, benchmarks, model training) need the owner's go first
([[Knowledge/CRATOR/00_Governance/Owner Rules and Definition of Done|Owner Rules]]).

## 1. What exists where

| Piece | Where it lives | Notes |
| --- | --- | --- |
| Source code and this vault | Private GitHub `https://github.com/SiddiumCore/OMR`, branch `launch` | One folder per computer: Windows `D:\AI_Models\OMR_CRATOR_GENERIC_MODE\OMR_launch`, Mac `~/Documents/OMR_CRATOR_GENERIC_MODE/OMR_launch`. Old `main` and the v1.x releases stay untouched. |
| Published releases | Public GitHub `SiddiumCore/CRATOR-releases` | v2.0.0 (latest): Windows installer and ZIP, Mac ZIP, signed `release.json` |
| Website | Cloudflare Worker `crator-site` (static assets) on `https://crator.eleway.in`, built from `website/` | Test copy `crator-site-staging` on workers.dev |
| Licence server and admin | Cloudflare Worker `crator-licence` with D1 `crator-licence`, hosts `crator-api.eleway.in` and `crator-admin.eleway.in` (Cloudflare Access) | Built from `licensing/worker/`; staging copy `crator-licence-staging` |
| Google Sheet mirror | Apps Script `licensing/sheets/CRATOR_Admin_Sync.gs` in the owner's Google account | Setup: `licensing/sheets/README.md` |
| Domain `eleway.in` | Registrar GoDaddy (IANA id 146); DNS on Cloudflare (`achiel` and `irena.ns.cloudflare.com`) | Checked through the `.in` RDAP service on 23 October 2026: **expires 23 January 2027**. The website, licence API and admin all depend on it. |
| Film and tutorial | Sibling folders `CRATOR_Film` and `CRATOR_Tutorial` next to `OMR_launch` | Not in git; see [[Knowledge/CRATOR/07_Reference/Workspace and Local Files|Workspace and Local Files]] |
| Local-only files | Git-ignored files inside `OMR_launch` | Listed in [[Knowledge/CRATOR/07_Reference/Workspace and Local Files|Workspace and Local Files]]; they need the owner's own backup |

## 2. Tools (Windows)

| Tool | Version in use | Used for |
| --- | --- | --- |
| Git and GitHub CLI `gh` | gh 2.96.0, logged in as `SiddiumCore` (keyring) | Clone, pull, push; `Publish-CRATOR.ps1` needs `gh auth status` |
| Miniconda | conda 25.5.1 | The Python environments below |
| Node.js and npm | v24.11.0, npm 11.6.1 | `web/`, `website/`, `licensing/worker/` (Wrangler through `npx`) |
| MSVC 2022 | latest | Nuitka release compile |
| Inno Setup | 7.1.0 at `%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe` | Windows installer |
| Codex CLI | 0.161.0, ChatGPT login in `~/.codex` | Delegated coding (`gpt-6.1-sol`) |
| bun, ffmpeg | bun 1.4.2, ffmpeg 2025-12-10 build | Film and tutorial only |
| Obsidian (optional) | core plugins only | Open the repository root as the vault ([[Knowledge/CRATOR/00_Governance/Obsidian and LLM Guide|Obsidian and LLM Guide]]) |
| Microsoft Access Database Engine (optional) | | `.accdb` export on Windows; release smoke `-RequireAccess` only on such a host |

Atlas (Hermes) sessions only, not CRATOR itself: the Git that ships inside Hermes uses a GUI credential picker
(`credential.helper=helper-selector`), which opens a window. For unattended pulls use the GitHub CLI login instead:
`git -c credential.helper= -c "credential.helper=!gh auth git-credential" pull --ff-only` with `GIT_TERMINAL_PROMPT=0`.

## 3. Get the code

Only when `OMR_launch` does not exist on this computer (otherwise pull; never a second folder):

```powershell
cd D:\AI_Models\OMR_CRATOR_GENERIC_MODE
git clone https://github.com/SiddiumCore/OMR OMR_launch
cd OMR_launch; git switch launch
```

Then restore the local-only files from the owner's backup (at least `gemini_config.json` if he wants AI handwriting in
development; never commit it).

## 4. Conda environments

| Env | Python | Purpose | Create |
| --- | --- | --- | --- |
| `omr` | 3.10.19 | Development, the agent, every test, Guide, website and tooling scripts. Release tooling must leave it untouched. | `conda create -n omr python=3.10`, then `pip install -r requirements.dev.txt` (it includes `requirements.txt`), plus the test and tool extras below |
| `crator_build` | 3.10.22 conda-forge `hc20f281_0_cpython` | Windows release compile only (Nuitka 4.2.2). **Activate it before compiling**, or `ffi-8.dll` goes missing. | `.\build\nuitka\make_build_env.ps1` (uses `build/nuitka/conda-win-64.txt` and `requirements-build.txt`; refuses to repair a differing env) |
| `crator_train` | 3.11.17 | GPU training of the handwriting and boxed-character readers (see below). Not used by the app, the tests or the release. | See below |
| `crator_mac`, `crator_mac_test` | 3.10.22 conda-forge | Mac release build and Mac tests (on the Mac only) | `macos/release/make_build_env.sh` (`macos/PACKAGING.md`) |

**`omr` extras not in the requirements files** (installed on the owner's PC, needed by tests and tools):
`jsonschema` (tests), `playwright` (browser tests and Guide screenshots; then `python -m playwright install chromium`),
`scikit-image`, `scipy`, `pytest-asyncio`, `pytest-mock`. The env also carries a CPU-only `torch 2.9.1` and the
`google-generativeai` client. Versions on 23 October 2026: `pip list` in that env is the reference until a lock file
exists ([[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]]).

**`crator_train`** (created 7 October 2026, 22:23 IST, with `conda create -p C:/Users/Siddh/.conda/envs/crator_train python=3.11`):

- Packages: `torch 2.10.0+cu130`, `torchvision 0.25.0+cu130` (CUDA 13.0 wheels for the RTX 4060), `onnx 1.23.2`,
  `onnx2torch 1.5.15`, `onnxruntime 1.30.0`, `opencv-python-headless 5.0.0.93`, `numpy 2.4.6`, `pandas 3.0.6`,
  `pillow 12.3.0`, `rich 15.0.0` and their dependencies.
- Recreate: `conda create -n crator_train python=3.11`, then
  `pip install torch==2.10.0 torchvision==0.25.0 --index-url https://download.pytorch.org/whl/cu130` (index checked
  on 23 October 2026: it serves `torch-2.10.0+cu130-cp311-cp311-win_amd64.whl`), then
  `pip install onnx onnx2torch onnxruntime opencv-python-headless pandas pillow rich`.
- Used for the 7 to 8 October 2026 training of the handwriting readers on the owner's sheets (a CRNN line reader, a
  fine-tuned PP-OCR, fine-tuned digit models). Nothing shipped: the new models were not better everywhere
  ([[Current_Progress]], "Training the handwriting readers"). The training data and its scripts were deleted on
  15 October 2026; retraining is not planned for a long time.
- In the repository: `src/tools/train_icr.py`, `train_icr_ensemble.py`, `train_icr_styles.py` train the shipped
  boxed-character models (their docstrings say the shipped models were trained with torch 2.9.1+cu130 on the RTX
  4060). They need a CUDA torch with `onnx`, so `crator_train` is the env to try first; no record shows them run
  there. Training loads the GPU and the PC: ask the owner first.

## 5. Node parts

```powershell
cd web; npm ci; npx tsc --noEmit -p .; npm run build        # then mirror web/dist to docs, keep docs/contact_info_extraction_plan.md
npm ci --prefix website --ignore-scripts --no-audit --no-fund
cd licensing/worker; npm ci; npm test; npm run typecheck
```

## 6. Run, test and build

- Run from source: `conda run -n omr python -m agent.run_server` (agent on `127.0.0.1:5757`, the owner's own port;
  `CRATOR_AGENT_PORT` in `agent/config.py` selects another one, and agents' tests never use 5757). UI with hot
  reload: `cd web; npm run dev`.
- Light checks: `conda run -n omr python -m compileall -q agent src`, `npx tsc --noEmit -p .` in `web/`,
  `node tools/guide/check_content.mjs`, `python tools/check_readability.py`.
- Full suite (about 11,290 tests): `conda run -n omr python -m pytest -q tests` with `--junitxml`.
- UI testing against a real agent with demo data: `tools/guide/dev_agent.py` and Vite
  ([[Knowledge/CRATOR/04_Runbooks/In-app Guide Authoring|In-app Guide Authoring]]).
- Gates, speed measurement and release:
  [[Knowledge/CRATOR/04_Runbooks/Test and Release Gates|Test and Release Gates]],
  [[Knowledge/CRATOR/04_Runbooks/Windows Development and Release|Windows Development and Release]],
  `build/nuitka/README.md`, [[Knowledge/CRATOR/04_Runbooks/Safe Cleanup|Safe Cleanup]],
  [[Knowledge/CRATOR/04_Runbooks/macOS Development and Release|macOS Development and Release]].
- Website and licence server: `website/README.md`, `licensing/worker/README.md`,
  [[Knowledge/CRATOR/04_Runbooks/Shop Go-live|Shop Go-live]].

## 7. External services and accounts

Credential names and locations (never values):
[[Knowledge/CRATOR/07_Reference/Configuration and Secrets|Configuration and Secrets]].

| Service | Used for | Login |
| --- | --- | --- |
| GitHub (`SiddiumCore`) | Source, releases | Owner's `gh` login |
| Cloudflare | Workers, D1, Access, DNS for `eleway.in` (workers.dev subdomain `siddharthkandwal-work`) | Owner's Wrangler login |
| GoDaddy | Registrar of `eleway.in` | Owner |
| Google | Access login for the admin (OAuth client in the owner's Google Cloud project), the Sheet and its Apps Script, Gemini API (paid, only on request) | Owner |
| Cashfree | Payment gateway (sandbox in use; production closed; whether the production keys are set is unverified: [[Knowledge/CRATOR/01_Current/Open Questions\|Open Questions]]) | Owner's merchant account |
| Resend | Licence e-mails (account not yet created) | Owner |
| OpenAI Codex | Delegated coding | Owner's ChatGPT login |

Who can recover each account if a login is lost is not recorded:
[[Knowledge/CRATOR/01_Current/Open Questions|Open Questions]].

## 8. Data folders

- In the repository: `inputs/` (the two baseline sheets), `samples/` (sample designs), `templates/library/`
  (built-ins, including `olympiad-50`), `tests/fixtures/ebsr/` (blurred EBSR sheets).
- The owner's real batches (read-only, outside the repository, never copied in): `C:\Users\Siddh\Downloads\Test\`
  (for example `EBSR002`, `Input`, `Output`). Batch sizes used in measurements: EBSR002 1,289, EBSR125 447,
  RBSR018 543, EBJR002 403 sheets ([[Current_Progress]]). On a new PC they come only from the owner.
- The website's 5,000-sheet synthetic speed batch (`website/SPEED.md`) and its generator `anonymous_generator.py`
  are in the git-ignored `website/.test-runtime/visual-demo/`, on the Windows PC only.
- An installed app keeps its data in `%APPDATA%\CRATOR` and `%LOCALAPPDATA%\CRATOR` (Mac:
  `~/Library/Application Support/CRATOR/UserData`).

## 9. Not in the repository (rebuild when needed)

These lived in old session scratchpads or were deleted, so they cannot be restored from GitHub:

- The shared Codex rules file `codex/launch_rules.md`: not in git. On 24 October 2026 it was still in the scratchpad
  of Claude Code session `f1d94ca4` under `%LOCALAPPDATA%\Temp\claude\` (a temporary folder). If that copy is gone,
  rebuild it from the Owner Rules note.
- The reading-validation scripts `marks/gen_study.py`, `gen_ringaudit.py`, `gen_crops.py`, `v2_blank.py` (old against
  new engines on many designs): rewrite them for the next reading change.
- `dev_agent_port.py` and the Vite helpers: replaced by `tools/guide/dev_agent.py` in the repository.
- The shop's legal-text drafts `shop_legal_drafts.md` (17 October 2026): not in git; on 24 October 2026 still in the
  same temporary scratchpad. If that copy is gone, re-derive them before go-live.
- The round-4 website test scripts: partly in the git-ignored `website/.test-runtime/`.
- The handwriting training data and its preparation scripts: deleted by the owner on 15 October 2026.
- The CRATOR film's American-voice v2 project files were not kept (only the rendered film in `CRATOR_Film/out/`).
