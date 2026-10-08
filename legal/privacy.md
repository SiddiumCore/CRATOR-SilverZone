---
title: Privacy policy
version: 2026-10-1
effective: 2026-10-09
review: lawyer-pending
---

## Who we are

CRATOR is supplied by {{BUSINESS_NAME}}, owned by {{OWNER_NAME}}, at {{POSTAL_ADDRESS}}. Our website is {{WEBSITE_DOMAIN}}. Contact {{SUPPORT_EMAIL}} or {{PHONE_WHATSAPP}}. This notice covers the activated CRATOR release, its licensing service and this website. It also explains the separate, optional connection to Google.

## Your sheets and results stay with you

Scanned sheets, student names, answers, marks, results and templates stay on the customer's PC. **CRATOR's servers never receive them.** Reading bubbles, offline handwriting, review, evaluation and creating reports take place locally. Your local logs and run records are not uploaded or read to make usage statistics.

There is one optional external reading feature: when you choose Google's AI reader, the selected handwriting crops go directly from your PC to Google using your own API key. Those crops may contain student information. They do not pass through CRATOR's servers. Exporting or sharing results yourself is also your decision. A folder you place in a cloud-synchronised location is subject to that provider's rules.

## What leaves the PC, when and why

| Connection | Information sent | When and purpose |
| --- | --- | --- |
| Online activation and renewal | Licence or demo key; random installation ID; hashed PC parts; app version, build and platform; operating-system name, version and build; whether it is a virtual machine and its vendor. A move request also includes the move choice. | At activation, and background renewal when online, at most once a day. Identifies the licensed PC, applies seat and demo limits, and issues fresh signed permission. Ordinary paid permission lasts up to 30 days. |
| Deactivation / licence move | Key, installation ID and hashed PC parts. | When you release a PC's seat. Records the move budget. |
| Demo batch permission (ticket) | Key, installation ID, hashed PC parts, a random batch ID and requested sheet count. | Before every demo batch. Reserves the scans allowed for that batch. |
| Demo completion receipt (seal) | Key, installation ID, hashed PC parts, ticket and batch IDs, sheets actually read, and a combined SHA-256 digest made from the sheets' image hashes. | After reading; queued if disconnected. Returns unused scans and proves which batch can be evaluated. A hash is an image fingerprint, **never an image or its answers**. Individual image hashes stay in the local run record; the server receives the combined digest. |
| Usage statistics | Installation ID and the daily groups listed below. The server links eligible installations to licence records and adds the country/region derived by Cloudflare, when available. | Once a day, with renewal or separately; queued while offline. Helps improve performance, features and reliability. Paid customers may turn this off. |
| Update checks and downloads | Requests for release information and, if you choose to update, release files. The host sees normal network information such as your IP address and request headers. | When checking for updates. Currently GitHub is the release host; a later release may use our domain. This is separate from usage statistics. IT staff can disable checks in lab mode. |
| Optional Google AI handwriting | Only selected handwriting-box crops, box labels and the reading instructions; your own Google API key authenticates the request to Google. | Only when you choose that reader or explicitly use Read with AI. Helps read handwriting. Offline handwriting needs neither Google nor a key. |
| Website demo request | Your name, school, email, phone, optional approximate student count, message, and the hidden anti-spam field. | When you submit the form. Lets us assess the request and contact you about a demo. No key is issued automatically. |
| Website offline activation | Paid key, installation ID, hashed PC parts, app version/build/platform and a request code (nonce). | After you press the activation button. Issues a signed licence file for the original PC, normally for 365 days, never beyond the licence end. |

The licence key itself is sent over an encrypted HTTPS connection. PC identifiers are different: the PC hashes its system UUID, system-disk identifier, Windows MachineGuid where available, and board identifier before sending them. Raw serial numbers never leave the PC. These identifiers are pseudonymous, not anonymous, because they can be linked to a customer's licence.

The launch app's acceptance record contains the Terms version, acceptance time, installation ID and institution name, associated with activation. We use it to evidence the agreement. It is not a student-data record.

