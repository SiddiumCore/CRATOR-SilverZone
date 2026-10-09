---
title: Legal handoff
version: 2026-10-1
effective: 2026-10-09
review: lawyer-pending
---

# Shared launch legal texts

**A lawyer must review these before the first sale.** All four customer texts carry YAML `title`, `version`, `effective` and `review: lawyer-pending`. The date identifies this draft; it is not evidence that a business has launched or that the draft has been accepted.

| File | Purpose |
| --- | --- |
| `privacy.md` | Local processing promise, all network flows, every telemetry group, roles/grounds, rights, retention and grievances. |
| `terms.md` | EULA: seats, demo, offline files, moves, updates, statutory exceptions, review duties and fair liability limits. |
| `refund.md` | Electronic delivery, cancellation/refunds and complaints for direct/gateway sales. |
| `contact.md` | Support and grievance contacts, hours and response targets. |
| `PLACEHOLDERS.md` | Complete owner-supplied business/release configuration list. |

The website renders these files directly. Phase 4 should render the same source in the app, record explicit unticked acceptance and persist version/time/install/institution at activation. Do not maintain a second edited copy. Resolve website routes when displaying links inside the app.

See `../website/LEGAL_CLAIMS.md` for the exhaustive behaviour-to-plan mapping and launch blockers. This worktree currently contains the phase-1 server but no `src/licensing` client. Consequently app privacy controls, recorded acceptance and later signed-update/integrity promises describe the **specified launch release**, not verified present source behaviour. The website must not be published until the relevant phases pass their gates. The phase-1 activation contract has no acceptance fields: phase 4 must extend it and persist those records before these texts are used for activation.

Lawyer/owner decisions: business identity and all placeholders; applicable SPDI/DPDP roles and commencement; valid consent for mandatory demo statistics; three-year post-licence retention and 12-month enquiry cleanup; provider backup/log retention; contractual liability cap; consumer eligibility/jurisdiction; refund window and operational refund targets; actual support hours; Google student-data/under-18 restrictions. Customer/enquiry deletion is not implemented by the current server's daily cleanup. Do not state it is automatic.

The draft preserves mandatory consumer rights and Copyright Act exceptions. It avoids pretending contract necessity or broad “legitimate interests” is a DPDP ground, and does not promise perfect recognition, India-only hosting, automatic checkout, zero provider IP processing or encrypted local student files.
