# CRATOR: making it a product you can sell

*Research for the owner, written 7 October 2026. Nothing here is built yet. Read it over a few days, mark what you agree with, and we decide together before anything is implemented.*

**How each topic is laid out.** Each section answers your question in this order: **short answer**, **what I found**, **options**, **my recommendation**, **cost and effort**, **your decision**.

**Labels used throughout:**
- **[Lawyer]**: needs a lawyer's confirmation.
- **[CA]**: needs a chartered accountant's confirmation.
- **[Unverified]**: I could not confirm it from a primary source.

All prices and limits were checked on 7 October 2026. The sources are listed at the end.

---

## 0. Read this first: what the research found

Several findings change the plan, and some are problems that exist today.

| # | Finding | Why it matters | What to do |
|---|---|---|---|
| 1 | **The updater can't reach customers.** It checks `api.github.com/repos/SiddiumCore/OMR/releases/latest`, but that repository is **private**. Checked today, an anonymous request gets **HTTP 404**. | Every installed copy shows "Could not check for updates" forever. | Publish releases from a separate **public "releases" repository** (free), and sign the update files (5.10). |
| 2 | **The build ships LGPL libraries in a way the LGPL doesn't allow.** pyzbar bundles `libzbar-64.dll` and `libiconv.dll` (LGPL-2.1). opencv-python bundles an FFmpeg DLL (LGPL-2.1). Both sit inside a one-file, UPX-compressed EXE. | The LGPL requires that users can replace those DLLs, and that your terms allow reverse engineering of them. Both clash with a closed licence. | pyzbar is only a fallback for when zxing-cpp is missing, so **remove it**. **Leave out the FFmpeg DLL**: CRATOR reads no video. (5.6) |
| 3 | **OMRChecker's licence: checked, and you are safe.** OMRChecker was **GPL-3.0 until 26 July 2024** and MIT after. I compared CRATOR's original files with the full upstream history. CRATOR contains a feature (`enable_evaluation_table_to_csv`) that upstream first added on **26 October 2024**. So CRATOR came from the **MIT** version. | GPL would have forced CRATOR to be open source. MIT allows closed, paid software as long as the MIT notice stays, and it already does (`THIRD_PARTY_NOTICES.md`). | Nothing to fix. Keep the notice. **Update 7 October 2026:** the engine is now CRATOR's own code, so no OMRChecker code ships and the notice is gone from the product (5.6). |
| 4 | **The demo's limits can be bypassed today.** Templates are plain `template.json` files in `%APPDATA%\CRATOR\templates\<id>\`, so copying the folder *is* an export. The run record (`.crator/run.json`, `sheets.jsonl`) is plain JSON, so someone could fill it from an Excel file and then evaluate it. | Blocking the export button alone won't stop either. | Demo templates are encrypted and tied to the PC. Demo runs carry a server "seal", and evaluation requires that seal. (5.3) |
| 5 | **Self-destruct traps would expose *you* to legal action.** Deleting files on someone's PC can fall under IT Act s.43 (compensation) and s.66 (up to 3 years or ₹5 lakh). Antivirus also flags this behaviour as malware. | It would hurt paying customers more than crackers. | Detect tampering and **refuse to run**; never delete or damage anything. (5.1) |
| 6 | **20,000 free scans is about 5 years of a typical school's use.** A 500-student school with 8 tests a year scans about 4,000 sheets a year. | The demo could replace the paid product for many schools. | Your call. Options in 5.3. |
| 7 | **GST may apply from your first sale.** India's official IT-sector FAQ treats ready-made software unlocked with licence keys as **goods** (HSN 8523). Selling goods to another state requires GST registration from the first sale. | Different from the usual "₹20 lakh threshold" for services. | Ask a CA; registering voluntarily is likely simplest. **[CA]** (section 3) |
| 8 | **Microsoft's cheap signing service is not available in India.** Azure "Artifact Signing" ($9.99/month) accepts individuals only from the USA/Canada and organisations only from a list of countries without India. | You need a normal certificate from a certificate authority. | Certum Standard (~€209/year, cloud) or SSL.com. (5.10) |
| 9 | **An EV certificate no longer removes the Windows warning instantly.** Microsoft changed this in 2024. EV and the cheaper OV now build reputation the same way. | Don't pay extra for EV. | Buy OV. (5.10) |
| 10 | **Apps Script can't check Razorpay's payment notifications.** Its web apps can't read request headers, and Razorpay's signature is sent in a header. | Your "Excel + Apps Script" idea needs a workaround for payments. | Verify each payment by asking Razorpay's API directly, or use a Cloudflare Worker (free). (5.9) |
| 11 | **GitHub Pages can't host a shop.** Its terms forbid sites aimed at commercial transactions. | Plan the website accordingly. | Put the checkout on **Cloudflare Pages** (free, commercial use allowed). (5.9) |
| 12 | **Gemini's free tier is unsafe for student data.** Google may use free-tier content to improve its products, and humans may review it. Google's terms say not to send personal information to unpaid services. | CRATOR's optional AI reads student names and mobile numbers. | Tell customers to use a **billing-enabled (paid) key**, and say so in the Terms. (5.5) |
| 13 | **Most of India's new data-protection law isn't in force yet.** The main duties under the DPDP Act and Rules 2025 start around **13 May 2027**. Until then the IT Act's "reasonable security" rules apply. | You need a **privacy policy and a grievance officer** from day one anyway. | Both are included in 5.5. |

---

## 1. The recommended setup, on one page

**What the customer experiences:**
1. They download a **signed installer** from your website.
2. They try the **demo**, which needs internet and counts scans on your server.
3. They buy on your website. The key appears on screen and arrives by email.
4. They type the key in CRATOR, which activates online once and then works offline. It renews quietly when online.
5. Updates arrive **signed**, and CRATOR checks the signature before installing anything.

**What you run (nearly all free):**

| Piece | Service | Cost |
|---|---|---|
| Website, pricing, download, policies, checkout page | Cloudflare Pages | Free |
| Licence server (activation, renewals, demo credits, payments) | Cloudflare Worker + D1 database | Free (100,000 requests/day); $5/month if you outgrow it |
| Admin panel (keys, PCs, demos, pause/revoke) | A web page behind Cloudflare Access (your Google login only) | Free (up to 50 users) |
| Google Sheet view of licences, if you like Sheets | Apps Script pulls a copy every night from the server | Free |
| Payments | Razorpay | 2% per sale (UPI included), no setup or yearly fee |
| Emails with keys | Resend free tier (100/day) or Apps Script MailApp | Free |
| Downloads and updates | Public GitHub "releases" repo (or Cloudflare R2) | Free |
| Code signing | Certum Standard OV, cloud signing | ~€209 / year |
| Build that is hard to reverse | Nuitka 4 (free), optionally Nuitka Commercial | Free, or €250 / year |
| Your domain (e.g. crator.in) | Any registrar | ~₹1,000 / year **[Unverified]** |

**Total running cost:** about **₹25,000–50,000 a year**, mostly code signing and the optional Nuitka Commercial, plus 2% of sales. A lawyer review of the Terms and a CA consultation are one-time costs on top.

---

## 2. Topic by topic

### 5.1 Making the code hard to dissect

**Short answer:** today anyone can recover nearly all of CRATOR's Python source in minutes. Building with **Nuitka**, which compiles Python into native machine code, closes that door; then protect the AI models. No protection is unbreakable, so the real money-protection is **licensing** (5.2).

**What I found**
- **Today:**
  - `CRATOR.spec` and `CRATORRunner.spec` are plain PyInstaller one-file builds with no protection.
  - Tools like `pyinstxtractor-ng` unpack the EXE. **PyLingual** (published at IEEE S&P 2025) aims for "perfect decompilation" of Python 3.6–3.12, and CRATOR uses 3.10.
  - The AI models (`src/generic/models/*.onnx`) are copied in as plain files.
  - PyInstaller removed its old encryption option in version 6.0 (2023); it was never real protection anyway.
- **Nuitka 4.0** (22 April 2026):
  - Turns Python into C and then into machine code. There is **no Python bytecode left to decompile**.
  - A skilled reverse engineer with Ghidra/IDA can recover *logic* as C-like pseudocode, but not your original code. Names, structure and comments are gone. LLMs can help interpret that pseudocode but **cannot rebuild your source**.
  - Text strings stay visible unless encrypted; Nuitka Commercial encrypts them.
- **Nuitka's licence is safe for closed software.** The compiler is AGPL-3.0, but its **Runtime Library Exception v1.0** explicitly allows "proprietary Python programs" without the result becoming AGPL. I read the exception text itself.
- **Nuitka Commercial** (€250/year, €400 with priority support) adds:
  - encrypted constants and data files (it can hide the ONNX models inside the program);
  - encrypted error tracebacks;
  - protection against DLL swapping;
  - an anti-debugger plugin.
