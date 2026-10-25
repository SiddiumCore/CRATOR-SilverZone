---
type: runbook
status: current
platforms: [windows, macos]
last_verified: 2026-10-09
tags: [crator, runbook/updater]
---

# Update, rollback, and recovery

## Windows v2 source/native test

Use only synthetic TEST installations and existing TEST release keys. Never copy live settings or
student data. No Nuitka build is needed for these tests:

```powershell
& 'C:\Users\Siddh\.conda\envs\omr\python.exe' -m pytest -q `
  tests/test_launcher.py tests/test_versioned_updater.py tests/test_updater.py `
  tests/test_signed_updates.py tests/test_update_attacks.py --junitxml=agent_work/update-v2.xml
& build/launcher/build_launcher.ps1
```

The native tests require MSVC 2022 through `vswhere` and skip when unavailable. They compile a tiny
payload, preserve arguments/working directory, dismiss only their own failure message boxes and
exercise junction refusal and journal recovery. Use free ports; never the owner's port 5757.

For 6b-2b's actual packaged gate:

- Start from a disposable installer-generated v2 root with the unchanged launcher and an initial
  pointer (`previous` may equal `active`). Verify the payload is complete and signed.
- Confirm the strict schema-2 transport and ZIP roots: bootstrap, one version folder, manifest.
  The signed public feed's Windows minimum must be the first v2 release; v1/source requires a download.
- Exercise signed-feed discovery, progress, install-time rights/pause rechecks and IT management.
- Confirm both staging and install-volume incoming verification happen before any new payload runs.
  A differing installed bootstrap hash requires the installer and leaves it untouched.
- Require `/health` status/app/version/build/nonce and `integrity: ok`. Reject an old server or pending
  integrity. Existing smoke scripts can still read the prior health fields.
- Force unhealthy startup: stop the candidate job/tree, restore the old pointer, verify/restart the
  old payload and persist `rolled_back`. User settings/licences/results remain outside both versions.
- Interrupt at `prepared`, `waiting`, pointer replacement, `switched`, process start, `started`,
  `committed`, old-pointer restoration, old restart and `rolled_back`. Start through the stable
  launcher. Nonterminal journal phases select the recorded old pointer; committed selects the new.
- Damage only the disposable pointer and recover using the journal. Test a live installation lock,
  surviving runner/evaluation/handwriting children, sharing failures and disk-full journal failures.
- After commit retain current and previous known-good. Locked obsolete versions can remain. Do not
  delete a live payload or follow a junction while cleaning abandoned incoming/staging folders.

If recovery fails, retain `current.json` and `update-state.json` for diagnosis and reinstall from the
website. Do not select a folder by its timestamp or manually delete the journal to force an update.
If rollback is reported, inspect status/logs, correct the release and increment its version.
Publishing remains an owner action.

## macOS assisted update test

- Use a genuinely newer disposable version/feed; a check where latest equals
  installed verifies discovery but cannot prove download/open/replacement.
- Confirm release check selects signed `CRATOR-<version>-mac-arm64.zip` and verifies declared metadata/download.
- Confirm UI clearly says replacement is manual.
- Quit the old app, replace the complete `CRATOR.app`, and start the new app.
- Confirm exact version, Application Support resources, templates, outputs, and Keychain credentials remain available.
- Do not modify individual files inside a signed bundle or remove quarantine as an update strategy.

Automatic Mac update/rollback remains future work. The assisted path is not a
public-release pass until a Developer-ID-signed/notarized replacement has been
tested on a clean Mac and the production Keychain credential survives. See
[[Knowledge/CRATOR/03_Architecture/Updater Architecture|Updater Architecture]].

## Owner release steps (phase 5)

1. In phase 8, create public **SiddiumCore/CRATOR-releases** as a releases-only repository.
   Keep source and build work in the private repo. Do **not** turn on GitHub release immutability before both
   platforms are in a release: Windows publishes first (`build/nuitka/Publish-CRATOR.ps1`, marked latest) and the
   Mac adds its files and the re-signed `release.json` to the same release afterwards (`macos/PACKAGING.md`), which
   GitHub refuses on an immutable release. Corrected 25 October 2026; that day the repository's immutable-releases
   setting was off and v2.0.0 reported `"immutable": false`.
