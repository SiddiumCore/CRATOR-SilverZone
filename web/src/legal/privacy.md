---
title: Privacy policy
version: 2026-10-4
effective: 2026-10-13
review: lawyer-pending
---

## In short

- Your scans, answers, marks and results stay on your PC during local processing.
- Google AI is optional. Only selected boxes and their reading details go to Google with your own key.
- Paid licensing connects once for activation, for release when you move, and for a silent refresh only when your PC is online. No periodic renewal is needed.
- To start the demo you give your name, mobile number and e-mail; GST and billing details are optional.
- The demo checks each batch online and sends usage counts without student data.
- This website has no advertising. It uses Cloudflare Web Analytics without analytics cookies.

## Who we are

CRATOR is supplied by {{BUSINESS_NAME}}, owned by {{OWNER_NAME}}, at {{POSTAL_ADDRESS}}. Our website is {{WEBSITE_DOMAIN}}. Contact {{SUPPORT_EMAIL}} or {{PHONE_WHATSAPP}}. This draft notice covers the planned licensed CRATOR release, its licensing service and this website. App licensing, daily statistics and acceptance recording must be completed and checked before that release is published. It also explains the separate, optional connection to Google.

## Your sheets and results stay with you

Scanned sheets, student names, answers, marks, results and templates stay on the customer's PC during normal sheet processing. **These features do not upload their contents to CRATOR's servers.** Reading bubbles, offline handwriting, review, evaluation and creating reports take place locally. The current app does not upload local logs or run records. The planned statistics collector will use separate counters rather than read those files.

When you choose Google's AI reader, images cut from the selected handwriting areas go directly from your PC to Google using your own API key, the credential Google uses to authorise requests. The separate contact-reading command also sends the template's contact area to Google. These images may contain student information, including names or phone numbers. They do not pass through CRATOR's servers. Exporting or sharing results yourself is also your decision. A folder you place in a cloud-synchronised location is subject to that provider's rules.

## What leaves the PC, when and why

| Connection | Information sent | When and purpose |
| --- | --- | --- |
| Paid activation and optional silent refresh | Licence or demo key; random installation ID; hashed PC parts; app version, build and platform; operating-system name, version and build; computer type and provider details. A move request also includes the move choice. | Once at activation, and a silent licence refresh only when the PC happens to be online, using the same details as activation. Identifies the licensed PC, applies allowed-PC and demo limits, and issues fresh signed permission. Paid permission is for life on that PC. No licence renewal or periodic internet connection is required. |
| Deactivation / licence move | Key, installation ID and hashed PC parts. | When you release a PC from your licence. Counts self-service moves for planned changes only. Reinstalling Windows or CRATOR on the same PC uses no move. A fault-related support move is free and uses no self-service move. |
| Demo batch permission | Key, installation ID, hashed PC parts, a random batch ID and requested sheet count. | Before every demo batch. Reserves the scans allowed for that batch. |
| Demo completion receipt | Key, installation ID, hashed PC parts, batch-permission and batch IDs, sheets actually read, and a combined image hash. | After every demo batch, including stopped or failed ones; queued if disconnected. Unused scans are returned automatically when CRATOR next connects. The planned app checks this signed receipt before demo evaluation. A hash is a code calculated from image files, **not an image or its answers**. Individual image hashes stay in the local run record; the server receives the combined digest. |
| Usage statistics | Only a random installation ID identifies the report, with the daily groups listed below and no student data. The server links eligible installations to licence records and adds the country/region derived by Cloudflare, when available. | Planned once a day, sent separately from licence refresh; queued while offline. Reports more than 40 days old cannot be submitted. Helps improve performance, features and reliability. Compulsory for demos, with notice before activation. Paid customers may turn this off. |
| Update checks and downloads | Requests for release information and, if you choose to update, covered release files. The host sees your IP address and request headers, including the app version. | When checking for updates. CRATOR never downloads or installs an uncovered paid version by itself and first explains what it needs. Covered versions stay available to download. Currently GitHub and its release-download hosts are used. This is separate from usage statistics. IT staff can disable the current updater through its startup configuration; a school-lab setting is planned. |
| Optional Google AI reading | Images cut from selected handwriting areas, their field names, reading hints and instructions, and the expected answer format. The contact-reading command sends its configured contact area and instructions. Your own Google API key authorises the request. | When you run the AI reader, including a template test or batch using areas already set to AI, or use Read with AI. Check the saved reader choice before starting. Offline handwriting needs neither Google nor a key. |
| Start free demo in the app | School or institution name typed in the app; your name, mobile number and e-mail, and, only if you add them, your GSTIN, billing name and billing address; random install ID; PC fingerprint (hashed PC parts); computer type and provider details; app version/build/platform; Windows or other operating-system name, version and build; Terms and Privacy versions and acceptance time. | When you press **Start free demo**. Starts or resumes the demo immediately, with no key to enter. We use your contact details to help with your demo and to answer you about buying, and billing details only for your invoice if you buy. The demo also sends the usage statistics listed below. |
| Website offline activation | Paid key, installation ID, hashed PC parts, app version/build/platform and an activation request code. | After you press the activation button. Issues a signed licence file for the original PC, valid for the lifetime of the paid licence on that PC, with no renewal required. |