## Every daily usage group

The report has a closed list of fields. It contains counts and technical labels, not the content of sheets. The exact v1 groups are:

| Group | Fields in plain words |
| --- | --- |
| Report day and app | Calendar day; app version, build identifier and release channel (stable, preview or development). The request also identifies the installation. The licence association is held by the server, not an extra free-text report field. |
| Computer | OS name, version and build; CPU model and core count; rounded RAM in GB; GPU name; each screen's width and height (screen count follows from this list); language; time zone; VM yes/no and vendor. |
| Time and batches | App starts; minutes open; batches started, finished, failed and cancelled; sheets read; median sheets per minute. |
| Review and evaluation | Number of review corrections and evaluations. No correction values, scores or answers. |
| Templates and field kinds | Templates created and edited; counts of bubble groups, codes, boxed digits and handwriting boxes used. No template name or contents. |
| Handwriting | Boxes read offline and boxes read with AI, as counts only. No crop or recognised text appears in the report. |
| Output and design | Export counts for Excel, CSV, PDF and images; sheets designed and sheets printed. |
| Guide | IDs of Guide chapters opened. No search terms. |
| Errors and crashes | Error code, exception type, module, function and count. No exception messages, tracebacks, file names or paths. |
| Health and updates | Start-up time in milliseconds; peak memory in MB; successful and failed update checks and installs; days offline. |
| Licence changes | Counts of transitions to unlicensed, demo, licensed, read-only and changed/damaged-copy states. |

The server rejects report fields outside this schema and validates permitted strings. Technical labels are restricted, but that is not a claim that every label is a fixed enumeration. Logs and crash dumps are not uploaded.

## What we never request through CRATOR

The licensing service and usage reports never receive scanned images, student names, phone numbers written on sheets, recognised handwriting, answers, marks, result rows, raw hardware serials, file or folder paths, template names or contents, PC names or Windows user names. Google's optional crop request is the exception to **leaving the PC**, not an exception to CRATOR's servers receiving student data.

Please do not put student information, keys or API credentials in a demo-request message or support email. Our forms are for adults representing institutions. We do not ask for sample student sheets or remote access under this notice. If you voluntarily send personal data in correspondence, tell the grievance officer so we can restrict access and arrange deletion. That is outside the app's normal data flow; a future support service involving student data would need a separate agreement and notice.

## Website traffic, cookies and browser storage

This website sets no cookies, uses no advertising or analytics trackers, and loads no third-party scripts or fonts. The two forms use JavaScript. They do not use localStorage, sessionStorage or a service worker. The browser may cache public static files and retain ordinary history or downloads.

Cloudflare receives IP addresses and connection/request information to deliver and secure the website and API. Our Worker uses the raw connecting IP transiently for abuse limits, then stores a secret-keyed hash, never the raw IP in our application database or usage reports. Hashing is not anonymisation. Cloudflare and GitHub may process network data under their own policies; we cannot promise that infrastructure providers never see or retain IP addresses.

The offline link carries activation data in the URL fragment, which is not sent in the initial page request. The page removes it from the visible address/history entry after reading, shows only the key's last five characters, and sends the activation data only after your button press. The original link or QR code is sensitive: do not share it publicly. The downloaded CRATOR.licence contains the signed permission and belongs on the intended PC.

## Purposes, legal grounds and our roles in India

The school or institution decides why and how student data is used on its own PC. It is the **Data Fiduciary** for that student data under the Digital Personal Data Protection Act, 2023, when the relevant provisions apply. Supplying locally running software does not give us that student data: CRATOR does not process it on its servers. The institution must arrange its lawful basis, parent notices and consent where required, appropriate access, retention and backups.

For customer contacts, licence records, form submissions and linked technical information, {{BUSINESS_NAME}} determines the purposes and is the Data Fiduciary when those provisions apply. Cloudflare supplies hosting and database services on our behalf. A Google Sheet administrative mirror, if enabled by the owner, holds licence/customer/usage exports under restricted administrative access. It contains no sheets, student results or plain licence keys. Disclosures to authorities take place only where legally required. We do not sell this information or use it for targeted advertising.

