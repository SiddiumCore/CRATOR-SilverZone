---
type: plan
status: current
platforms: [shared, windows, macos]
last_verified: 2026-10-26
tags: [crator, product/launch, licensing, demo]
---

# Launch plan: licences, the demo, updates, privacy, the website and the release build

> **Payments changed on 17 October 2026:** the gateway is **Cashfree**, not Razorpay. Checkout and automatic GST
> invoices are built and closed until the owner opens them
> ([[Knowledge/CRATOR/05_Decisions/ADR-036 - Cashfree Checkout and GST Invoices|ADR-036]],
> [[Knowledge/CRATOR/04_Runbooks/Shop Go-live|Shop Go-live]]). The Razorpay text below is the 8 to 9 October plan,
> kept as history.

This is the working plan for turning CRATOR into a product that can be sold. It answers the owner's
19 points (8 October 2026) and builds on the research in `future.md` (untracked, repository root).
**Claude** plans, reviews and reports. **Codex** (GPT-6.1-Sol at extra-high reasoning since the Codex CLI
update to 0.161.0; phase 1 was started on GPT-5.6-Sol) writes the code, and **separate Codex testers** check it. The **owner**
makes the account, legal and money decisions in section 9.

Plain words used here:
- **Key**: what a customer types, `CRTR-XXXXX-XXXXX-XXXXX-XXXXX`. It is only a lookup number.
- **Lease**: a small file the server signs, saying "this key, this PC, these rights, valid until …".
  CRATOR checks the signature with a public key built into the app, so nobody can forge one.
- **Demo key**: a key of type *demo*. Since 13 October 2026 the app gets one itself when a school presses
  **Start free demo** (one per PC; [[Knowledge/CRATOR/05_Decisions/ADR-028 - Self-serve Free Demo|ADR-028]]).
  The owner can still make demo keys in the admin panel.
- **Ticket**: the server's signed permission to read N sheets in one demo batch.
- **Seal**: the server's signed receipt for a finished demo batch (which sheets were read).
- **Read-only**: CRATOR opens, shows results and lets people review, design and evaluate sealed
  batches, but cannot read new sheets.

---

## 1. Decisions for the 19 points