The licence key itself is sent over an encrypted HTTPS connection. The planned app first converts the computer's built-in identity code, system-disk identifier, Windows installation identifier where available, and motherboard identifier into hashes. Raw serial numbers are not part of its intended requests. An installation ID is a random code for this copy of CRATOR. These codes can be linked to a customer's licence, so they are not anonymous. The app's collection and transmission must be checked before release.

The app records the Terms and Privacy versions, acceptance time, installation ID and institution name when you start the free demo or activate a key. The server links this record to the licence and PC to show which agreement was accepted.

## Daily usage statistics

**Daily usage statistics are compulsory for the demo and cannot be switched off.** The demo's activation screen will state this before activation. The statistics contain **no student data**. They use only a **random installation ID**, not a licence key or hardware identifier. The server can link that ID to your licence, so it is not anonymous. If your school does not want these statistics, [contact us](/contact/) at {{SUPPORT_EMAIL}} or {{PHONE_WHATSAPP}} to ask for a short trial without the demo. A lawyer must review whether compulsory demo statistics allow valid consent before launch.

The server accepts only the listed report fields. The planned app will fill them with counts and technical labels, without sheet content. The groups are:

| Group | Fields in plain words |
| --- | --- |
| Report day and app | Calendar day; app version, build identifier and release type (stable, preview or development). Only the random installation ID identifies the report. The server records which licence it belongs to. |
| Computer | Operating-system name, version and build; processor model and core count; rounded memory in GB; graphics processor name; each screen's width and height (screen count follows from this list); language; time zone; computer type and provider details. |
| Time and batches | App starts; minutes open; batches started, finished, failed and cancelled; sheets read; median sheets per minute. |
| Review and evaluation | Number of review corrections and evaluations. No correction values, scores or answers. |
| Templates and field kinds | Templates created and edited; counts of bubble groups, codes, boxed digits and handwriting boxes used. No template name or contents. |
| Handwriting | Boxes read offline and boxes read with AI, as counts only. No crop or recognised text appears in the report. |
| Output and design | Export counts for Excel, CSV, PDF and images; sheets designed and sheets printed. |
| Guide | IDs of Guide chapters opened. No search terms. |
| Errors and crashes | Error code, exception type, module, function and count. No exception messages, tracebacks, file names or paths. |
| Health and updates | Start-up time in milliseconds; peak memory in MB; successful and failed update checks and installs; days offline. |
| Licence changes | Counts of transitions to unlicensed, demo, licensed, read-only and changed/damaged-copy states. |