The DPDP Act and Rules 2025 have phased commencement. The principal customer-facing processing duties are scheduled about **13 May 2027**, calculated from the November 2025 notification; we will check the applicable commencement notifications before launch and update this notice if needed. Until then, the Information Technology Act, 2000 and the Information Technology (Reasonable Security Practices and Procedures and Sensitive Personal Data or Information) Rules, 2011 apply where relevant. We do not claim that ordinary contact details are automatically sensitive personal data under those Rules.

| Purpose | Ground and choice |
| --- | --- |
| Respond to a demo/support request | Information you voluntarily provide for that request; consent where required and, once applicable, a permitted certain legitimate use under DPDP section 7(a) only where its conditions are met. No unrelated marketing. |
| Activate, renew and administer a licence | Necessary information disclosed before activation; specific informed consent where required, or an applicable statutory permitted use. Having a contract is **not** a standalone DPDP legal basis. Refusal may prevent activation because we cannot allocate the PC seat. |
| Daily usage statistics | Disclosed consent with activation. Paid customers have a separate off switch. Statistics are a stated condition of the limited demo; you can decline the demo or stop using it. A mandatory demo condition still needs review for valid DPDP consent. |
| Record acceptance, address complaints, prevent abuse | Limited records needed for the stated service/security purposes, using consent or a specific permitted use as applicable. Legal obligations and claims may require some records to be kept. |

We will provide the required separate, clear notice and consent controls as the DPDP duties take effect. This policy does not itself turn browsing, silence or a pre-ticked box into consent. We do not rely on a general European-style “legitimate interests” basis under DPDP.

## Children

No children's sheet data reaches CRATOR's servers through the app. The demo-request form is for school staff and adult representatives. Do not send a child's contact details or work through it. The institution remains responsible for applicable children's-data duties, including verifiable parental consent where required. Before optional AI is used on a child's handwriting, the institution must decide whether that transfer is lawful and permitted by Google's terms. If we learn we received a child's data in correspondence, contact {{GRIEVANCE_EMAIL}} for removal.

## Optional Google AI: a separate decision