| # | Owner's point | Decision | Why |
|---|---|---|---|
| 1 | Control updates; keep the live page while the code repo stays private (GitHub Pro) | The code repo stays **private** (it is today). GitHub Pages stays live (Pro allows Pages from a private repo). Releases move to a new **public releases-only repo** (`SiddiumCore/CRATOR-releases`), because the updater cannot read a private repo today (future.md finding 1). Every release carries a **signed `release.json`** marked `free` or `paid`. A paid release installs only if the licence's **updates-until** date covers the release date. The admin panel can **pause or stage a rollout**. | We decide who gets which version, and nobody can push a fake update. |
| 2 | Demo = the main software, limited until a licence is activated | **One build.** The demo is the same CRATOR with demo rights inside the signed lease. Without any key it is **read-only**. | A separate demo build is just as easy to patch; the server-side ticket and seal do the real gate-keeping. |
| 3 | Encrypted templates in the demo; nothing may slow the program | (a) **Shipped library templates** are encrypted in release builds and decrypted in memory. (b) **Templates made without a paid licence** are encrypted and bound to that PC; after purchase they turn into normal files automatically. (c) The template copy inside each demo run record is encrypted too. Measured cost: microseconds per template. | Copying the templates folder is an export today (future.md finding 4). |
| 4 | Detect tampering and refuse to run; instructions for the Windows warning | A **signed list of every shipped file and its hash** is checked in the background at start-up. If anything is changed, CRATOR says "This copy of CRATOR has been changed or damaged" and goes read-only. It **never deletes anything**. The website's Download page explains the browser and SmartScreen warnings step by step until a code-signing certificate is bought. | Self-destruct traps are illegal and look like malware (future.md finding 5). |
| 5 | Razorpay in 2–3 days, later; demo first for a handpicked group | Payments are **phase 9**, done together. The demo comes first, with **demo keys** the owner issues from the admin panel. **Changed 13 Oct 2026:** anyone may download CRATOR and start the demo in the app with no form or key; one demo per PC still holds ([[Knowledge/CRATOR/05_Decisions/ADR-028 - Self-serve Free Demo\|ADR-028]]). | Handpicked = keys; we know exactly who each demo is. Superseded: the per-PC limit, the VM allowance and server-counted batches protect the demo without owner approval. |
| 6 | Free Cloudflare page, own domain? | **Yes:** a free Cloudflare Pages project can use your own domain (up to 100 per project). Cloudflare does not seem to sell `.in` names, so buy the domain elsewhere and point it to Cloudflare (free). We build the site on **Cloudflare Pages**, not Shopify (section 7). | Free, fast, commercial use allowed, and it sits next to the licence server. |
| 7 | A highly detailed privacy policy, in the app and on the site | One policy text, shown in the app (Settings → Privacy and data, the first-run screen, the Guide) and on the website. Business details are placeholders until the owner fills them. A lawyer should review it before sale. | Required from day one (future.md finding 13). |
| 8 | Say that data stays offline | Stated on the first-run screen, in the policy, on the website, and proven by the "**See exactly what CRATOR sends**" viewer. | Trust. |
| 9 | Build with free Nuitka 4; speed and accuracy stay great | **Nuitka 4 folder build** for releases (no one-file, no UPX). Release gate: results **bit-identical** to the source run on the sample sets, and sheets per second **no slower** than today. PyInstaller stays for quick development builds. | Our own code is compiled to machine code and checked at every build. Nuitka does not promise that no Python bytecode exists anywhere in the program. [Nuitka manual](https://nuitka.net/user-documentation/user-manual.html). |
| 10 | Demo: 10,000 scans or 7 days; when is internet needed? | **10,000 scans or 7 days from activation, whichever comes first.** Internet is needed: (a) to activate; (b) at the **start of every demo batch** (ticket) and its end (seal; the seal can be sent later). Results, review, design and evaluation of sealed batches work offline. Paid licences: once at activation, then once every 30 days (silent). Offline licence files: never. **Changed 13 Oct 2026 ([[Knowledge/CRATOR/05_Decisions/ADR-029 - Lifetime Licence Works Offline\|ADR-029]]):** paid licences need the internet only once, to activate (or the QR licence file); no 30-day renewal. The demo is unchanged. | Server-side counting cannot be reset by reinstalling. |
| 11 | Small DEMO watermark | A small, faint "CRATOR DEMO" mark in a corner of **checked-sheet images** (batch and on-screen) and on every page of the **evaluation PDFs** (in the shared page footer), and in Excel files' header/footer and document properties (normal export and evaluation results). **CSV, Access files, zone crops and data cells stay clean.** Blank sheets printed from the designer are **not** marked, because students fill them in and CRATOR reads them. The mark never covers bubbles. | Branding and a deterrent without breaking the data or the reading. |
| 12 | VM policy: 1,000 scans | A demo on a virtual machine gets **1,000 scans** (still 7 days). Paid licences work in VMs normally (each VM takes a seat). | VMs are the classic way to farm endless demos. |
| 13 | Collect as much data as possible, honestly, never student data | A generous but **allow-listed** daily usage report (section 5). The server **rejects** any field not on the list. Paid users can switch statistics off; the demo cannot. Never: images, values, names, paths, template contents, PC or user names, IP addresses. | Honest by construction, not by promise. |
| 14 | Admin panel on GitHub Pages connected to Sheets | Admin panel on **Cloudflare, behind Cloudflare Access** (your Google login, free). A **Google Sheet** stays in sync through an Apps Script that pulls a read-only export. | Access requires the Google login. **2-Step Verification must be switched on in that Google account and checked at deployment**; Access does not add it by itself. [Access](https://developers.cloudflare.com/workers/configuration/cloudflare-access/) / [Google setup](https://support.google.com/accounts/answer/185839). You still get your Sheet. |
| 15 | Unlimited licence key generator, admin only | Keys are random (100 bits) and valid **only if they exist in the server's database**. There is no algorithm a cracker could copy. The admin panel creates any number, one by one or in bulk, with a CSV download. | The power stays with the admin. |
| 16 | Shopify login? | **Not needed.** | Cloudflare Pages plus the licence server cover everything; Shopify can link to the download page later if you like. |
| 17 | Offline PCs: hotspot only, or also QR + licence file? | **Both, for paid keys.** First choice: a phone hotspot for 2 minutes. If impossible: CRATOR shows a **QR code**, the phone opens the activation page, and it downloads a **signed licence file** valid for **1 year**, copied with a pen drive. Demos always need internet. **Changed 13 Oct 2026 ([[Knowledge/CRATOR/05_Decisions/ADR-029 - Lifetime Licence Works Offline\|ADR-029]]):** offline licence files are lifetime too (never beyond the key's end date). | Exam centres are paying customers, not demo users. |
| 18 | Razorpay business account in 2–3 days, together | Phase 9. The licence server already has the hooks (key types, scan packs reserved in the design). **Changed 17 Oct 2026:** the owner chose Cashfree; checkout built and closed ([[Knowledge/CRATOR/05_Decisions/ADR-036 - Cashfree Checkout and GST Invoices\|ADR-036]]). | — |
| 19 | Build here, document for Mac | Windows first. The Mac fingerprint code is written and unit-tested here; building, signing and testing on a real Mac are documented in `mac_updates` for the owner. | The owner has the Mac. |

**Defaults the owner can change later** (from the admin panel or one constant): paid key = **1 PC**,
**2** self-service moves a year (release on the old PC first; no remote move since 13 Oct 2026), paid lease
**lifetime** (no renewal, no warnings; demo leases 30 days), **1 year** of updates
included, offline licence files **lifetime**, a PC can take **one demo** unless the admin allows
another.

---

## 2. The pieces

```
 Customer PC                               Cloudflare (free)                     Owner
 ─────────────                             ─────────────────                     ─────
 CRATOR.exe (agent + UI)  ── HTTPS ──▶  api.<domain>   Licence Worker + D1  ◀── admin.<domain>
   licensing client                     (activate, renew, tickets, seals,       (Access: Google login)
   gates (scan, evaluate, export)        telemetry, offline activation)            ▲
 CRATORRunner.exe (reads sheets)                                                    │ Apps Script
   checks lease + ticket itself         www.<domain>   Website (Pages)          Google Sheet
                                         (product, download, free-demo steps,
 Updates ◀── public repo SiddiumCore/CRATOR-releases  (signed release.json)
```

Folders in this repository (all new unless noted):

| Folder | What |
|---|---|
| `src/licensing/` | The licence client (under `src/` because both the agent and `CRATORRunner` use it): fingerprint, lease store and checks, activation, renewals, tickets, seals, clock guard, VM detection, template protection, telemetry, update entitlement, integrity check. |
| `licensing/worker/` | The Cloudflare Worker (TypeScript), D1 migrations, the admin panel's static files, tests. |
| `licensing/tools/` | Owner tools: key-pair generator, release signer, integrity-list builder. |
| `licensing/sheets/` | The Apps Script that mirrors the admin export into a Google Sheet, with setup steps. |
| `website/` | The Cloudflare Pages site. |
| `build/nuitka/` | The Nuitka release build, the installer script and the release checks. |

---

## 3. The licence client inside CRATOR

### 3.1 States

| State | Means | Scanning | Everything else |
|---|---|---|---|
| `dev` | Source run or development build (`enforce` off) | Allowed | As today; a small "Development build" label |
| `unlicensed` | No key yet | No | Read-only; the first-run screen asks for a key |
| `demo` | Valid demo lease with scans and days left | With a ticket per batch | Watermark; templates encrypted; Evaluate only sealed batches; template export off |
| `licensed` | Valid paid lease | Yes | Everything |
| `readonly` | Lease expired or not renewed in 30 days, demo used up or ended, paused, revoked, clock behind, or wrong PC | No | Results, review, design, evaluation of sealed batches; a clear reason and the fix |
| `tampered` | Integrity check failed | No | Message plus download link; nothing is deleted |

`enforce` is a build constant written by the release build script. In a source run it can be turned on
only by `CRATOR_LICENSING=enforce` (tests). A frozen build ignores that variable, and the release
build **refuses** to build with `enforce` off or with the test public keys.

### 3.2 Machine fingerprint (fast, no WMI)

Four parts, each hashed on the PC (`SHA-256("crator-fp-v1|<part>|<value>")`, first 32 hex), so raw
serial numbers never leave the PC:

| Part | Windows source | Mac source |
|---|---|---|
| `uuid` | SMBIOS type 1 UUID via `GetSystemFirmwareTable('RSMB')` | `IOPlatformUUID` (`ioreg`) |
| `disk` | System disk serial via `IOCTL_STORAGE_QUERY_PROPERTY` | Data volume UUID (`diskutil info /System/Volumes/Data`) since 2.1.0; `diskutil info /` before, still read once to open an older state ([[Knowledge/CRATOR/05_Decisions/ADR-025 - Licensing and Demo|ADR-025]]) |
| `guid` | `HKLM\SOFTWARE\Microsoft\Cryptography\MachineGuid` | — (empty) |
| `board` | SMBIOS type 2 serial | `IOPlatformSerialNumber` |

- Placeholders are dropped: all-zero or all-F UUIDs, "To be filled by O.E.M.", "Default string",
  "System Serial Number", "None", "0", blanks.
- **Same PC** when at least **2** of the parts recorded in the lease still match. If the lease
  recorded fewer than 2 parts, all recorded parts must match.
- When 2 match and others changed (a new disk), the server updates its record at the next renewal.
- Target: under 20 ms. WMI is only a fallback if a native call fails.
- Cloned lab PCs share `guid` but differ in `uuid`/`disk`/`board`, so they count as different PCs.
- **VM detection** from the same SMBIOS tables: system manufacturer/product and BIOS vendor
  containing VMware, VirtualBox/innotek, QEMU, KVM, Xen, Parallels, Bochs, BHYVE, Amazon EC2,
  Google Compute Engine, OpenStack, or "Microsoft Corporation" + "Virtual Machine". The
  "hypervisor present" CPU flag is **not** used alone, because Windows 11's virtualisation-based
  security sets it on real PCs. MAC-address prefixes are supporting evidence only.

### 3.3 Lease

JSON payload, canonical form (sorted keys, no spaces, UTF-8), base64url, plus an Ed25519
signature and the signing key's id (`kid`), so keys can be rotated. Fields:

`v, kid, type (demo|paid), keyId, licensee, machineId, fp {uuid,disk,guid,board}, issued, expires
(lease end), validUntil (licence end or null), updatesUntil, seats, offline (bool), status
(active|paused|revoked), features {evaluateAny, exportTemplates, watermark, ai}, demo {endsAt,
scansLeft, vm}, templateKey (32 random bytes per PC, base64), serverTime`.

Stored in Local AppData (`local_data_dir()`): `licence/lease.json`. Checking it costs well under 1 ms.

### 3.4 Clock guard

- CRATOR remembers the latest time it has seen (`lastSeen`): its own clock at each check and the
  server's time at each contact, in `licence/state.json` (with an HMAC so casual edits are noticed).
- "Now" for every expiry check is `max(PC clock, lastSeen, lease.issued)`. Deleting the state file
  therefore cannot move time back past the lease's issue time.
- If the PC clock is more than **24 hours behind** `lastSeen`: read-only, "Your PC's date looks wrong.
  Correct it, or connect to the internet once."

### 3.5 Renewal and start-up

- Start-up **never waits** for the internet. The lease is read at once; renewal runs in the background
  when online, at most once a day.
- Day 23–30 without renewal: a calm banner. After day 30: read-only. A batch already running always
  finishes.
- A failed renewal never downgrades a valid lease.

### 3.6 Demo batches: ticket and seal

1. The user starts a batch of N sheets. The agent asks the server for a **ticket** for N.
2. The server grants N if the demo has N scans and days left (otherwise it explains how many are
   left; the user picks a smaller folder). It deducts N at once (atomic database update) and signs a
   ticket: `ticketId, runId, machineId, granted, expires (6 h)`.
3. The agent writes the ticket into the run record. **The runner checks the ticket itself** (signature,
   PC, run id, expiry) and refuses before reading if the folder exceeds `granted`. So running `CRATORRunner.exe` or `main.py`
   directly in an enforced build reads nothing without a ticket.
4. While reading, the runner records each image's SHA-256 (the bytes it already read) in `sheets.jsonl`.
5. At the end the agent sends `ticketId, used, digest` (digest over the sheets' hashes). The server
   gives back the unused scans and signs a **seal**. If offline, the seal is queued and sent later.
   A ticket that is never sealed keeps its scans used.
6. **Evaluate in the demo** accepts a batch only if its seal is valid for this PC and the hashes in
   `sheets.jsonl` match the sealed digest. Review corrections stay allowed, since every sealed sheet
   already cost a scan. Hand-made or Excel-made responses have no seal and are refused.
7. **Handwriting re-reads** (offline handwriting, Read with AI) of a demo batch use no new scans, but
   only for sheets already covered by the batch's ticket or seal.
8. Template test reads (at most 12 sheets, shown on screen only), calibration and the drawer's
   single-box reads do not use scans and work in every state except `tampered`.
9. The runner counts the sheets it discovers (the folder can change after the agent counted
   it) and refuses an enlarged batch. The image hash is computed from the file's bytes separately, so the
   existing decoding path, and therefore every result, stays exactly the same.
10. The legacy `--contactInfoOnly` mode needs a paid licence in enforced builds.

Paid licences skip tickets and seals. The runner still checks the paid lease and the PC.

### 3.7 Template protection

- **Library templates** shipped with a release are encrypted at build time (AES-256-GCM, app key) and
  decrypted in memory.
- **New templates saved without a paid licence** are written as `template.locked` (AES-256-GCM;
  HKDF-SHA256 of the verified lease's per-PC `templateKey`, info/AAD `crator-template-v1`). The
  fingerprint is not part of the key: replacing a disk must not lock templates. Another PC's key
  cannot open them. Without a lease, new saves need activation.
- Saving an existing template keeps its plain or protected form. Imports in a demo are protected.
- Run snapshots keep the source template's form; a protected source always has a protected snapshot.
- On becoming `licensed`, protected templates on that PC are converted to plain `template.json`
  (with a backup first). Because `templateKey` belongs to the **PC**, not the key, templates survive
  a demo key being upgraded or replaced.
- Plain templates (made with a paid licence, or older) open in every state.
- Every template read and write goes through **one** loader/saver, so nothing reads `template.json`
  directly any more. Today templates are read in the library, the engine, the runner and its run
  snapshot, handwriting, the handwriting re-run, review/test reads, calibration and the run store, and
  written by library save/duplicate/import/export, the designer, the drawer and the runner snapshot
  (code map, 9 October 2026). Export of a protected template is refused, not exported encrypted.
- During a demo all template exports need a full licence. Conversion backs up `template.locked`,
  verifies the plain file before removing the protected file, and leaves run snapshots protected.

### 3.8 Integrity (tamper) check

- The release build writes `CRATOR_Files/integrity.json`: every shipped file's path, size and SHA-256,
  signed with the **release key**.
- At start-up a background thread checks the signature and every hash. Measured target: under 3 s
  on the owner's PC, and it must not delay the window. A batch requested before the check finishes
  waits for it.
- A missing or changed file, or an extra `.exe`/`.dll`/`.pyd` in the program folder, means `tampered`.
- The runner checks its own executable's hash against the list before reading.
- Updates bring their own signed `integrity.json`. User data is never part of the check.

### 3.9 Updates

- `release.json` + `release.json.sig` on the public releases repo:
  `version, date, minVersion, channel, entitlement (free|paid), notes, assets [{platform, name, size, sha256}]`.
- CRATOR holds **two** release public keys (current and backup) and checks the signature before
  trusting anything. It refuses any version older than the newest it has seen (no downgrades) and
  checks the ZIP's SHA-256 before unpacking.
- A `paid` release installs only if `lease.updatesUntil ≥ release.date`; otherwise CRATOR shows
  "Version X needs an updates renewal". Demo users get every release.
- **The build knows its own release date and entitlement.** If someone installs a paid version by hand
  that their licence doesn't cover, it goes read-only and offers the covered version.
- The lease's renewal answer may carry a signed **rollout policy** (the newest version allowed), so the
  admin can pause a bad release.
- **Lab mode** (a setting, or the registry value `HKLM\Software\CRATOR\DisableUpdates = 1`) turns off
  update checks so IT staff can roll out versions themselves.
- The existing crash-safe swap and rollback (ADR-006) is kept and adapted.

### 3.10 What the app shows

- **First-run screen** ("Start using CRATOR", 13 Oct 2026): school name, the Terms/Privacy agreement,
  **Start free demo** (with the statistics notice), then "Have a licence key?" with the key field and
  **Activate**, a link "No internet on this PC?", **Look around first**, and the privacy line ("Your
  scanned sheets and results never leave this PC").
- **Demo banner** (top, slim): "Demo · 8,214 scans · 6 days left · Buy CRATOR".
- **Settings → Licence:** state, licensee, PCs used, lease and updates dates, **Move this licence to
  another PC**, **Load a licence file**, **This PC has no internet** (QR code), **Refresh now**.
- **Settings → Privacy and data:** the policy, the usage-statistics switch (paid only), and **See
  exactly what CRATOR sends** (the pending report as formatted JSON).
- **Read-only:** every blocked action says why and what to do. Nothing disappears.

---

## 4. The licence server (Cloudflare Worker + D1)

### 4.1 Public API (`https://api.<domain>/v1/…`)

| Call | Does |
|---|---|
| `POST /activate` | Key + fingerprint + install id + app/OS + VM flag → lease. Checks the key's status, seats and moves, and the PC's demo history. |
| `POST /renew` | Same PC → fresh lease; may carry the rollout policy; accepts the queued usage report. |
| `POST /deactivate` | Frees this PC's seat (counts as a move). |
| `POST /demo/ticket` | Demo batch of N → signed ticket or a clear refusal. Atomic. |
| `POST /demo/seal` | Ticket id + used + digest → signed seal; returns unused scans. |
| `POST /telemetry` | Daily usage reports (allow-listed fields only). |
| `POST /offline/activate` | Called by the website's activation page with the QR payload → signed 1-year licence file. |
| `POST /demo/start` | (13 Oct 2026, replaced `/demo-request`) The app's **Start free demo**: fingerprint + install id + app/OS + VM flag + terms → a new demo key and its lease, or the same PC's running demo again. One per PC; 10 starts per network a day; at most `DEMO_STARTS_PER_DAY` (300) new demos a day. |
| `GET /time` | Signed server time (clock guard). |

- Every answer that grants anything is **signed** (Ed25519, key in a Worker secret, with a backup
  key offline).
- **Rate limits** are implemented in the Worker itself (per IP and per key, stored in D1), so they do
  not depend on a plan feature. The raw IP is used only for that and never stored in reports; usage
  rows keep only Cloudflare's country/region.
- Keys are stored as a **hash** (for lookup) plus an **encrypted copy** (so the admin can show a key
  again to resend it).
- **The free plan allows 10 ms of CPU per request** (database waits do not count). Every route stays
  bounded: aggregation happens in SQL, large reads are paged, and bulk work (creating many keys) is
  split into requests of 100 that the admin panel repeats with a progress line. The Worker README
  lists each route's bound ("CPU budget"). If the business outgrows this, the paid plan is USD 5 a month minimum plus usage ([pricing](https://developers.cloudflare.com/workers/platform/pricing/)).

### 4.2 Admin panel (`https://admin.<domain>`)

Protected by Cloudflare Access (owner's Google account). The Worker also **verifies the Access token**
itself, so a misconfigured route cannot expose the admin API.

- **Overview:** active paid PCs, active demos, free demos started from the app (7 / 30 days, with a
  warning at 80% of the daily limit), scans today / 7 days / 30 days, new activations, errors.
- **Keys:** search; create one or **many** (type, customer name, school, email, phone, seats, notes,
  updates-until, valid-until, demo limits); bulk CSV download; pause, resume, revoke, reset PCs, add
  moves, extend a demo (days or scans), convert a demo to paid, replace a key; copy a ready message
  for WhatsApp or email.
- **PCs:** per key: last seen, version, Windows version, VM, scans; deactivate.
- **Demos:** usage, remaining, "allow another demo on this PC" (gives exactly one more demo). Keys show
  their origin: "Started from the app" or "Made by you".
- ~~Demo requests from the website~~: removed 13 Oct 2026 with the request form (ADR-028).
- **Usage:** versions in use, Windows versions, features used, errors by code.
- **Releases:** rollout switch per version.
- **Audit log:** every admin action, who and when.
- **Export** for the Google Sheet (JSON/CSV), readable with a separate read-only service token.

### 4.3 Data (D1 tables)

`keys, customers, machines, activations, demo_usage, tickets, seals, telemetry_daily,
demo_requests, releases_policy, audit, rate_limits`. Migrations in `licensing/worker/migrations/`.
(Planned names; the shipped schema is in the migrations. `0005_self_serve_demo.sql` adds `keys.origin`
and drops `demo_requests`.)

---

## 5. Usage statistics (telemetry)

Sent once a day with the renewal (or on its own), queued while offline, and visible in the app before
it is sent.

**Collected:**
- **Identity:** random install id (not a hardware id), the key's id, app version, build id, channel.
- **Computer:** Windows version and build, CPU model, cores, RAM (rounded), GPU name, screen count
  and resolution, language and time zone, VM yes/no and vendor.
- **Use per day:** app starts, minutes open, batches started/finished/failed/cancelled, sheets read,
  sheets per minute (median), review corrections (count), evaluations, templates created/edited
  (count), field kinds used (counts of bubble groups, codes, boxed digits, handwriting boxes),
  offline handwriting and Read with AI used (box counts only), exports by type (count), sheets
  designed/printed (count), Guide chapters opened (ids).
- **Health:** errors and crashes by code (exception type + module + function; never messages, which
  can contain paths), start-up time, peak memory, update checks and installs (ok/failed), days offline,
  licence state changes.

**Never collected:** scanned images, values, names, marks, answers, file or folder paths, template
names or contents, the PC or Windows user name, IP addresses (only the country/region Cloudflare
derives is kept).

**Guarantee by construction:** the report is built only from named counters and enumerations; there
is no free-text field. The server rejects any unknown field or any string that is not on its list.

**Switch:** paid users can turn usage statistics off (the licence check stays). The demo cannot.

**The privacy policy must also disclose** the two other network uses that exist today: the update
check (GitHub, or our own domain later) and the optional AI handwriting, which sends only the selected
handwriting crops to Google under the customer's own key. Logs and run records stay on the PC and are
never read for statistics (they can contain paths and student data).

---

## 6. Release build, installer and the Windows warning

1. **Nuitka 4** standalone folder build of `CRATOR.exe` and `CRATORRunner.exe`, built with the
   licensing `enforce` constant and the real public keys. No one-file, no UPX.
2. **Leave out** pyzbar (only a fallback; zxing-cpp is the reader) and the OpenCV FFmpeg DLL (no
   video is read), which avoids redistributing unused native dependencies. LGPL permits proprietary applications subject to its conditions; exclusion is a scope choice. [GNU LGPL section 4](https://www.gnu.org/licenses/lgpl-3.0.html).
3. **Encrypted library templates**, **encrypted AI models** (decrypted into memory: the ICR models
   already load from bytes; PP-OCR's onnxruntime session is created from bytes) and the **signed
   integrity list** are produced by the build.
3a. **Install location:** per-user by default (`%LOCALAPPDATA%\Programs\CRATOR`, no admin rights, the
   updater keeps working). A per-PC install for labs is possible and turns on lab mode. `agent_work`
   and `CRATOR.log` use Local AppData even when the program folder is writable. Licence state,
   update work, cache and recent runs also stay on this PC; templates and other user documents stay in Roaming. The integrity check ignores files the app itself writes there and the seeded
   `gemini_config.json`.
4. **Release gates:** the full test suite; the release smoke test on the built folder; results
   bit-identical to the source run on the sample sets; sheets per second not slower than the
   PyInstaller build and the source run; start-up time not slower; a clean-folder run on a user
   account without admin rights.
5. **Installer:** **Inno Setup 7.1.0** (per-user or per-PC, Start menu, uninstaller), chosen as the current
   release and backward compatible with Inno 6 scripts. Set `SetupArchitecture=x64`: version 7 builds
   32-bit installers by default. It is free for commercial use; purchase is optional. Redistributed
   Inno binaries retain the copyright notices and web addresses (including About).
   [Licence](https://jrsoftware.org/files/is/license.txt) /
   [64-bit setup](https://jrsoftware.org/ishelp/topic_setup_setuparchitecture.htm). Phase 6c silent lab installation:
   `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /ALLUSERS`, with
   `PrivilegesRequiredOverridesAllowed=dialog commandline`. Per-user is the default; administrative mode
   writes HKLM 64-bit `Software\CRATOR\DisableUpdates=1`, removed on uninstall. UAC/elevation can still
   require administrator action. Automated TEST gates never request elevation and use a separate identity.
   [Command-line parameters](https://jrsoftware.org/ishelp/topic_setupcmdline.htm).
6. **Code signing** when the owner buys the certificate (Certum price and eligibility to be checked at purchase). Until then the
   Download page shows, with screenshots: the browser's "not commonly downloaded" warning → Keep;
   SmartScreen "Windows protected your PC" → More info → Run anyway; and an honest note that
   Windows 11 Smart App Control can block unsigned apps outright. Signing makes Smart App Control and
   SmartScreen far more likely to let CRATOR run, but **does not guarantee it**; Smart App Control
   can still block signed apps. [Microsoft FAQ](https://support.microsoft.com/en-us/windows/security/threat-malware-protection/smart-app-control-frequently-asked-questions)
   / [SmartScreen reputation](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation).
7. **Releases** are uploaded to `SiddiumCore/CRATOR-releases` with the signed `release.json`.

---

## 7. Website (Cloudflare Pages)

Plain, fast static HTML/CSS with very little JavaScript (Lighthouse 95+ on phone), light and dark,
English first. Pages:

- **Home:** what CRATOR is, the journey (design a sheet → print → scan → review → evaluate →
  results), measured speed ("N sheets a minute on a 4-core laptop", measured on demo samples and
  labelled with the hardware), key features, "Data stays on your PC", "Download the free demo" button.
- **Features**, **How it works** (screenshots from demo data only, never real student data).
- **Download:** the installer, SHA-256, the three free-demo steps (`#free-demo`), system requirements,
  and the Windows-warning instructions.
- ~~Request a demo~~: the form was removed on 13 Oct 2026 because the owner chose a self-serve demo
  (ADR-028). Old `/demo/` and `/request-demo` links redirect to the Download page.
- **Visitor counts:** Cloudflare Web Analytics (no cookies); the page policy allows its beacon and the
  privacy policy says so.
- **Activate offline:** the page the QR code opens.
- **Privacy policy, Terms (EULA), Refund policy, Contact (with the grievance officer), About.**
- **Pricing:** "Contact us" until the owner sets prices (phase 9 adds checkout). **Changed:** prices set on 13 Oct 2026
  (₹38,000 including GST, US$499 outside India: [[Knowledge/CRATOR/05_Decisions/ADR-029 - Lifetime Licence Works Offline|ADR-029]]);
  the Buy page is built in the source but stays off the live site until the checkout opens
  ([[Knowledge/CRATOR/05_Decisions/ADR-036 - Cashfree Checkout and GST Invoices|ADR-036]]).

---

## 8. Phases, owners and gates

Every phase: Codex builds on the branch `launch` in the folder
`D:\AI_Models\OMR_CRATOR_GENERIC_MODE\OMR_launch` (master stays clean and runnable). A **fresh Codex
tester** then attacks and tests it; Claude reviews the diff, runs the gates and commits. A phase merges
into master only when every gate passes. Nothing is deployed or published without the owner.

| Phase | What | Gate |
|---|---|---|
| **0. Groundwork** | Branch and worktree; build-info constant (`enforce`, release date, entitlement); one template loader/saver; image hashes in `sheets.jsonl`; remove pyzbar if it is only an import fallback; leave out the FFmpeg DLL; `cryptography` dependency | Full suite green; outputs unchanged on the sample sets |
| **1. Licence server** | Worker + D1 + migrations; public API; signing; rate limits; admin API; tests in `workerd` with local D1 | Every endpoint tested, including two tickets at the same time and forged requests |
| **2. Licence client** | Fingerprint, VM detection, lease store/checks, clock guard, activation/renew/move, states, first-run screen, Licence settings, demo banner, offline QR + licence file | Tests against the local Worker; browser tests of every screen and state |
| **3. Demo gates** | Tickets and seals in agent **and** runner; Evaluate gate; handwriting re-read rule; template protection; export block; DEMO watermark; read-only everywhere | Attack tests (section 8.1) all refused; outputs and speed unchanged for paid/dev |
| **4. Telemetry and privacy** | Counters, daily report, allow-list on both sides, viewer, switch; privacy policy, EULA and refund texts in the app (from the shared `legal/` texts); **recorded acceptance of the Terms** (future.md 5.5): an unticked "I agree" box on the first-run screen and again when the Terms change materially, and the activation request carries the terms version, time, install id and the institution name typed in, stored by the server; the demo activation screen states, before activation, that the demo sends usage statistics (no student data) and offers a contact route for a short trial without them | No path/name can reach a report (tested with a batch in a folder named like a student) |
| **5. Updates** | Signed `release.json`, two keys, no downgrades, paid/free entitlement, rollout policy, lab mode, adapted swap/rollback; never downloads or installs a paid release the licence does not cover (it explains first), and every covered version stays downloadable from the releases repo; owner tools to sign releases | Forged, downgraded and uncovered-paid updates all refused; a real update and rollback work |
| **6. Tamper check and Nuitka** | Integrity list + check; Nuitka build; encrypted library templates; installer; release checks | The release gates in section 6 |
| **7. Admin panel, Sheet, website** | Admin UI; Apps Script mirror; Cloudflare Pages site with all pages; server follow-ups from the security review: editing customer details changes only the fields given, and "reset moves" keeps the history (a cut-off date instead of deleting events) | Browser tests on phone and desktop sizes; Lighthouse; no real data anywhere |
| **8. Go live (with the owner)** | Domain, Cloudflare account, keys generated offline, a pre-deploy check (real public keys and settings, D1 id, no `test-` key ids, numeric settings in range), deploy Worker/D1/Pages, Access, releases repo, first signed release, demo keys for the handpicked schools | A real activation, demo batch, seal and update on a clean Windows PC |
| **9. Later** | Razorpay hosted checkout and key e-mails (together); code signing; Mac build per `mac_updates`; retrained models shipped as a signed update. **Changed 17 Oct 2026:** Cashfree checkout, Resend key e-mails and GST invoices built, closed until the owner opens them ([[Knowledge/CRATOR/05_Decisions/ADR-036 - Cashfree Checkout and GST Invoices\|ADR-036]]) | Owner's go per switch ([[Knowledge/CRATOR/04_Runbooks/Shop Go-live\|Shop Go-live]]) |

Phase 8 also requires these checks before issuing real keys:

- Verify the exact D1 `RETURNING` / `changes()` batch steps against a **real D1 database**;
  local SQLite/workerd tests do not settle the production connection-state assumptions.
  [D1 SQL](https://developers.cloudflare.com/d1/sql-api/sql-statements/) /
  [SQLite RETURNING](https://sqlite.org/lang_returning.html) /
  [changes()](https://sqlite.org/lang_corefunc.html).
- Inspect the real CRATOR asset's **full GitHub HTTPS download redirect chain** against the updater's
  allow-list. GitHub's docs do not guarantee an exhaustive redirect-host list.
  [Release links](https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases).
- Keep every release asset **under 2 GiB** (strictly less).
  [GitHub limit](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases).
- D1 free-plan daily limits have been enforced since **1 September 2026**. Exhaustion causes query
  errors until **00:00 UTC (05:30 IST)**; stored data is unaffected. Watch D1 reads and writes
  separately from Worker requests/CPU.
  [D1 enforcement](https://developers.cloudflare.com/changelog/post/2026-09-01-d1-free-tier-limit-enforcement/).

Phase 9 card entry must stay on **Razorpay's hosted checkout**. Cloudflare's terms forbid collecting
or processing card data on properties using free services. [Cloudflare terms](https://www.cloudflare.com/terms/).
(**Changed 17 Oct 2026:** the gateway is Cashfree, and card, UPI and bank details are entered only on Cashfree's
hosted page, so the Cloudflare point still holds; the Razorpay fees and checklist below are history, not checked
for Cashfree: [[Knowledge/CRATOR/05_Decisions/ADR-036 - Cashfree Checkout and GST Invoices|ADR-036]].)
Budget Razorpay's standard domestic **2% + GST**, with method-specific fees, offers and agreed terms
checked for the enabled methods; this is not a universal rate. Default domestic settlement is
**T+2 working days**, subject to the approved account's actual cycle.
[Pricing](https://razorpay.com/pricing/) / [settlements](https://razorpay.com/docs/payments/settlements/).
The website review checklist includes About, Contact, **pricing**, Terms, Privacy and Refund/Cancellation;
explain electronic delivery and follow account-specific requests.
[Website checklist](https://razorpay.com/docs/payments/dashboard/account-settings/business-website-details/).

### 8.1 Attack tests the tester must run (all must be refused, nothing deleted)

Flip one byte of a lease, ticket, seal, `release.json` or `integrity.json`; replay a ticket on another
run; reuse a seal on a different batch; copy the lease and a protected template to "another PC"
(different fingerprint); evaluate a hand-made or Excel-made `sheets.jsonl`; run `CRATORRunner.exe` or
`main.py` directly in an enforced build; set the clock back a week; delete `state.json` and set the clock
back; edit `integrity.json` to match a changed file; install a paid release the licence doesn't cover;
offer an older release; send telemetry with an extra field or a path; call the admin API without the
Access token; ask for two tickets at once that together exceed the balance; activate a second demo on
the same PC; activate a demo inside a VM (must get 1,000).

### 8.2 Speed rules ("nothing may slow the program")

Measured before and after on the owner's PC: app start to window, sheets per second on a 500-sheet
batch, template open time, and Evaluate time. Licence work adds at most: start-up **0 ms** on the
critical path (background), per batch one ticket and one seal call (the seal never blocks the results
screen), per sheet one SHA-256 of bytes already in memory.

---

## 9. What the owner needs to do

1. **Domain:** choose and buy one (for example `crator.in`) at a registrar that sells `.in` (BigRock,
   GoDaddy, Hostinger …), or tell us the domain you already have (for example on Shopify).
2. **Cloudflare:** create a free account with your e-mail; add the domain and change its name servers
   at the registrar (we'll do it together, about 10 minutes).
3. **GitHub:** allow us to create the public repo `SiddiumCore/CRATOR-releases` (empty; only release
   files go there), or create it yourself.
4. **Signing keys:** we generate them on your PC with our tool; you choose a passphrase and keep two
   copies (an encrypted USB stick plus a password manager). Never share them.
5. **Business details for the legal pages:** business or trade name, your name, postal address,
   support e-mail, phone/WhatsApp, the grievance officer (can be you), your city for courts, refund
   window. Until then the texts carry clear placeholders.
6. **Licence terms:** confirm or change the defaults in section 1.
7. ~~**Handpicked demo schools:** names and e-mails/phones; you create their keys in the admin panel.~~
   Not needed since 13 Oct 2026: schools start the free demo themselves (ADR-028). Demo keys from the
   admin panel remain available for special cases.
8. **Later:** Razorpay account (together), Certum certificate, Udyam registration, a CA call about GST
   (future.md section 3), a lawyer's look at the Terms and Privacy policy. **Changed 17 Oct 2026:** Cashfree instead
   of Razorpay (account ready); the owner's open go-live items are in
   [[Knowledge/CRATOR/04_Runbooks/Shop Go-live|Shop Go-live]].
9. **Mac:** build and test from `mac_updates` when the Windows release is ready.
10. **Models:** the full-resolution scans for retraining, if you have them (the training results showed
    the thumbnails are the limit).