The server rejects unknown report fields and checks the length and format of text. These checks cannot recognise all personal information inside an allowed field. The planned app must supply only the stated technical information; that collection is still awaiting implementation and review. The current app does not upload logs or crash reports.

## What we never request through CRATOR

The planned app will exclude scanned images, student names, phone numbers written on sheets, recognised handwriting, answers, marks, result rows, raw hardware serials, file or folder paths, template names or contents, PC names and Windows user names from licensing requests and usage reports. This exclusion must be checked in the app before release. Optional Google reading sends the selected image areas and reading details to Google directly, as described above.

Please do not put student information, keys or API credentials in a support email. The app and offline activation page are for adults representing institutions. We do not ask for sample student sheets or remote access under this notice. If you voluntarily send personal data in correspondence, tell the grievance officer so we can restrict access and arrange deletion. That is outside the app's normal data flow; a future support service involving student data would need a separate agreement and notice.

## Website traffic, cookies and browser storage

Our pages set no cookies and show no advertising. Our fonts are served from this site. The only outside script is Cloudflare Web Analytics, which we use to count page visits; Cloudflare says it uses no cookies or local storage and does not fingerprint visitors. Cloudflare, which hosts the site, may set a strictly necessary security cookie only if one of its security checks (for example a challenge page) runs. The website saves your chosen dark or light theme in local storage when available. This is only a display preference; the pages also work when storage is unavailable. The offline activation page uses JavaScript. Our form code keeps details only in memory while the page is open and does not save them in browser storage. It asks the browser not to save form entries. Your browser or password manager may still retain information under your own settings. The browser may cache public website files and retain ordinary history or downloads.

Cloudflare receives IP addresses and request information to deliver and secure the website and API. Our licensing service uses the connecting IP address briefly to limit abuse, then stores only a one-way hash made with a private secret in an abuse counter. The counter expires within two days of its latest use and expired counters are removed by daily cleanup. It does not add the raw IP address to its abuse counters or usage reports. The hash may still identify repeated requests. Cloudflare and GitHub may process network data under their own policies; we cannot promise that hosting providers never see or retain IP addresses.

The offline link carries activation data in the URL fragment, which is not sent in the initial page request. The page removes it from the visible address/history entry after reading, shows only the key's last five characters, and sends the activation data only after your button press. The original link or QR code is sensitive: do not share it publicly. The downloaded CRATOR.licence contains the signed permission and belongs on the intended PC.

## Purposes, legal grounds and our roles in India

The school or institution decides why and how student data is used on its own PC. It is the **Data Fiduciary**, meaning the organisation responsible for those decisions, for that student data under the Digital Personal Data Protection Act, 2023, when the relevant provisions apply. Supplying locally running software does not give us that student data: CRATOR does not process it on its servers. The institution must arrange its lawful basis, parent notices and consent where required, appropriate access, retention and backups.

For customer contacts, licence records, terms acceptances and linked technical information, {{BUSINESS_NAME}} determines the purposes and is the Data Fiduciary, responsible for deciding how that information is used, when those provisions apply. Cloudflare is the planned provider of our hosting and database services. An administrative copy in Google Sheets, if enabled, will hold licence, customer and usage exports with restricted staff access. The export excludes stored licence keys and template-protection keys. Staff must keep student information and keys out of its notes and correspondence. Disclosures to authorities take place only where legally required. We do not sell this information or use it for targeted advertising.

The DPDP Act and Rules 2025 have phased commencement. The principal customer-facing processing duties are scheduled about **May 2027**, following the November 2025 notifications; we will check the applicable commencement notifications before launch and update this notice if needed. Until then, the Information Technology Act, 2000 and the Information Technology (Reasonable Security Practices and Procedures and Sensitive Personal Data or Information) Rules, 2011 apply where relevant. We do not claim that ordinary contact details are automatically sensitive personal data under those Rules.