2. On the owner's offline machine, generate current and backup release keys into a folder **outside
   every repository**. Never run this step with production keys in a development/test session:

   ```powershell
   python licensing/tools/release_keys.py `
     --output E:\CRATOR-release-keys `
     --current-kid rel-2026-a --backup-kid rel-2026-b
   ```

   Enter the passphrase twice. The tool writes encrypted Ed25519 PKCS8 PEM private keys using
   `BestAvailableEncryption`, refuses the repository path and refuses overwriting keys. Store
   passphrases and offline backups securely. Paste only the printed kids/public keys into
   `src/licensing/keys.py`'s `RELEASE_PUBLIC_KEYS`. Ship both keys; keep the backup private key offline.
3. Set build version, `RELEASE_DATE`, `ENTITLEMENT`, enforced licensing and production public keys.
   Build/test the Windows package and, when available, the signed/notarized Mac package. ZIP names:
   `CRATOR-<version>-win-x64.zip` and `CRATOR-<version>-mac-arm64.zip`. Finish the release gates first.
4. Put release notes in a UTF-8 plain-text file. Compute/sign the manifest locally:

   ```powershell
   python licensing/tools/sign_release.py `
     --key E:\CRATOR-release-keys\rel-2026-a.pem --kid rel-2026-a `
     --version 2.0.1 --date 2026-10-09 --min-version 2.0.0 `
     --entitlement free --notes release-notes.txt `
     --win-x64 CRATOR-2.0.1-win-x64.zip --output release.json
   ```

   Add `--mac-arm64 CRATOR-2.0.1-mac-arm64.zip` when ready. Version defaults to `agent/version.py`;
   `--min-version` is required explicitly (the first Windows v2 version for Windows releases). Choose the date/entitlement deliberately;
   paid coverage is through **23:59:59 UTC of that date**. The tool computes sizes/hashes, signs the
   exact UTF-8 bytes using the encrypted key (passphrase via getpass), and verifies against keys.py.
   TEST kids require `--allow-test-keys` plus source TEST-key loading; never use that option for a release.
5. Phase 6 can sign an existing integrity list without reserializing it, using the same key and scheme:

   ```powershell
   python licensing/tools/sign_release.py --manifest CRATOR_Files/integrity.json --key E:\CRATOR-release-keys\rel-2026-a.pem
   ```

   The existing JSON must contain its `kid`; include the resulting `integrity.json.sig` in the build.
6. Create a draft stable release tagged `v<version>` in **SiddiumCore/CRATOR-releases**. Upload
   `release.json`, `release.json.sig`, and every versioned ZIP listed in the manifest. Also upload
   **byte-identical copies** as `CRATOR.zip` (Windows) and `CRATOR-macOS-arm64.zip` (Mac).
   Those aliases serve website/connection-help latest links; the updater uses the signed versioned names.
   The signer prints these exact upload steps. Check that all assets exist before publishing as latest.
7. Publish the stable release. Never change any bytes under an existing version/tag, except `release.json` and
   `release.json.sig` when the Mac adds its entry (the Windows entry stays byte for byte).
   Keep **every covered older version downloadable**: schools without renewal may need one.
   Test an actual update and a forced rollback in a disposable install. Verify an uncovered paid
   licence makes **no ZIP request**, a demo can download, and both lab-mode switches make no requests.
8. To pause a release, use the licence server's release policy so signed renewed leases contain its
   version in `blockedVersions`. Clients refuse it at check and again before download/install.
   Offline clients learn a pause when their signed licence refreshes; this is not an immediate revocation.
   Publish corrected bytes under a **new version**, never rewrite the paused release.

## Implemented release schema and trust limits

Exact fields (missing/extra/duplicate fields are refused):