- **The "trap" idea** (a .bat that deletes files when someone inspects the app) would hurt you:
  - **It triggers on innocent customers.** Antivirus and company security tools run every new EXE in a sandbox, and backup and sync tools look like "inspection" too. A trap would delete *paying* customers' data.
  - **It is treated as malware.** Anti-debug plus self-deletion is how malware behaves. Defender and SmartScreen flag it, and a certificate authority can revoke your signing certificate.
  - **Legal risk:** IT Act **s.43** (compensation for damaging or deleting data), **s.66** (up to 3 years or ₹5 lakh if done dishonestly) and **s.65** (destroying source code: up to 3 years or ₹2 lakh). "It's my software" does not permit damaging *their* computer.

**Options**

| Option | Protection | Cost | Effort | Main risk |
|---|---|---|---|---|
| PyInstaller (today) | None | Free | — | Source is fully recoverable |
| PyInstaller + PyArmor 9 Pro | Medium (obfuscated, but bytecode still in memory) | $89 once | Low–medium | Slower code in some modes; still Python underneath |
| Cython for key modules | Low–medium (only the modules you choose) | Free | Medium | Partial coverage; refactoring |
| **Nuitka 4 folder build** | **High** | **Free** | **Medium** | Slower builds; DLL collection needs testing |
| + Nuitka Commercial | High, plus hidden models and strings | €250/year | Low on top | Subscription |
| + VMProtect / Themida / Enigma | Very high on native code | $249–999 | Medium–high | **Heavy antivirus false positives**; overkill |

**My recommendation**
1. **Move to Nuitka, as a folder build** (not one-file, which looks like malware to antivirus because it unpacks itself). Keep PyInstaller for quick development builds and use Nuitka for releases.
2. **Encrypt the ONNX models** and load them only into memory (onnxruntime accepts model bytes), or use Nuitka Commercial to embed them. A skilled attacker can still dump memory, but casual copying stops. Optionally give each customer a slightly different model as a hidden watermark, so a leak can be traced.
3. **Obfuscate the web UI bundle** with javascript-obfuscator. It's cheap to do, but the UI is not your crown jewel.
4. **Add a tamper check that refuses to run:** at start-up, CRATOR checks its own files against signed hashes and shows "This copy has been modified" if they don't match. It never deletes anything.
5. **Skip** VMProtect, Themida and Enigma: they bring antivirus trouble for little gain.

**Be realistic about the threat.** Bubble reading with OpenCV can be rebuilt by any good engineer, whatever you hide. What actually loses you money is **casual sharing**: one licence copied to 30 lab PCs, or the ZIP passed to a sister school. That is a **licensing** problem (5.2), not a decompiling problem.

**Cost and effort:** free (Nuitka), or €250/year with Commercial. About **3–5 days** to migrate and test (multiprocessing "spawn", onnxruntime DLLs, barcode DLLs, the models).

**Your decision:** Nuitka yes? Nuitka Commercial (€250/year) now or later?

---

### 5.2 Licensing

**Short answer:** your Sheet + Apps Script idea **works**, if the server *signs* its answers. But I recommend a **Cloudflare Worker** as the licence server: equally free, faster, more robust, and able to verify payments. You can still see everything in a Google Sheet.

**How licensing works, in plain words**
1. **The key** (for example `CRTR-7KQ2M-9XWPD-…`) is just a lookup number, a bit like an order number.
2. **On activation,** CRATOR sends the key plus a **fingerprint of the PC** to your server.
3. **The server checks** the key is paid, not paused, and has a free seat.
4. **The server replies with a lease:** a small file that says "this key, this PC, valid until 6 November". It is **digitally signed** with a private key that only your server has (Ed25519).
5. **CRATOR checks the signature** with a public key built into the app. Nobody can forge a lease without your private key, even if they fake the server.
6. **The lease lasts 30 days** and renews silently whenever the PC is online. If a PC stays offline past the lease, CRATOR goes **read-only**: results stay visible, but new scans stop. A running batch is never interrupted, and data is never touched.

**Why the signature matters.** Without it, a cracker points CRATOR at a fake server that always answers "valid". With it, the fake server can't produce a valid signature.

**What I found about Apps Script**
- **What works:**
  - It can sign answers with RSA-SHA256 (`Utilities.computeRsaSha256Signature`).
  - `LockService` makes a credit counter safe against two requests at once.
- **Limits:**
  - About **30 requests at once** for your account (the "Execute as me" deployment runs everything as you).
  - **1–3 seconds** per call **[Unverified]**.
  - Every answer comes through a redirect.
  - It **can't see headers or the caller's IP**, so it can't rate-limit demo abuse by IP.
  - A Sheet holds at most 10 million cells; daily data from 2,000 PCs fills that in about a year.
- **"Works forever" isn't guaranteed:**
  - Google switched off all old (Rhino) Apps Script code on **31 January 2026**, forcing a migration.
  - Developers report projects suspended as "phishing" with no working appeal.
  - There was a Workspace incident on 13 March 2026.

**What I found about Cloudflare Workers + D1**
- **Free tier:** 100,000 requests/day; D1 5 million rows read and 100,000 written per day.
- **The jump in cost is small:** $5/month if you outgrow it.
- **Strong cryptography:** Ed25519 signing is built in.
- **No sleep:** it never pauses when idle; Supabase's free tier, by contrast, pauses after a week.
- **Long-term stability:** Cloudflare guarantees deployed Workers keep running.
- **Abuse protection:** it sees the caller's IP, so it can rate-limit.
- **Admin page:** **Cloudflare Access** (free for up to 50 users) protects it with your Google login.
- **Caution:** since 1 September 2026, a free-tier daily limit makes requests fail until 05:30 IST, so keep an eye on usage.