We recommend a **billing-enabled paid Google API key** for any handwriting that contains student data. Google's unpaid services may use submitted content to develop products and permit human review; their terms instruct users not to submit personal, confidential or sensitive information to unpaid services. A paid key is not a promise of zero retention: Google still processes data for service security and legal purposes and may process it outside India. Review [Google's Gemini API terms](https://ai.google.dev/gemini-api/terms) and the applicable data-processing terms before choosing the feature.

You control the key and pay Google directly. CRATOR's licensing servers do not receive your Google key or crops. Staff must review AI output before using it. Leave the AI reader unused to keep handwriting reading local.

## Storage, international transfers and retention

Our website and licensing API run on Cloudflare Pages, Workers and D1. Cloudflare's distributed infrastructure may process data outside India. We do not promise an India-only database location. A restricted administrative Google Sheet copy, if enabled, is also subject to Google's international processing. Google AI and GitHub update traffic are separate external connections. We will respect applicable Indian transfer restrictions as they take effect and use appropriate provider contracts and access controls.

| Record | Retention and reason |
| --- | --- |
| Daily usage reports | About 400 days; daily cleanup removes older reports. Covers year-on-year product reliability comparisons. |
| Rate-limit records | Expire two days after their latest use and are removed by daily cleanup; actual removal can follow on the next daily run. Limits spam and activation abuse. |
| Unfinished demo tickets | About 37 days before daily cleanup. Completed seals and relevant licence events follow the licence-record period. |
| Licence, PC, acceptance and customer records | **Proposed operational period:** the life of the licence plus three years after expiry or closure, for support, moves and ordinary contract disputes. A perpetual licence has no automatic end; request closure when no longer needed. Keep only required records if a dispute or statutory obligation needs longer. |
| Demo enquiries and support correspondence | **Proposed operational period:** up to 12 months after the last contact if no licence is taken; licence-related correspondence follows the licence period. |
| Future sales invoices / tax records | Retain for the applicable statutory accounting/tax period once sales begin, which may be longer than three years. This site currently has no checkout and collects no card or UPI credentials. |

The proposed customer/enquiry periods require an owner-operated deletion process before sale; they are not automatic database expiry today. We will explain any lawful retention exception when responding to an erasure request. Provider-managed backups and operational records follow the provider's documented lifecycle; this draft does not promise an unverified backup deletion time. Local files on your PC follow your own retention choices.

When the relevant DPDP duties start, Rules 6 and 8 include one-year retention duties for security/processing records. The owner and lawyer must reconcile those duties with the current two-day abuse-counter cleanup before they apply, and publish any changed period. The two-day period above describes the current rate-limit database, not a promise to override future law.

## Security

Production connections use HTTPS. Licence permissions are signed with Ed25519; CRATOR checks their signature. PC parts are hashed before transmission. Server key lookup uses a keyed hash and recoverable key copies are encrypted. Abuse-limit subjects use secret-keyed hashes. The administrative service is protected with Cloudflare Access and verifies its token; access should be limited to authorised staff. Reports have a closed schema, limited size and validated fields.

We limit disclosures and access to the stated purposes and keep administrative audit records. No security measure guarantees complete protection. Protect the PC account, USB licence files, backups, keys and exported reports. This is not a claim that all local result files are encrypted. When legally required, we will notify affected people and the relevant authority of a personal-data breach. The DPDP Rules' detailed Board reporting timetable includes 72 hours once the relevant duty applies, subject to lawful extensions.

## Your choices and rights

Paid users can turn **usage statistics off in Settings → Privacy and data**. This does not turn off activation, renewal, licence moves, demo accounting or update checks. The demo's statistics switch is unavailable. The launch app's “See exactly what CRATOR sends” viewer shows the queued daily report. Do not confuse statistics with optional AI: choose the offline reader separately.

Write to {{GRIEVANCE_EMAIL}} to ask what customer/licensing information we hold, correct it, request deletion, withdraw consent or raise a complaint. Include your institution and a contact address; use only the last five key characters initially. We will verify your authority with proportionate information, not student scans. If withdrawing required licensing consent makes the service impossible, we will explain the consequence and any remaining lawful retention. Local student data must be requested from the school; we cannot retrieve it from your PC.

Once the relevant DPDP provisions apply, you may exercise access-to-information, correction/completion/updating, erasure, grievance and nomination rights under sections 11–14, and complain to the Data Protection Board after using the required grievance route. These are statutory rights when in force; we accept correction and deletion requests now under applicable law and this notice. We will explain any refusal and your available remedy.

## Grievance officer and response times

| Contact | Detail |
| --- | --- |
| Officer | {{GRIEVANCE_OFFICER_NAME}} |
| Email | {{GRIEVANCE_EMAIL}} |
| Phone / WhatsApp | {{PHONE_WHATSAPP}} |
| Postal address | {{POSTAL_ADDRESS}} |

The SPDI Rules 2011, rule 5(9), require grievances to be addressed within **one month** of receipt. We acknowledge complaints within **48 hours** and aim to resolve them within **one month**; the acknowledgement and resolution timings also meet the Consumer Protection (E-Commerce) Rules 2020 when applicable. These are calendar periods, not working-day extensions. The DPDP Rules require a published grievance period no longer than 90 days once applicable; our stated one-month period is shorter. Ordinary support replies are targeted within one to two working days during {{SUPPORT_HOURS}}.

## Changes and contact

We publish the version and effective date with this notice. Material new processing will receive a clear notice and fresh consent where required before it begins. We will not silently expand statistics to include sheet content. For questions use {{SUPPORT_EMAIL}}; for rights or complaints use {{GRIEVANCE_EMAIL}}. Our postal address is {{POSTAL_ADDRESS}}.
