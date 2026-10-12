# Your CRATOR Google Sheet

This is a daily, read-only mirror. Manage licences in the CRATOR panel; editing the Sheet does not
change a licence. The four tabs contain keys (ids and settings, never full keys), PCs, seats, daily
usage. Keep the Sheet private because it contains customer contact details.

1. In **Cloudflare dashboard → Zero Trust → Access → Service Auth → Service Tokens**, select
   **Create Service Token**, name it `CRATOR Sheet`, and save its Client ID and Client Secret privately.
   Set a suitable expiry and renew it before that date. In **Access → Applications**, keep the owner
   **Self-hosted** application for your admin hostname, protected by your Google login. In that same
   application, choose **Add a policy**, name it `CRATOR Sheet read-only`, set **Action: Service Auth**,
   and **Include → Service Token → CRATOR Sheet**. Keep the owner's Google-login policy as well.
   Copy the application's **Application Audience (AUD)** to `ACCESS_AUD` in the Worker. The Worker
   enforces read-only access to **GET export and overview only**: this token receives 403 on the
   panel, settings, key lists and every write. This uses one Access application so both principals
   have the single audience supported by the server. Do not create separate path applications with
   different audiences or use a Bypass policy. Verify the negative test in step 5.
2. Add the service token's **Client ID** to `EXPORT_CLIENT_IDS` in
   `licensing/worker/wrangler.toml`, under **[env.production.vars]** (comma-separated if there are
   several), and deploy the configuration with the owner during phase 8. The Worker also checks
   `ACCESS_AUD`, `ACCESS_TEAM_DOMAIN` and the token's signed identity. Do not add the secret here.
3. Create your own Google Sheet. Choose **Extensions → Apps Script**. Replace the contents of
   `Code.gs` with `CRATOR_Admin_Sync.gs` and click **Save project**. In the script editor, select
   **Services → + → Google Sheets API → Add** (version v4; identifier `Sheets`). This service lets
   all four tabs update in one atomic batch. Choose **Project Settings → Script properties →
   Add script property** and add exactly:

   | Property | Value |
   | --- | --- |
   | `ADMIN_HOST` | Your admin hostname, for example `admin.yourdomain.in`, without `https://` |
   | `CF-Access-Client-Id` | The service token's Client ID |
   | `CF-Access-Client-Secret` | The service token's Client Secret |

   Click **Save script properties**. Never paste the token into the code or cells. Set **Project
   Settings → Time zone** to **(GMT+05:30) India Standard Time – Kolkata** if desired.
4. Reload the Sheet. Choose **CRATOR → Set up daily sync** and approve Google's permission prompt
   for your own script. It replaces any previous daily trigger for this script, so it does not
   create duplicates. It runs around 6 am in the script time zone. You can see it in the script
   editor's **Triggers** (clock icon). Choose **CRATOR → Sync now** to sync immediately.
5. Check tabs **keys**, **pcs**, **seats**, **usage**. Each has **Last synced (UTC)**
   in cell A1 and its time in B1. Check **Sync log** for a success sentence. With this service token,
   confirm that GET `/admin/api/overview` and `/admin/api/export?table=keys&format=json` succeed,
   and GET `/admin/api/keys` and the panel root are refused. Use only synthetic test data initially.
   To test a failure, temporarily mistype `ADMIN_HOST`, choose **CRATOR → Sync now**, and verify
   that the previous tabs remain intact and **Sync log** explains the failure. Restore the property.

Exports use pages of 500 rows and follow each JSON `next` offset until null. Tables with more pages
continue fetching after smaller tables finish. All pages are fetched and validated before any tab
is changed. A failed later page, malformed offset or deadline leaves all previous tabs intact. The Sheets batch API applies the
four rewrites together or rejects them together, clearing old cells when a table shrinks. Dates
are UTC text. Formula-like text is escaped, and all text is written as literal strings. Each sync
has a four-minute deadline and no retries. Google controls UrlFetch's network timeout (Apps Script
offers no per-request timeout option); the script checks its deadline before writing. Concurrent
syncs are refused. Logs are capped at 500 entries and never include tokens or response bodies.
If the connection drops after Google accepted a write, its outcome can be uncertain; check the
four Last synced cells, then run Sync now again. The next sync safely replaces the same data.

Offline checks: from the repository root, run
`node --test licensing/sheets/test/sync.test.mjs`. These use fake Google services and synthetic data.

Self-serve demo keys appear in **keys** with `origin=app`; owner-created keys use
`origin=admin`. Request forms and the request queue/export have been removed.
If upgrading an existing Sheet, remove its obsolete request tab manually.
