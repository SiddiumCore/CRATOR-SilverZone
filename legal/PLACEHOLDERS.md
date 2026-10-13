---
title: Business and release placeholders
version: 2026-10-1
effective: 2026-10-09
review: lawyer-pending
---

# Business and release placeholders

Invent no business facts. Set these values in `website/config.json`; the Markdown remains the shared source for the app. Every unfilled value uses the exact `{{NAME}}` notation. A production build rejects missing/unknown/unfilled values.

| Placeholder | Owner supplies |
| --- | --- |
| `{{BUSINESS_NAME}}` | Legal business/trade name used in orders and policies. |
| `{{BUSINESS_GSTIN}}` | The business's GST registration number (GSTIN). |
| `{{PARENT_BUSINESS_NAME}}` | Exact registered parent business name. |
| `{{OWNER_NAME}}` | Legal owner/supplier name; do not imply an incorporated company. |
| `{{POSTAL_ADDRESS}}` | Complete business postal address for notices. |
| `{{SUPPORT_EMAIL}}` | Monitored support and order email. |
| `{{PHONE_WHATSAPP}}` | Telephone/WhatsApp contact including country code. |
| `{{GRIEVANCE_OFFICER_NAME}}` | Appointed grievance officer's name. |
| `{{GRIEVANCE_EMAIL}}` | Monitored privacy/complaint email. |
| `{{COURT_CITY}}` | Indian city for competent courts, lawyer-approved. |
| `{{WEBSITE_DOMAIN}}` | Public website origin, e.g. an owner-chosen HTTPS domain. |
| `{{SUPPORT_HOURS}}` | Actual support days/hours, holidays and time zone. |
| `{{DOWNLOAD_URL}}` | HTTPS URL of the reviewed installer release. |
| `{{DOWNLOAD_SHA256}}` | Installer's verified 64-hex SHA-256. |
| `{{API_BASE}}` | HTTPS licensing API origin, without `/v1` or trailing slash. |

`SITE_NAME` is the product name (CRATOR); it is not an invented business identity. Retention, response targets and the liability cap are proposed policy choices, not facts about an existing business practice. Review and operationalise them before sale.

`PARENT_BUSINESS_NAME` is the registered parent business name. `PRICE_INR` and `PRICE_USD` are filled website config values. The refund window is fixed at 48 hours from purchase.