**Commercial services, for comparison**
- **Keygen:** excellent design (signed responses; matches 2 of N machine components); free "Dev" tier up to 100 active users. Its paid prices load dynamically **[Unverified]**.
- **Cryptlex:** $100/month, or $300/month with usage metering.
- **LicenseSpring:** free tier of 1,000 API calls/month, too small.
- **Lemon Squeezy / Gumroad:** licence keys come with payments, but they aren't signed and don't work offline. Both are also awkward for Indian sellers (PayPal-only payouts; Stripe's successor service excludes India).

**Backends compared**

| | Apps Script + Sheet | **Cloudflare Worker + D1** | Keygen Cloud | Cryptlex |
|---|---|---|---|---|
| Cost | Free | **Free → $5/month** | Free up to 100 users, then paid | $100–300/month |
| Signed answers | RSA (good) | **Ed25519 (best)** | Ed25519 | Yes |
| Speed / capacity | 1–3 s, ~30 at once | **Fast, 100k/day** | Fast | Fast |
| Can see IP (stop abuse) | No | **Yes** | Yes | Yes |
| Maintenance | Low, but forced migrations and suspension risk | **Very low** | None | None |
| Effort for us | Lowest | **Low–medium** (~400 lines + admin page) | Medium | Low |

**Recommended design** (details in the sources)
- **Keys:** `CRTR-XXXXX-XXXXX-XXXXX-XXXXX`, random. The server stores only a hash of each key.
- **Seats:** each key allows N PCs. Customers can **move** a licence to a new PC themselves 1–2 times a year (old PC deactivated); after that you reset it from the admin panel.
- **Lease:** 30 days, warnings from day 23, read-only after day 30. Renewed daily when online.
- **Pause or revoke:** the next renewal brings a signed "paused" or "revoked" status. An offline PC finds out when its lease ends, so lease length is your "revoke delay".
- **Clock tricks:** CRATOR remembers the latest time it has seen, including the server's time. If the PC clock is set back by more than a day, it asks to go online.
- **Server down:** the lease covers it, and CRATOR never blocks start-up waiting for the internet.
- **Your own domain** (e.g. `lic.crator.in`) instead of `script.google.com` or `workers.dev`. Indian ISPs have blocked developer domains before (raw.githubusercontent.com in 2023), and your own domain lets you switch backends without shipping a new app.
- **Signing key safety:** back up the server's private key **offline** (two copies). If it leaks, anyone can make licences. If it's lost, you can't issue new ones. The lease format carries a key ID, so the key can be rotated.

**Machine fingerprint:** how CRATOR recognises "the same PC"

| Identifier | Survives Windows reinstall | Cloned lab PCs | Easy to fake |
|---|---|---|---|
| SMBIOS UUID (motherboard) | Yes | Different per board ✓ | Hard on real PCs |
| System disk serial | Yes | Different ✓ | Medium |
| MachineGuid (Windows) | **No** | **Same on cloned images** | Easy (registry) |
| Board / BIOS serial | Yes | Often "To be filled by O.E.M." on assembled PCs | Hard |
| MAC address | Yes | Different | Easy |
| CPU ID | — | **Same for the same CPU model** | — |

- **Rule:** it's the same PC if **at least 2 of 4** match (SMBIOS UUID, disk serial, MachineGuid, board serial).
- **Placeholder values** like all-zero UUIDs or "Default string" are ignored.
- **The rule copes with reinstalls and lab clones:**
  - A reinstalled Windows keeps the motherboard and disk, so it counts as the same PC.
  - Cloned lab PCs share a MachineGuid but have different motherboards, so they count as different PCs, which is correct.
- **Note:** Windows 11 removed the `wmic` tool in 2026, so CRATOR must read these values through WMI directly.

**My recommendation:** Cloudflare Worker + D1 on your own domain, signed 30-day leases, the 2-of-4 fingerprint, and a nightly copy into a Google Sheet so you can browse it like Excel. If you strongly prefer to start with Apps Script, it can work for the first customers, but plan to move.

**Cost and effort:** free (Worker), plus a domain. About **1–2 weeks** for the server, activation in the app, the admin page and tests.

**Your decision:** Worker (recommended) or Apps Script? Lease length (30 days?). PCs per key, and how many self-service moves per year?

---

### 5.3 The demo (20,000 scans)

**Short answer:** this is possible and quite robust if **the demo counts scans on your server**, not on the PC. Reinstalling or deleting the app won't reset it. Templates and evaluation need two extra protections, described below.

**How it works**
1. **First run:** CRATOR sends the PC fingerprint and gets a demo account. If the fingerprint is already known (a reinstall), it gets the **same** remaining balance back. Even a clean Windows reinstall doesn't reset it, because the motherboard and disk are unchanged.
2. **Before a batch,** CRATOR **reserves credits** online in chunks (say 250). The server subtracts them safely and returns a signed credit token valid for 6 hours.
3. **After the batch,** CRATOR sends a summary and gets back a **signed seal** for that run. Unused credits go back to the balance.
4. **At zero,** the demo is over **on that PC, permanently**.
5. **Offline,** the demo finishes its current chunk and stops. The demo requires internet; your offline exam-centre PCs are paying customers, not demo users.

**Closing the loopholes you asked about**
- **"Download the template they make":**
  - Copying the folder is an export today (finding 4), so a disabled button isn't enough.
  - In the demo, templates are **encrypted with a key bound to that PC and demo account**, and marked "demo". CRATOR refuses to open a demo template on any other PC.
  - When the customer buys, the server re-issues the key, so their templates carry over.
- **"Evaluate only outputs from the software, not from Excel":**
  - In demo mode, Evaluate accepts only runs that carry a valid **server seal**.
  - A hand-made `sheets.jsonl` has no seal, so it is refused.
  - Review corrections stay allowed; every sealed sheet has already cost a credit.
- **Virtual machines** (a common way to get endless demos): CRATOR detects VMs (VMware, VirtualBox, etc.) and either blocks the demo there or gives only 1,000 scans.
- **One build, not two:**
  - The demo is the same CRATOR with demo permissions inside the signed lease.
  - A separate demo build is just as easy to patch, and the server seals do the real gate-keeping.

**What it can't stop:** a skilled cracker who patches the program. Nuitka (5.1) makes that much harder, and the server-side seals mean a patched demo still can't evaluate. This stops reinstall-and-retry and casual tricks, which covers almost everyone.

**About the number.** 20,000 free scans is roughly **5 years** for a 500-student school with 8 tests a year. Options:
- **(a) Keep 20,000:** a strong hook, but many small schools may never pay.
- **(b) 2,000 scans:** enough to test with real batches.
- **(c) 30 days or 2,000 scans, whichever comes first.**
- **Addition:** a small **"DEMO" watermark** on checked sheets and the PDF report, which stops demo output being used for real results.

My suggestion: (b) or (c), plus the watermark.

**Cost and effort:** included in 5.2's server; about **3–5 extra days** for seals, template encryption, VM detection and tests.

**Your decision:** how many free scans (or a time limit)? DEMO watermark yes or no? VM policy: block, or 1,000 scans?

---

### 5.4 Sending usage data (telemetry)

**Short answer:** yes, but keep it small, privacy-first and honest. It helps you catch bugs, see how CRATOR is used, and spot one key on many PCs. It must **never** include student data.

| Collect (daily, sent with the licence renewal) | Never collect |
|---|---|
| Random install ID (not a hardware ID), licence or demo ID | Scans, student names, answers, marks |
| App version and build, Windows version | **File and folder paths:** they often contain school or student names |
| CPU model, cores, RAM | Windows user name, PC name |
| Sheets and runs per day, sheets per minute | Raw IP address (store only the state or country) |
| Error and crash codes, licence state, days offline | Anything typed into templates |

**How it works**
- **Batching:** collected locally and sent in one small message per day, catching up after offline days.
- **Opt-out:** paid customers can **switch off usage statistics** in Settings. The licence check itself stays.
- **Demo:** scan counting is part of the demo, so it can't be switched off there.

**Piracy value:** it shows one key on many fingerprints, activations far apart, unknown builds, and demo scans beyond the credits issued. It won't see a crack that removes the check-in, so it detects sharing, not cracking.

**Law:** a random ID and PC specs alone are arguably not personal data. They **become** personal data once linked to a named buyer's licence key. So treat them as personal data: minimal, disclosed in the privacy policy, opt-out for statistics (5.5).

**Your decision:** collect this minimal set? Opt-out for paid users (recommended)?

---

### 5.5 Terms and Conditions (EULA) and Privacy Policy

**Short answer:** yes, and they can be strong under Indian law **if acceptance is recorded properly**. Below is the clause plan. I write the full text once you decide the open points, and **a lawyer reviews it before launch**.

**What makes it enforceable in India**
- **Indian Contract Act 1872:** governs the agreement. **IT Act s.10A:** an electronic contract isn't invalid just because it's electronic. *Trimex v Vedanta* (Supreme Court, 2010) upheld a contract made over email.
- **Hyperlinked terms:** *Oravel Stays v Nikhil Bhalla* (Delhi HC, 2024) held website terms binding where the agreement expressly refers and links to them.
- **Unfair terms:** courts can strike down one-sided terms in standard contracts (*LIC v CERC*, Supreme Court 1995), so keep them fair.
- **How acceptance should work in practice:**
  - Show the full terms in the installer **and again at first run**, with an unticked "I agree" box.
  - Store a **record of acceptance**: terms version, date and time, install ID, licence key, and the institution name typed in. Send it to the server on activation.
  - Ask again when the terms change materially.
  - Also accept the terms at checkout.

**Copyright points that shape the wording**
- **Copyright Act s.14(b)** gives you the rights in a computer program, including the right to sell or rent copies.
- **What s.52(1)(aa)–(ad) lets every lawful user do:**
  - make a back-up copy;
  - make adaptations needed to use the program as supplied;
  - get information needed to make an independent program work with it;
  - observe or study how it works.

  A contract may not be able to take these away **[Lawyer]**, so every restriction starts with "*except where the law expressly permits*". That keeps the rest of the clause enforceable.
- **Penalties for pirated use:** s.63B, *knowingly using an infringing copy of a computer program*, carries 7 days to 3 years plus ₹50,000–₹2 lakh. s.65A covers circumventing protection measures. However, users who disable *surveillance* features don't commit an offence (s.65A(2)(f)), which is another reason telemetry should be honest and opt-out.

**Data and privacy points**
- **Student data:** CRATOR processes everything **locally**. The school or institute decides how student data is used, so it is the **Data Fiduciary** under the DPDP Act. You are neither fiduciary nor processor, because the data never reaches you.
  - **This changes if** you ever receive sample sheets, crash dumps with file names, remote-support access or cloud backups. You would then need a data-processing contract.
- **Children's data** (parental consent and so on) is the **school's** duty under DPDP s.9. The Terms say the customer confirms it has a lawful basis.
- **Your own data** (buyers' names, emails, phones; licence and telemetry data) makes you a Data Fiduciary for *that* data.
  - **Required:** a privacy notice, reasonable security, breach notification (the Board within 72 hours for the detailed report, from 2027), a contact for questions, and grievances resolved within 90 days.
  - **Penalties** go up to ₹250 crore for security failures (from about May 2027).
- **Until May 2027,** IT Act s.43A and the SPDI Rules 2011 require a **privacy policy** and a named **grievance officer** who resolves complaints within one month. **[Lawyer]**: whether s.43A covers a sole proprietor.
- **E-Commerce Rules 2020**, which apply when you sell from your website:
  - show your legal name, address and contact details, and a **grievance officer**;
  - acknowledge complaints within 48 hours and resolve them within one month;
  - no pre-ticked consent boxes.
  - The **2026 amendment (from 1 January 2027)** adds a yearly self-audit for "dark patterns" and shows prior prices when you advertise discounts.
- **The optional AI (Gemini) feature:**
  - It sends cut-out handwriting images and box labels **directly from the customer's PC to Google**, using **their own key**.
  - Google is the customer's processor, and data may be processed outside India.
  - Google's free tier may use the content and allow human review, so the Terms tell customers to use a paid key.
  - Google's terms also restrict apps "directed towards or likely to be accessed by" under-18s. CRATOR is used by staff, but **[Lawyer]** should look at this.

**EULA clause plan** (27 clauses; each becomes 1–3 paragraphs)
1. Parties, acceptance, and the clicker's authority.
2. Definitions.
3. **Licence grant:** per PC, internal use, perpetual or for a term; moving to a new PC requires deactivating the old one.
4. **Activation and checks:** what is sent (key, fingerprint, version). A failed check only means demo or read-only mode, **never** deleting or locking data.
5. **Demo licence:** limits, "as is", evaluation only.
6. **Restrictions:** no copying, modification, reverse engineering, circumvention, rental, key sharing or removing notices, each "except where law permits".
7. **Paid modification / source licence:** available only under a separate written, paid agreement. This is your "not modified unless sold" rule.
8. Ownership: the licence is not a sale; feedback may be used freely.
9. **Third-party components:** their own licences prevail (THIRD_PARTY_NOTICES).
10. **Data stays local:** you never receive scans, templates, student data or results.
11. **The customer is the Data Fiduciary:** consents, its own PC security, backups.
12. **Optional AI:** off by default; the customer's own Google key; data goes directly to Google; use a paid key.
13. **Licensing and telemetry data:** exactly what is collected (matches 5.4).
14. Fees, payment, GST.
15. **Refunds and cancellation:** for example within 7 days if CRATOR doesn't work on their PC; a refund revokes the key.
16. Delivery: by email and on screen within minutes.
17. **Updates and support:** what is included, for how long, support hours.
18. **Accuracy:** OMR, ICR and AI results are probabilistic; the user must check them, especially flagged and AI-read fields, before publishing.
19. Warranty disclaimer, to the extent law allows.
20. **Limitation of liability:** no liability for indirect or exam-outcome losses; cap at the fees paid in the last 12 months. **[Lawyer]**
21. Indemnity: for the customer's data use, consents and breaches.
22. **Termination:** material breach not cured in 15 days; customer data always stays with the customer.
23. Export and sanctions compliance.
24. Changes to the terms, with re-acceptance.
25. **Governing law:** Indian law; courts at **[your city]**. Optional arbitration (sole arbitrator appointed **by agreement**, never unilaterally, per *CORE v ECI-SPIC*, Supreme Court 2024).
26. **Grievance officer:** name, email, phone; acknowledge within 48 h, resolve within 1 month.
27. General: entire agreement, severability, no assignment by the customer, notices, force majeure.

**Privacy Policy plan** (13 items)
1. Who you are, and contact details.
2. What you **never** collect: scans, students, results.
3. What you collect: buyer details; billing via Razorpay (cards never reach you); licence key, fingerprint, version; opt-out telemetry.
4. Purposes and legal grounds.
5. The AI feature: data flows from the customer to Google, never to you.
6. Who you share data with: hosting, payments, email, tax authorities only; no selling of data.
7. Where the servers are.
8. **How long data is kept:** licence records for the licence life plus tax retention; logs at least 1 year.
9. Security.
10. **Rights:** access, correction, erasure, nomination, withdrawing consent, complaining to the Board; grievances resolved within 90 days.
11. Breach notification.
12. Children: you don't knowingly collect children's data.
13. Changes and effective date.

**The website also needs** (Razorpay requires these to go live): Terms, Privacy, **Refund & Cancellation**, **Shipping/Delivery** ("delivered electronically within minutes"), **Contact Us** and **About Us** (registered name and address).

**Cost and effort:** drafting about 1–2 days on my side. A lawyer's review is a one-time cost **[Unverified: varies widely]**.

**Your decision:** your city for jurisdiction? Grievance officer: you, with a support email and phone? Refund window (7 days?)? Arbitration or courts only?

---

### 5.6 A CRATOR licence instead of MIT, open-source duties, and registrations

**Short answer:** CRATOR becomes **proprietary, "All rights reserved"**. This is allowed. Since 7 October 2026 CRATOR contains no OMRChecker code, so its MIT notice is no longer needed (see "Done" below). You still clean up two LGPL libraries (finding 2).

**Files to add**
- `LICENSE`: "Proprietary software. © 2026 [your legal name]. All rights reserved. Use is governed by EULA.txt." There is currently **no LICENSE file** in the repo.
- `EULA.txt`: the agreement from 5.5.
- `PRIVACY.md`.
- `THIRD_PARTY_NOTICES`: **generated automatically** on every release, and shown in the app (About).

**Can the MIT notice be removed from the EXE?** (owner's question, 7 October 2026)

- **Not while CRATOR contains OMRChecker's code.** MIT's one condition is that the notice is "included in all copies or substantial portions". Removing it while keeping the code would infringe the OMRChecker author's copyright.
- **It does not let anyone modify or sell CRATOR.** "Permission is hereby granted … to deal in the Software" is the OMRChecker author granting rights in *his* code, as he published it. A licence can only grant what the licensor owns.
  - CRATOR's own code, and your changes to the derived files, are yours under the EULA.
  - Anyone can already download OMRChecker free from GitHub, so the notice in CRATOR gives them nothing extra.
  - Commercial products ship such notices all the time: Windows, the iPhone's Settings → Legal, Chrome.
- **MIT wording will be in the EXE either way.** React, FastAPI, onnxruntime and others are MIT too, and their notices must ship. The achievable goal is to make it **unmistakable** that these permissions cover only those components.
- **Measured today:**
  - About **4,150 of CRATOR's ~54,000 Python code lines (under 8%)** are still identical to OMRChecker, across 35 files. The React UI is entirely CRATOR's.
  - 517 of those lines are OMRChecker's own test suite (`src/tests`), and 546 are the old evaluation (`src/evaluation.py`, used only by the legacy path).
  - The rest, about 2,500–3,000 lines, is used by the engine: the template model, marker and page alignment, feature alignment, bubble reading, schemas and some utilities.

**Two ways forward:**
1. **Now (small):** keep the notice and scope it.
   - A header in THIRD_PARTY_NOTICES: "CRATOR is proprietary … each notice below applies only to the component it names, as published by its authors, and grants no right in CRATOR or in CRATOR's own code or changes."
   - A matching EULA clause (clause 9).
   - Show it only under About → Open-source notices, not during install.
   - Nuitka compiles the code, so nothing extractable remains.
   - Don't ship OMRChecker's test suite or legacy-only code.
2. **Later (to remove it completely):** replace the remaining derived engine code with CRATOR's own, **independently written** implementation.
   - Write it from our own design and tests, not by editing the old lines. Copyright protects code, not ideas, so the same approach in new code is fine.
   - Prove the results are identical on all sample batches and the speed is the same.
   - Confirm with the similarity check that almost no identical lines remain.
   - Then delete the notice. **[Lawyer]**: confirm the new code is independent.
   - About **2–4 weeks**.

**Done (7 October 2026): way 2 is built** (`Knowledge/CRATOR/05_Decisions/ADR-024 - Own Sheet Engine.md`).
- The derived engine (about 5,000 lines with the legacy runner and the old evaluation) is replaced by CRATOR's own `src/engine` (about 1,250 lines), written fresh with its own structure and names.
- **Same results:** 6,886 sheets compared old against new, 0 differences in pages, alignment, answers and statistics.
- **Faster:** 1.7–2.3× the reading speed (400 Silverzone sheets: 4,701 → 8,848 a minute with 24 workers; your 1,289 scans: 5,106 → 11,546).
- **Similarity check:** every CRATOR Python file against OMRChecker at the fork point and today. The only matches left are two 3-line template examples listing the file format's key names (`preProcessors`, `CropOnMarkers`, `relativePath`). Those are names in a file format, kept so existing templates still work.
- The marker images were byte-identical to an OMRChecker sample. They are replaced with CRATOR's own drawn marker.
- OMRChecker's test suite and legacy code are deleted.
- OMRChecker's sample scans stay in the source repository only, as test data with their licence (`samples/NOTICE.md`). They are never in a build.
- `THIRD_PARTY_NOTICES.md` no longer carries the OMRChecker licence. It keeps the scoping header for the other components (React, FastAPI and so on are MIT too).
- Still worth doing: the **[Lawyer]** confirmation that the new code is independent. The git history shows how it was written, which is useful evidence.

**Your "no modification unless sold" rule**
- The EULA forbids all modification.
- Modification or source access is offered only under a separate **paid Source / Modification Licence**. It sets scope, fee, confidentiality, who owns changes, and no redistribution.
- The narrow s.52 exceptions remain by law.

**Open-source check of what CRATOR ships**

| Component | Licence | Risk | Action |
|---|---|---|---|
| OMRChecker-derived code | **MIT** (fork is from after 26 Oct 2024) | None since 7 Oct 2026 | Nothing ships any more (ADR-024); the `samples/` test scans never enter a build |
| pyzbar → libzbar, libiconv DLLs | LGPL-2.1 | **High** | **Remove pyzbar** (only a fallback; zxing-cpp does the work) |
| opencv-python → FFmpeg DLL | LGPL-2.1 | **High** | **Leave the DLL out** (no video needed) |
| chardet (if bundled) | LGPL | Medium | Check the build; leave it out |
| certifi | MPL-2.0 | Low | Keep its licence |
| numpy, pandas, Pillow, matplotlib, reportlab, XlsxWriter, openpyxl, FastAPI, uvicorn, rich, zxing-cpp, pypdfium2, onnxruntime, React, etc. | MIT / BSD / Apache / PSF | Low | Include their notices |
| PP-OCR models | Apache-2.0 | Low | Licence text, and note that they were converted to ONNX |
| Geist fonts | OFL-1.1 | Low | Include the OFL |
| PyInstaller bootloader | GPL with an exception that allows any licence | None | — |
| Nuitka output | AGPL compiler + **Runtime Library Exception** (allows proprietary) | None | — |

**Ongoing process:**
- After every release, list what the build actually contains (every DLL and `.pyd`) and run `pip-licenses` and `license-checker`.
- The build fails if a new licence appears that isn't on the allowed list (MIT/BSD/Apache/PSF/ISC/Zlib/OFL).

**Copyright registration (optional but useful)**
- Copyright exists automatically; registration gives **prima facie evidence** in court (s.48).
- **Fee: ₹500** per work (Form XIV, copyright e-filing).
- **What you deposit:** the **first 10 and last 10 pages of source code**. CRATOR began as a fork of OMRChecker; since 7 October 2026 none of its code remains. Ask how to word that history **[Lawyer: wording]**.
- **Timeline:** a 30-day objection window, then examination (no fixed deadline).
- **Keep records** of your own design and review work. Much of CRATOR was written with AI help, and Indian law on authorship there is unsettled **[Lawyer]**.

**Trademark "CRATOR" (recommended)**
- Use **™** now; **®** only after registration (falsely claiming ® is an offence).
- **Classes:** **9** (downloadable software) and **42** (software services); optionally **16** (printed OMR sheets) and **41** (conducting exams).
- **Fee: ₹4,500 per class** when filed online by an individual, startup or small enterprise (₹9,000 otherwise).
- **Process:**
  1. File, then examination.
  2. Publication, then a **4-month opposition** window.
  3. Registration, valid 10 years.
  - Roughly 12–24 months if nobody objects **[Unverified]**.
- **Before filing,** search the IP India database, including **phonetic** search, because **CRATOR sounds like "CREATOR"**. A trademark attorney's search opinion is worth it.

**Cost and effort:** licence files free; copyright ₹500; trademark ₹9,000 for 2 classes; about 1 day for the LGPL clean-up and the notice generator.

**Your decision:** file the trademark (which classes)? Register copyright? Offer a paid source licence at all?

---

### 5.7 An admin panel

**Short answer:** yes. Once you sell to more than a handful of customers, you need one place to see and control licences. It's free with the recommended setup.

**What it does**
- **Licences:** create keys, set seats and expiry, pause, revoke, extend.
- **PCs:** see each licence's PCs; reset a PC (after a motherboard change); allow a move.
- **Demos:** fingerprint, scans used and left, last seen; extend a demo for a promising school.
- **Payments:** order, payment ID, invoice; mark refunds (which revokes the key automatically).
- **Telemetry:** active PCs, versions in use, error spikes.
- **Manual sales:** "Generate key" for schools paying by purchase order or bank transfer.
- **Export:** CSV export, plus the nightly Google Sheet copy.

**How:** a small web page served by the Worker, protected by **Cloudflare Access** so only your Google account gets in (free for up to 50 users). If you choose Apps Script instead, the same actions become a **custom menu in the Sheet**.

**Effort:** about 2–3 days, included in 5.2's estimate.

---

### 5.8 PCs without internet

**Short answer:** making internet **mandatory for activation** is right. Offer two ways to do it, and make offline licences **yearly** so they expire on their own.

1. **Easiest:** connect the PC to a **phone hotspot** for 2 minutes, activate, disconnect. Then it works offline until the lease runs out.
2. **No connection possible at all:**
   1. CRATOR shows a **QR code** containing the key, the fingerprint and a one-time code.
   2. The school scans it with a phone, which opens your activation page.
   3. The page gives a **signed licence file**, which they copy to the PC with a pen drive.
   - Cryptlex, LicenseSpring and Keygen all do it this way.
3. **Last resort:** a long code typed by hand (about 100 characters).

**Offline licences** can't be renewed or revoked remotely, so make them **term-bound**: valid for the paid year, renewed with a new file next year. Price them yearly. The clock check (5.2) stops the obvious "set the date back" trick.

**Your decision:** phone hotspot only, or also the QR/licence-file route? Should offline licences be yearly?

---

### 5.9 Payments and delivering keys

**Short answer:** **pay on your website, not inside the app.** CRATOR's "Buy" button opens the browser on your checkout, with the PC and edition already filled in. After a **verified** payment the key appears on screen and by email, the database updates itself, and CRATOR can even pick up the key automatically.

**Why the website:**
- **No card data in the app:** with a gateway's own checkout you stay in the lightest card-security category (PCI "SAQ A").
- **Payment methods:** UPI apps, QR codes and bank OTP pages work best in a real browser.
- **Prices change without an update:** you can adjust them without shipping a new CRATOR.
- **Others do the same:** Bandicam, Sublime Text and TallyPrime all work this way.

**Gateway: Razorpay**
- **Fees:** **2%** on everything including UPI (+18% GST on the fee); up to 3% on international cards.
- **No setup or yearly fee;** money arrives the next working day.
- **KYC for an individual:** PAN, Aadhaar, bank account, plus **two business proofs**, e.g. **Udyam registration** (free) and a GST certificate.
- **Alternatives:** Cashfree (1.95% on cards), PayU (2%), PhonePe PG (1.99%). **Stripe** is invite-only in India.

**The flow, step by step**
1. **Buy** in CRATOR opens `https://crator.in/buy?pc=<id>&edition=school`.
2. **Your server creates an order.** The **price is set on the server**, never by the page, so nobody can tamper with it.
3. **The customer pays** in Razorpay's checkout (UPI, card or netbanking).
4. **The server verifies the payment twice:**
   - the checkout's signature (HMAC of order and payment);
   - and it asks Razorpay's API that the payment is **captured**, with the right amount and order.
5. **It generates the key once per order.** If the page is refreshed, the same key is shown again.
6. **The key is shown** with a Copy button and **emailed**. If CRATOR is still open, it fetches the key and activates by itself.
7. **A safety net every 10–15 minutes** catches "paid but closed the tab" (sends the key) and **refunds or disputes** (revokes the key).
8. **Schools that pay by purchase order or bank transfer:** you click "Generate key" in the admin panel.

**With Apps Script instead:** it can't verify Razorpay's notifications, because it has no headers. It *can* do steps 4–7 by checking the checkout signature and asking Razorpay's API, plus a timed safety-net trigger. That works, but a Worker is cleaner.

**Scan packs:** bought the same way. The pack is credited to the licence on the server and appears in CRATOR at the next renewal, or immediately if online. Codes can't be reused after a reinstall, because the server tracks them.

**International buyers (later):**
- **Paddle** (5% + 50¢) accepts Indian individuals and handles foreign taxes; payouts arrive in USD.
- Razorpay's international cards work too, but GST "export" rules need a **Letter of Undertaking**, which itself needs GST registration.
- New RBI rules from **1 October 2026** may require an Export Declaration Form for software exports. **[CA / bank]**

**Your decision:** website checkout (recommended)? Razorpay? International sales now or later?

---

### 5.10 Removing the Windows warning: code signing, an installer, safe updates

**Short answer:** buy an **OV code-signing certificate** (~€209/year), sign every file, and ship a **real installer**. The warning won't vanish on day one: Windows builds trust over a few weeks of clean downloads. But it softens immediately, and Smart App Control accepts signed apps at once. About **1.5–3 weeks** in total, mostly waiting for identity checks.

**Why the warning appears**
- **The "downloaded from the internet" mark:** Windows tags downloaded files, and when a ZIP is extracted, every file inside is tagged too.
- **SmartScreen checks two things:** who signed the file, and whether that file is known. Unsigned files show "Windows protected your PC" on **every** new version. Signed files build reputation under **your name**, so later versions show the warning less and less.
- **EV certificates no longer skip this** (Microsoft, 2024). Don't pay extra for EV.
- **Windows 11's Smart App Control** blocks unknown unsigned code, but **allows signed code** from trusted authorities immediately. It checks every DLL, so unsigned `.pyd` files can cause "part of this app has been blocked".

**Certificates for an individual in India**

| Option | Cost / year | Available to you? | Notes |
|---|---|---|---|
| Azure Artifact Signing | $120 | **No** (India not eligible) | — |
| **Certum Standard (cloud, SimplySign)** | **€209** (€169 with a smart card) | **Yes:** passport + utility bill | Phone-app login; automating it in a build pipeline is awkward |
| SSL.com IV + eSigner cloud | $129 + $180 (20 signings/month) | Yes: ID + selfie | Official GitHub Action; more signings cost more |
| SSL.com IV + YubiKey | $129 + $379 once | Yes | Signs only on the PC with the key plugged in |
| EV (any provider) | $249–972 | Mostly companies | **No extra benefit any more** |
| Microsoft Store (MSIX) | Free | Yes (free registration since Sept 2025) | No warnings, but needs a packaging refactor; many labs block the Store |

**Rules that apply to every certificate**
- **Certificates now last at most 460 days** (CA/B Forum ballot CSC-31, from 1 March 2026). Multi-year plans arrive as re-issues, and identity is re-checked yearly.
- **The private key must live on a hardware token or in a cloud vault** (since 2023). You never get a downloadable file.
- **Whose name is on the certificate is what users see.** If you plan to form a company within about 3 months, buy it in the company's name. Otherwise sign as yourself now; switching later resets the reputation.

**What gets signed, step by step**
1. Build as a **folder build** (not one-file) with **UPX off**. Both one-file builds and UPX trigger antivirus heuristics.
2. **Sign** your EXEs and every DLL/`.pyd` that isn't already signed: `signtool sign /fd SHA256 /tr <timestamp URL> /td SHA256 …`. The timestamp keeps signatures valid after the certificate expires.
3. **Build the installer and sign it too.**
4. **Verify** with `signtool verify /pa /all`, then test on a clean Windows 11 VM with Smart App Control on, using a file downloaded through a browser.
5. If Defender flags it, submit it to Microsoft's Security Intelligence portal ("software developer"); takes several days.

**A real installer (instead of the ZIP)**
- **Inno Setup:**
  - What it gives you: Start-menu entry, uninstaller, per-user or per-PC install.
  - **Silent install for labs:** `/VERYSILENT /ALLUSERS`.
  - **Licence:** commercial users with more than USD 5,000 revenue are asked to buy a licence (perpetual, 2 years of updates; price shown only at checkout).
- **NSIS:** free, but more scripting.
- **MSIX:** clean, but it makes the install folder read-only, which breaks CRATOR's own updater.
- **Winget:** later, so labs can run `winget install CRATOR --silent`.

**Make updates tamper-proof** (this also fixes finding 1)
1. Publish releases from a **public releases repository**: free, unlimited bandwidth, files up to 2 GB, unchangeable ("immutable") releases. Build in your private repo and upload with a token limited to that releases repo.
2. **Sign a `release.json`** (version, minimum version, expiry, file hashes) with an **offline Ed25519 key**. CRATOR holds **two** public keys (current and backup) and checks the signature **before trusting anything**.
3. **Refuse downgrades** (never install a version older than the newest one seen) and **refuse stale metadata**, so an attacker can't freeze users on an old, vulnerable version.
4. Check the **Windows signature of the downloaded CRATOR.exe** (publisher name) before running it.
5. **Crash-safe installs:** each version goes in its own folder and the switch happens in one step, so a power cut never leaves half-old, half-new files.
6. **Lab mode:** a setting that turns off in-app updates so IT staff can push new versions silently.

**Mac:**
- **Why it's needed:** since macOS 15, users can no longer simply right-click to open an unsigned app.
- **Cost:** Apple Developer Program, $99/year.
- **Work involved:** signing and notarising takes about 2–4 days.
- **Purchase risk:** several Indian developers reported being unable to buy the programme in June 2026.
- **Recommendation:** defer unless Mac customers appear. Indian schools mostly use Windows.

**Cost and effort:** ~€209/year (Certum) plus possibly an Inno Setup licence. About **3–6 days** of build work plus **1–5 working days** of identity checks.

**Your decision:** certificate in your name now, or wait for a company? Certum (cheaper) or SSL.com (easier to automate)? Inno Setup or NSIS? Mac now or later?

---

## 3. Things you didn't ask about but need

1. **Business and tax [CA]**
   - **Udyam (MSME) registration:**
     - free, needs only Aadhaar;
     - counts as a Razorpay business proof;
     - gives tender benefits under the MSE procurement policy: free tender documents, no earnest money deposit.
   - **GST:** see finding 7. Registering voluntarily is likely simplest; coaching institutes can then claim the 18% back.
     - **Downside:** schools usually can't claim GST back, so for them the price is 18% higher.
     - **Government buyers** deduct 2% GST-TDS on contracts above ₹2.5 lakh.
   - **Income tax:** the **Income-tax Act 2025 applies from 1 April 2026**. The old presumptive schemes are now in section 58. Selling licences looks like *business* (6% of digital receipts treated as profit) rather than a *profession* (50%). **[CA]**
   - **Sole proprietorship or company:**
     - A proprietorship is fine for schools.
     - An **LLP or Pvt Ltd** matters when you want **limited liability** (a misread affects exam results) or larger exam-body tenders.
     - Startup India recognition and its tax holiday require a company or LLP.
2. **Website** (Cloudflare Pages): product page, pricing, download, the in-app guide online, the legal pages (5.5), and a contact page with the grievance officer.
3. **Support:**
   - an email and a WhatsApp Business number with stated hours;
   - replies within 1–2 working days;
   - a free licence move when a PC is replaced.
4. **Release discipline:**
   - version numbers and release notes;
   - signed files and hashes;
   - a clean-VM test before each release;
   - keeping the last version ready for rollback.
5. **Key safety:** keep the licence-signing key and the update-signing key **offline, in two places** (for example an encrypted USB plus a password manager). Losing them is costly; leaking them is worse.
6. **AI guidance for customers:** the settings and guide recommend a **paid** Gemini key for student data (finding 12).
7. **Pricing.** Local benchmarks:
   - Addmen OMR ₹15,000 / ₹30,000 one-time;
   - EVAL OMR ₹20,000;
   - Alpha OMR ₹4,999–9,999 a year;
   - Remark Office OMR US$1,295;
   - scanning bureaus ₹1.50–5 per sheet;
   - TallyPrime lifetime ₹22,500 (shows that Indian institutions understand "lifetime + optional renewal").

   **An example structure to discuss** (numbers are only a starting point):

   | Product | Price | Includes |
   |---|---|---|
   | School licence | ₹9,999 per PC + GST, lifetime for the major version | 1 year of updates and 10,000 scans |
   | Institute licence | ₹19,999 per PC | 50,000 scans and priority support |
   | Scan packs (never expire) | 10k ₹1,999 · 50k ₹7,499 · 2 lakh ₹24,999 · 10 lakh ₹99,999 | — |
   | Optional updates renewal | about 20% a year | CRATOR keeps working without it |
   | Exam bodies | quoted per exam | — |

   Heavy users then pay ₹0.10–0.20 per sheet, far below a bureau's price.
8. **Schools' IT reality:**
   - silent install;
   - per-PC licences that survive reimaging (the fingerprint rule);
   - no forced updates during exam season (lab mode).

---

## 4. Costs at a glance

| Item | One-time | Per year | Per sale |
|---|---|---|---|
| Domain | — | ~₹1,000 **[Unverified]** | — |
| Cloudflare (site, server, admin, R2) | — | ₹0 (or $60 if outgrown) | — |
| Code signing (Certum Standard) | — | ~€209 (≈₹21,000) | — |
| Nuitka Commercial (optional) | — | €250 | — |
| Inno Setup licence (once revenue passes USD 5,000) | price at checkout | — | — |
| Razorpay | ₹0 | ₹0 | 2% (+GST on the fee) |
| Trademark, 2 classes | ₹9,000 (+ attorney if used) | — | — |
| Copyright registration | ₹500 | — | — |
| Lawyer review of Terms and Privacy | varies **[Unverified]** | — | — |
| CA (GST, entity, tax) | varies | yearly filing | — |
| Apple Developer (only if Mac) | — | $99 | — |

---

## 5. Suggested order of work

| Phase | What | Effort (mine) | Waiting on you / others |
|---|---|---|---|
| **0. Fix and clean (free)** | Public releases repo and repointed updater; folder build with UPX off; remove pyzbar; leave out FFmpeg DLL; LICENSE file; licence-notice generator | 2–3 days | — |
| **1. Business basics** | — | — | You: Udyam, CA call (GST, entity), domain, Razorpay account, trademark search |
| **2. Legal texts** | Draft EULA, Privacy, Refund, Shipping, Contact/About | 1–2 days | Lawyer review |
| **3. Licence server** | Worker + D1, activation, leases, fingerprint, demo credits and seals, admin page, Sheet mirror, telemetry | 1.5–2.5 weeks | Your decisions in 5.2–5.4 |
| **4. Payments** | Website on Cloudflare Pages, Razorpay checkout, verified key delivery, safety net, scan packs | 3–5 days | Razorpay approval |
| **5. Hardening and trust** | Nuitka release build, model encryption, tamper check, signing, installer, signed updates, crash-safe updater, lab mode | 1–1.5 weeks | Certificate identity check (1–5 days) |
| **6. Launch** | Clean-VM tests, first signed release, Microsoft submission if flagged, watch telemetry | 2–3 days | — |
| **Later** | Microsoft Store, winget, Mac signing, company certificate, international (Paddle) | — | — |

---

## 6. Your decisions (tick as you go)

1. Licence server: **Cloudflare Worker** (recommended) or Apps Script?
2. Lease length: 30 days? Seats per key? Self-service moves per year?
3. Demo: 20,000 scans, 2,000, or "30 days or 2,000"? **DEMO watermark** on outputs? VM policy (block, or 1,000 scans)?
4. Telemetry: collect the minimal set in 5.4? Opt-out for paid users?
5. Offline PCs: phone hotspot only, or also QR + licence file? Should offline licences be yearly?
6. Payments: website checkout with Razorpay? International sales now or later?
7. Pricing model and numbers (perpetual + scan packs? yearly renewal?).
8. Business: proprietorship now? Register for GST voluntarily? (CA)
9. Code signing: in your name now, or wait for a company? Certum or SSL.com?
10. Build protection: Nuitka now? Nuitka Commercial (€250/year)?
11. Installer: Inno Setup or NSIS?
12. Legal: your city for courts? Arbitration? Grievance officer contact? Refund window?
13. Trademark classes (9 + 42; also 16, 41?) and copyright registration?
14. Paid source / modification licence: offer it or not?
14b. OMRChecker notice: **done 7 October 2026**: the engine was rewritten and the notice removed (5.6). Remaining: a lawyer's confirmation, if wanted.
15. Mac: now or later?

---

## 7. Glossary

- **Activation / lease:**
  - *Activation* means CRATOR asks your server once to bind a key to a PC.
  - The *lease* is the signed permission it gets back, valid for a number of days.
- **Ed25519 / RSA signature:** a mathematical seal. Only the holder of the private key can make it, and anyone with the public key can check it. It is how CRATOR knows an answer really came from your server.
- **Fingerprint:** a set of hardware identifiers (motherboard UUID, disk serial and so on) that recognise a PC.
- **Nuitka:** a compiler that turns Python into native machine code, so there is no Python code left to recover.
- **PyInstaller:** today's packager. It bundles Python bytecode, which is easy to turn back into source.
- **OV / EV certificate:** code-signing certificates. OV (organisation or individual validated) is the normal one; EV (extended validation) is pricier and no longer gives a SmartScreen advantage.
- **HSM / token:** hardware that keeps a private key so it can't be copied off. Required for code signing since 2023.
- **SmartScreen / Smart App Control:** Windows' download-reputation check, and Windows 11's stricter app blocker.
- **Mark of the Web:** the "downloaded from the internet" tag Windows puts on downloaded files.
- **LGPL / GPL / AGPL:** "copyleft" open-source licences:
  - **GPL** requires software built on it to be open too.
  - **LGPL** allows closed software but requires users to be able to replace the LGPL library.
  - **AGPL** is like GPL, and also covers software used over a network.
- **MIT / BSD / Apache:** permissive licences. Use freely, keep the notice.
- **Data Fiduciary / Data Processor (DPDP Act):**
  - The *fiduciary* decides why and how personal data is processed (here, the school, for student data).
  - The *processor* processes on its behalf (here, Google, for the optional AI).
- **Merchant of Record:** a company (like Paddle) that legally sells on your behalf and handles foreign taxes.
- **Webhook:** a notification the payment gateway sends to your server when a payment happens.
- **Cloudflare Worker / D1 / Pages / Access:** respectively Cloudflare's small server programs, its database, its website hosting, and its login gate for private pages.
- **Udyam:** India's free MSME registration.

---

## 8. Sources (accessed 7 October 2026)

**Code protection**
- Nuitka 4.0 release (22 Apr 2026): https://nuitka.net/posts/nuitka-release-40.html
- Nuitka Commercial: https://nuitka.net/commercial.html
- Nuitka constants/data encryption: https://nuitka.net/doc/commercial/protect-constants-data.html
- Nuitka licence (AGPL-3.0) and Runtime Library Exception v1.0: https://github.com/Nuitka/Nuitka/blob/develop/LICENSE.txt , https://github.com/Nuitka/Nuitka/blob/develop/LICENSE-RUNTIME.txt
- PyLingual (IEEE S&P 2025): https://pylingual.io , https://github.com/syssec-utd/pylingual
- pycdc: https://github.com/zrax/pycdc
- PyArmor pricing: https://jondy.github.io/paypal/index.html , https://pyarmor.readthedocs.io/en/latest/licenses.html
- VMProtect: https://vmpsoft.com/vmprotect/purchase/
- Themida: https://www.oreans.com/Themida.php
- Enigma: https://enigmaprotector.com/
- IT Act 2000: https://indiankanoon.org/doc/1965344/

**Licensing, demo, telemetry, admin**
- Apps Script quotas (2026-09-03): https://developers.google.com/apps-script/guides/services/quotas
- Apps Script web apps (event object, no headers): https://developers.google.com/apps-script/guides/web
- Utilities (RSA/HMAC): https://developers.google.com/apps-script/reference/utilities/utilities
- Rhino shutdown (31 Jan 2026): https://developers.google.com/apps-script/guides/v8-runtime/migration
- Header feature request (open since 2017): https://issuetracker.google.com/issues/67764685
- Workers limits (2026-09-05): https://developers.cloudflare.com/workers/platform/limits/
- Workers pricing (2026-10-02): https://developers.cloudflare.com/workers/platform/pricing/
- D1 limits: https://developers.cloudflare.com/d1/platform/limits/
- D1 free-tier enforcement (2026-09-01): https://developers.cloudflare.com/changelog/post/2026-09-01-d1-free-tier-limit-enforcement/
- Workers Web Crypto (Ed25519): https://developers.cloudflare.com/workers/runtime-apis/web-crypto/
- Supabase pricing: https://supabase.com/pricing
- Vercel Hobby (non-commercial): https://vercel.com/docs/plans/hobby
- Keygen pricing / docs: https://keygen.sh/pricing/ , https://keygen.sh/docs/api/signatures/ , https://keygen.sh/docs/api/machines/
- Cryptlex: https://cryptlex.com/pricing , https://cryptlex.com/docs/licensing-models/offline-licenses
- LicenseSpring: https://licensespring.com/pricing , https://docs.licensespring.com/sdks/tutorials/licensing-scenarios/air-gapped-licensing
- Lemon Squeezy supported countries: https://docs.lemonsqueezy.com/help/getting-started/supported-countries
- Stripe Managed Payments eligibility: https://docs.stripe.com/payments/managed-payments/eligibility
- Win32_ComputerSystemProduct: https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-computersystemproduct
- WMIC removal: https://support.microsoft.com/help/5067470
- Cloudflare Zero Trust free plan: https://blog.cloudflare.com/teams-plans
- ISP blocking of a GitHub domain (2023): https://www.medianama.com/2023/11/223-github-subdomain-blocked-isps/

**Payments, tax, pricing**
- Razorpay pricing (May 2026): https://razorpay.com/pricing/
- Razorpay KYC documents: https://razorpay.com/docs/payments/business-types-kyc-documents/
- Razorpay website requirements: https://razorpay.com/docs/payments/dashboard/account-settings/business-website-details/
- Razorpay webhooks: https://razorpay.com/docs/webhooks/validate-test/ , https://razorpay.com/docs/webhooks/best-practices/
- Razorpay checkout signature: https://razorpay.com/docs/payments/payment-gateway/web-integration/standard/build-integration/
- EDF requirement (2026-09-21): https://razorpay.com/blog/understanding-the-new-edf-filing-requirement-for-services-exporters/
- Cashfree: https://www.cashfree.com/payment-gateway-charges/
- PayU: https://payu.in/pricing/
- PhonePe PG: https://www.phonepe.com/business-solutions/payment-gateway/pricing/
- Stripe India invite-only: https://support.stripe.com/questions/stripe-accounts-are-invite-only-in-india
- Paddle countries: https://www.paddle.com/help/start/intro-to-paddle/which-countries-are-supported-by-paddle
- RBI Payment Aggregator Directions (2025-09-15): https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=61218
- RBI FEMA export regulations (from 2026-10-01): https://www.rbi.org.in/Scripts/BS_FemaNotifications.aspx?Id=13277
- CBEC IT/ITeS GST FAQ (software with encryption keys as goods): https://gstcouncil.gov.in/sites/default/files/2024-02/sectoral-faq-it-ite.pdf
- CGST Rule 46 (tax invoice): https://taxinformation.cbic.gov.in/content/html/tax_repository/gst/rules/cgst_rules/active/chapter6/rule46_v1.00.html
- Presumptive taxation: https://www.incometaxindia.gov.in/w/tax-on-presumptive-basis-in-case-of-certain-businesses
- Udyam: https://udyamregistration.gov.in/Default.aspx
- Startup India: https://www.startupindia.gov.in/content/sih/en/startupgov/startup_recognition_page.html
- MSE procurement policy: https://en.vikaspedia.in/viewcontent/schemesall/schemes-for-entrepreneurs/procurement-and-marketing-support/public-procurement-policy-ppp-for-mses-order-2012
- GitHub Pages limits (no commercial transactions): https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits
- Cloudflare Pages limits: https://developers.cloudflare.com/pages/platform/limits/
- Resend pricing: https://resend.com/pricing
- PCI SAQ A FAQ: https://blog.pcisecuritystandards.org/faq-clarifies-new-saq-a-eligibility-criteria-for-e-commerce-merchants
- OMR software prices: https://techjockey.com/category/omr-software/windows (2026-10-05) , https://www.capterra.in/software/1096928/Alpha-OMR , https://buy.remarksoftware.com/products/remark-office-omr
- TallyPrime prices: https://tallysolutions.com/buy-tally/

**Law**
- DPDP Rules 2025, G.S.R. 846(E), 13 Nov 2025: https://egazette.gov.in/WriteReadData/2025/267650.pdf
- DPDP Act 2023: https://www.meity.gov.in/static/uploads/2024/06/2bf1f0e9f04e6fb4f8fef35e82c42aa5.pdf
- DPDP phased rollout: https://www.azbpartners.com/bank/indias-digital-personal-data-protection-act-phased-rollout-and-key-compliance-milestones/
- DPDP enforcement trackers (Jul/Sep 2026): https://www.recordinglaw.com/world-laws/world-data-privacy-laws/india-data-privacy-laws/dpdp-act-implementation-status/ , https://judicio.ai/blogs/india-dpdp-act-enforcement-tracker
- Copyright Act 1957: https://copyright.gov.in/Copyright_Act_1957/chapter_xi.html , https://copyright.gov.in/Copyright_Act_1957/chapter_xiii.html
- IP India fees and checklist (2026-10-06): https://ipindia.gov.in/forms-official-fees , https://ipindia.gov.in/check-list
- Copyright (Amendment) Rules 2021 (deposit pages): https://singhania.in/blog/copyright-amendment-rules-2021
- Trimex v Vedanta (SC 2010): https://webapi.sci.gov.in/jonew/judis/35946.pdf
- Oravel v Bhalla (Del HC 2024): https://www.livelaw.in/high-court/delhi-high-court/delhi-high-court-arbitration-clause-terms-conditions-hyperlink-website-agreement-256420
- Click-wrap overview: https://www.livelaw.in/articles/analyzing-the-landscape-of-click-wrap-agreements-245917
- Contracting out of fair dealing: https://spicyip.com/2020/05/reverse-engineering-and-aarogya-setu-app-contracting-out-of-fair-dealing.html
- CORE v ECI-SPIC (SC 2024): https://www.scobserver.in/journal/equality-in-public-private-contracts-the-supreme-courts-judgment-in-the-core-arbitration-case-strikingdown-unilateral-appointments/
- Gemini API Additional Terms (2026-04-28): https://ai.google.dev/gemini-api/terms
- E-Commerce Amendment Rules 2026: https://www.indialaw.in/md/blog/consumer/consumer-protection-e-commerce-amendment-rules-2026/
- E-Commerce Rules 2020 summary: https://khaitanco.com/thought-leaderships/Stricter-Regulations-on-E-Commerce-The-Consumer-Protection-E-Commerce-Rules-2020
- Lilavati Trust (SC 2019, "consumer"): https://www.supremecourtcases.com/lilavati-kirtilal-mehta-medical-trust-v-unique-shanti-developers-and-others/
- SPDI Rules 2011: https://nishithdesai.com/research-and-articles/hotline/technology-law-analysis/government-notifies-rules-with-respect-to-protection-of-data-under-the-information-technology-act-2000-5022
- OMRChecker licence history: https://github.com/Udayraj123/OMRChecker/commits/master/LICENSE , https://github.com/Udayraj123/OMRChecker/pull/200
- opencv-python (bundled FFmpeg): https://github.com/opencv/opencv-python
- pyzbar: https://github.com/NaturalHistoryMuseum/pyzbar
- PyInstaller licence: https://pyinstaller.org/en/stable/license.html
- IP India trademark fees and process: https://ipindia.gov.in/pages/trade-marks/learn/forms-and-official-fees , https://ipindia.gov.in/application-workflow/trademark-filing-process
- pip-licenses: https://pypi.org/project/pip-licenses/

**Code signing, installer, distribution**
- Microsoft code-signing options (2026-08-29): https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options
- SmartScreen reputation (2026-05-04): https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation
- Smart App Control (2026-09-30): https://learn.microsoft.com/en-us/windows/apps/develop/smart-app-control/overview
- Artifact Signing quickstart and FAQ (eligibility): https://learn.microsoft.com/en-us/azure/artifact-signing/quickstart , https://learn.microsoft.com/en-us/azure/artifact-signing/faq
- CA/B Forum ballot CSC-31 (460 days): https://cabforum.org/2025/11/17/ballot-csc-31-maximum-validity-reduction/
- Certum: https://shop.certum.eu/code-signing.html , https://www.support.certum.eu/en/required-documents/
- SSL.com: https://www.ssl.com/products/software-integrity/code-signing/iv/ , https://www.ssl.com/guide/esigner-pricing-for-code-signing/
- Microsoft Security Intelligence submission: https://www.microsoft.com/en-us/wdsi/filesubmission
- Free Microsoft Store registration (2025-09-10): https://blogs.windows.com/windowsdeveloper/2025/09/10/free-developer-registration-for-individual-developers-on-microsoft-store/
- Inno Setup licensing: https://jrsoftware.org/isorder.php
- WiX maintenance fee: https://docs.firegiant.com/wix/osmf/
- Winget submission: https://learn.microsoft.com/en-us/windows/package-manager/package/repository
- GitHub releases: https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases
- GitHub immutable releases: https://github.blog/changelog/2025-10-28-immutable-releases-are-now-generally-available/
- GitHub Actions billing: https://docs.github.com/en/billing/concepts/product-billing/github-actions
- Cloudflare R2 pricing: https://developers.cloudflare.com/r2/pricing/
- The Update Framework: https://theupdateframework.github.io/specification/latest/
- Apple Gatekeeper change (2024): https://developer.apple.com/news/?id=saqachfa
- Apple enrolment: https://developer.apple.com/support/enrollment/
- India purchase issue (June 2026): https://developer.apple.com/forums/thread/832616
