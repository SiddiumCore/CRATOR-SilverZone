# CRATOR licence Worker

This directory contains the phase-1 API-only Cloudflare Worker. It signs CRATOR leases and demo
tickets, stores licence state in D1, accepts allow-listed daily telemetry, and exposes a Cloudflare
Access-protected admin JSON API. There is no admin web page and nothing here deploys automatically.

## Test

Node 24 is recommended. Tests run offline in `workerd` with a local D1 database:

```text
npm ci
npm test
npm run typecheck
```

The test Ed25519 keys are public fixtures under `../../tests/fixtures/licensing/`. Never use them in
production.

## Run locally

Create an ignored `.dev.vars.dev` file containing development-only values:

```text
SIGNING_KEYS={"test-2026a":"<private_pkcs8_b64 from the TEST fixture>"}
KEY_PEPPER=<random development-only text>
KEY_ENC_KEY=<base64 of exactly 32 random development-only bytes>
```

Then initialise the local database and start Wrangler (port 5757 must not be used):

```text
$env:WRANGLER_SEND_METRICS="false"
$env:WRANGLER_HIDE_BANNER="true"
$env:WRANGLER_SEND_ERROR_REPORTS="false"
npx wrangler d1 migrations apply crator-licence-dev --env dev --local
npx wrangler dev --env dev --port 18787 --local
```

In `dev` and `test` only, an admin request may use `X-Dev-Admin: owner@dev.invalid`. Production
ignores that header. `X-Test-Now` similarly overrides the clock only in `dev` and `test`.
`WRANGLER_HIDE_BANNER` also prevents the banner's npm update check during offline testing.

Apply both migrations. `0002_seat_installs.sql` remembers installations that have held seats,
including previous install IDs after a reinstall. Telemetry silently discards unknown installations
and limits each IP to 200 requests a day. Customer deactivation is limited to 10/day/key and
30/day/IP. See the contract for all limits and [the security review](SECURITY_REVIEW.md) for the
independent test results.

## Configuration

`wrangler.toml` defines these string variables: `ENVIRONMENT`, `ACTIVE_KID`, `LEASE_DAYS`,
`OFFLINE_DAYS`, `DEMO_SCANS`, `DEMO_VM_SCANS`, `DEMO_DAYS`, `DEMO_MAX_TICKET`, `DEFAULT_MOVES`,
`ADMIN_HOST`, `SITE_ORIGIN`, `ACCESS_TEAM_DOMAIN`, `ACCESS_AUD`, `ADMIN_EMAILS`, and
`EXPORT_CLIENT_IDS`. The D1 binding is `DB`. `ADMIN_EMAILS` and `EXPORT_CLIENT_IDS` are comma-separated.

These are secrets and must be set with Wrangler, never committed:

- `SIGNING_KEYS`: JSON mapping each key id to a base64 PKCS#8 Ed25519 private key.
- `KEY_PEPPER`: a high-entropy HMAC secret for licence lookups and rate-limit identifiers.
- `KEY_ENC_KEY`: base64 encoding of exactly 32 random bytes for AES-256-GCM key recovery.

Cloudflare Access supplies `Cf-Access-Jwt-Assertion`. Optional binding `JWKS_FETCHER` is only a test
seam for an offline fake JWKS service; production fetches the configured team-domain JWKS over HTTPS.

## Phase-8 deployment steps (do not run yet)

1. Generate production Ed25519 signing keys and the two data-protection secrets offline; do not reuse
   the test fixtures.
2. Create the production D1 database with Wrangler, replace the placeholder `database_id`, and apply
   all files in `migrations/` in order.
3. Fill the real admin host, site origin, Access team domain/audience, admin emails, and export client
   ids in the production configuration.
4. Upload `SIGNING_KEYS`, `KEY_PEPPER`, and `KEY_ENC_KEY` with `wrangler secret put`.
5. Configure Cloudflare Access for the admin host and its read-only service token.
6. Deploy with `npx wrangler deploy`, attach the API/admin routes, and confirm the daily cron.
7. Perform the phase-8 clean-PC activation, demo ticket/seal, offline activation, and signed-update
   checks before issuing real keys.