| Purpose | Ground and choice |
| --- | --- |
| Respond to support correspondence | Information you voluntarily provide for that request; consent where required and, once applicable, a use allowed under DPDP section 7(a) only where its conditions are met. No unrelated marketing. |
| Activate, release, refresh and administer a licence | Necessary information disclosed before activation; specific informed consent where required, or an applicable statutory permitted use. Having a contract is **not** a standalone DPDP legal basis. Refusal may prevent activation because we cannot allocate a licensed PC. |
| Demo contact and billing details | Given by you on the demo screen, with notice there and a link to this policy; consent where required. Used to help with your demo, reply about buying and, if you buy, prepare your GST invoice. No unrelated marketing; we do not sell them. Billing details are optional. |
| Daily usage statistics | The demo's activation screen will state that statistics are compulsory before activation. Paid customers have a separate off switch. If your school does not want demo statistics, contact us to ask for a short trial without the demo. A lawyer must check whether requiring these statistics for a demo allows valid consent under DPDP. |
| Record acceptance, address complaints, prevent abuse | Limited records needed for the stated service/security purposes, using consent or a specific permitted use as applicable. Legal obligations and claims may require some records to be kept. |

We will provide the required separate, clear notice and consent controls as the DPDP duties take effect. This policy does not itself turn browsing, silence or a pre-ticked box into consent. We do not rely on a general European-style “legitimate interests” basis under DPDP.

## Children

Normal sheet processing does not send children's sheet data to CRATOR's servers. The planned statistics collector must preserve that boundary before release. Free-demo activation is for school staff and adult representatives. Do not enter a child's contact details in the school name or send their work to support. The institution remains responsible for applicable children's-data duties, including verifiable parental consent where required. Before optional AI is used on a child's handwriting, the institution must decide whether that transfer is lawful and permitted by Google's terms. If a child's data is sent to us in correspondence, contact {{GRIEVANCE_EMAIL}} for removal.

## Optional Google AI: a separate decision