```json
{
  "v": 1,
  "kid": "rel-2026-a",
  "version": "2.0.1",
  "date": "2026-10-09",
  "minVersion": "2.0.0",
  "channel": "stable",
  "entitlement": "free",
  "notes": "Plain-text release notes",
  "assets": [
    {
      "platform": "win-x64",
      "name": "CRATOR-2.0.1-win-x64.zip",
      "size": 123456,
      "sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    }
  ]
}
```

Manifest: at most 64 KiB; signature file: at most 128 bytes (unpadded base64url Ed25519 signature,
optional surrounding whitespace/newline). `v` is integer 1, never boolean; `kid` is 1?64 ASCII
letters/digits/underscores/hyphens. Versions are strict X.Y.Z without prefixes/leading zeroes,
at most 32 characters, and minVersion cannot exceed version. Date is a real YYYY-MM-DD.
Channel is exactly stable; entitlement is exactly free or paid. Notes are a string of at most
16,384 characters, rendered as escaped plain text. Bidirectional formatting controls, invalid
Unicode surrogates and control characters other than tab/newline/carriage return are refused.
Ordinary multilingual text is supported. Assets contain exactly platform/name/size/sha256:
one or two unique platforms (win-x64/mac-arm64); name must be the versioned name above; size is
an integer from 1 to 2 GiB; SHA-256 is exactly 64 lower-case hexadecimal characters.

The detached signature authenticates **exact bytes**, not canonical/reformatted JSON. Do not edit
notes or whitespace after signing. Metadata/asset redirects are checked **before** the destination
is contacted; only HTTPS github.com, objects.githubusercontent.com and
release-assets.githubusercontent.com are allowed. Source-only CRATOR_RELEASES_BASE permits a
local test feed; frozen builds ignore it and CRATOR_RELEASE_TEST_KEYS. `updates/newest.json` and
`updates/settings.json` live in Local AppData (`local_data_dir()`). Update history retains the exact signed
manifest and signature in `newest.json`, plus an in-memory greatest-seen floor. A damaged receipt is
ignored with a diagnostic; the running version remains a floor, and the process's greatest verified
version never decreases. There is no backup receipt in this implementation. Restore trusted signed
history when needed; deleting all local history cannot provide a monotonic guarantee across restarts.
Manifest and signature reads have a 20-second budget each. Assets have a 60-second idle/open timeout
and a 15-minute body-download budget; reads never consume more than the declared size plus one byte.
There is no wall-clock expiry in v1; replay protection rejects releases older than the newest seen.

## Plain update messages

- Available: "CRATOR {version} is ready to install."
- Uncovered: "CRATOR {version} is available with an updates renewal. Your licence includes updates released until {date}."
- Blocked: "This version is paused by CRATOR."
- Failed verification: "The update could not be verified, so it was not installed."
- Minimum version: "Download the new version from the website."
- Managed: "Updates are managed by your IT team."
- Older metadata: "This update is older than one CRATOR has already checked. Try again later."
- Missing platform: "This update is not available for this computer."
- Uncovered installed build: "This version of CRATOR needs an updates renewal. Your licence covers versions
  released until {date}. Install a covered version or renew your updates."

Manifest dates are UTC YYYY-MM-DD. User-facing coverage dates use friendly English
(for example, "8 October 2026") and name the last fully covered UTC release day.
A licence without updatesUntil says "Your licence does not include paid updates."
Renewal/minimum-version messages link to SITE_BASE when configured; otherwise there is no link.
Settings adds "Updates" and "Let IT staff manage updates (turn off update checks)". Release notes
are opened with "Release notes" in "CRATOR updates"; links say "Visit the website". Saving errors
say "Update setting could not be saved"; invalid requests say "Choose whether IT staff manage updates."
If the agent returns no error detail, saving uses "Update setting could not be saved."; the fallback detail is "Try again."
During an update, changing the setting says "Wait for the current update to finish before changing this setting."
The check progress says "Checking for updates"; download verification says
"Checking the download and its contents before installation."
If work starts during staging, installation stops with
"Finish or stop all work before installing an update".