We recommend a **billing-enabled paid Google API key** for any handwriting that contains student data. Google's unpaid services may use submitted content to develop products and permit human review; their terms instruct users not to submit personal, confidential or sensitive information to unpaid services. A paid key is not a promise of zero retention: Google still processes data for service security and legal purposes and may process it outside India. Review [Google's Gemini API terms](https://ai.google.dev/gemini-api/terms) and the applicable data-processing terms before choosing the feature.

You control the key and pay Google directly. CRATOR's licensing servers do not receive your Google key or crops. Staff must review AI output before using it. Leave the AI reader unused to keep handwriting reading local.

## Storage, international transfers and retention

The website and licensing service are built for Cloudflare hosting and database services; deployment is still pending. Cloudflare's distributed infrastructure may process data outside India. We do not promise an India-only database location. A restricted administrative copy in Google Sheets, if enabled, is also subject to Google's international processing. Google AI and GitHub update traffic are separate external connections. We will respect applicable Indian transfer restrictions as they take effect and use appropriate provider contracts and access controls.

| Record | Retention and reason |
| --- | --- |
| Daily usage reports | About 400 days; daily cleanup removes older reports. Covers year-on-year product reliability comparisons. |
| Rate-limit records | Expire two days after their latest use and are removed by daily cleanup; actual removal can follow on the next daily run. Limits spam and activation abuse. |
| Unfinished demo tickets | About 37 days before daily cleanup. Completed seals and relevant licence events follow the licence-record period. |
| Licence, PC, acceptance and customer records | **Proposed operational period:** the life of the licence plus three years after expiry or closure, for support, moves and ordinary contract disputes. A perpetual licence has no automatic end; request closure when no longer needed. Keep only required records if a dispute or statutory obligation needs longer. |
| Support correspondence | **Proposed operational period:** up to 12 months after the last contact if no licence is taken; licence-related correspondence follows the licence period. |
| Future sales invoices / tax records | Retain for the applicable statutory accounting/tax period once sales begin, which may be longer than three years. This site currently has no checkout and collects no card or UPI credentials. |

The proposed customer/enquiry periods require an owner-operated deletion process before sale; they are not automatic database expiry today. We will explain any lawful retention exception when responding to an erasure request. The hosting provider controls its backup and operating-record deletion schedules; this draft does not promise an unverified backup deletion time. Local files on your PC follow your own retention choices.

When the relevant DPDP duties start, Rules 6 and 8 include one-year retention duties for security/processing records. We must check how those duties apply to the two-day abuse-counter cleanup before they start, and publish any changed period. The two-day period above describes the current rate-limit database, not a promise to override future law.

## Security

Production connections use HTTPS. The server digitally signs licence permissions to let the app detect changes or forgery. Signature checking and hashing of PC identifiers in the launch app are still pending. The server looks up keys using a hash made with a private secret and encrypts recoverable key copies. Abuse counters also use hashes made with that secret. In production, the administrative service requires Cloudflare Access sign-in and checks proof of that sign-in; deployment and access settings must be checked before launch. Reports have a fixed list of fields, size limits and format checks.

We limit disclosures and access to the stated purposes and keep records of administrative actions. No security measure guarantees complete protection. Protect the PC account, USB licence files, backups, keys and exported reports. This is not a claim that all local result files are encrypted. When legally required, we will notify affected people and the relevant authority of a personal-data breach. Once the relevant DPDP duty applies, we must notify the Data Protection Board without delay and submit a detailed report within 72 hours, unless a lawful extension applies.

## Your choices and rights

In the planned launch app, paid users can turn **usage statistics off in Settings → Privacy and data**. This does not turn off activation, licence release, a silent licence refresh when online, demo accounting or chosen update checks. Paid licences do not need periodic renewal. Demo statistics are compulsory, with notice before activation; [ask us for a short trial without the demo](/contact/) if your school does not want them. The planned launch app's “See exactly what CRATOR sends” viewer will show the queued daily report. Do not confuse statistics with optional AI: choose the offline reader separately.

Write to {{GRIEVANCE_EMAIL}} to ask what customer/licensing information we hold, correct it, request deletion, withdraw consent or raise a complaint. Include your institution and a contact address; use only the last five key characters initially. We will verify your authority with proportionate information, not student scans. If withdrawing required licensing consent makes the service impossible, we will explain the consequence and any remaining lawful retention. Local student data must be requested from the school; we cannot retrieve it from your PC.

Once the relevant DPDP provisions apply, sections 11–14 let you ask about the information held about you, correct or delete it, raise a complaint, and nominate someone to exercise your rights if you die or become unable to act. You may complain to the Data Protection Board after using the required grievance route. These are statutory rights when in force; we accept correction and deletion requests now under applicable law and this notice. We will explain any refusal and your available remedy.

## Grievance officer and response times

| Contact | Detail |
| --- | --- |
| Officer | {{GRIEVANCE_OFFICER_NAME}} |
| Email | {{GRIEVANCE_EMAIL}} |
| Phone / WhatsApp | {{PHONE_WHATSAPP}} |
| Postal address | {{POSTAL_ADDRESS}} |

The SPDI Rules 2011, rule 5(9), require grievances to be addressed within **one month** of receipt. We acknowledge complaints within **48 hours** and resolve them within **one month**; the acknowledgement and resolution timings also meet the Consumer Protection (E-Commerce) Rules 2020 when applicable. These are calendar periods, not working-day extensions. The DPDP Rules require a published grievance period no longer than 90 days once applicable; our stated one-month period is shorter. Ordinary support replies are targeted within one to two working days during {{SUPPORT_HOURS}}.

## Changes and contact

We publish the version and effective date with this notice. Material new processing will receive a clear notice and fresh consent where required before it begins. We will not silently expand statistics to include sheet content. For questions use {{SUPPORT_EMAIL}}; for rights or complaints use {{GRIEVANCE_EMAIL}}. Our postal address is {{POSTAL_ADDRESS}}.
