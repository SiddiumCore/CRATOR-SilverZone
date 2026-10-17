import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";
export const ranges = {
  SHOP_PRICE_INR_PAISE: [1, Number.MAX_SAFE_INTEGER],
  SHOP_PRICE_USD_CENTS: [1, Number.MAX_SAFE_INTEGER],
  LEASE_DAYS: [1, 365],
  PAID_LEASE_DAYS: [1, 36500],
  OFFLINE_DAYS: [1, 36500],
  DEMO_SCANS: [1, 1e9],
  DEMO_VM_SCANS: [1, 1e9],
  DEMO_DAYS: [1, 3650],
  DEMO_STARTS_PER_DAY: [1, 1e9],
  DEMO_MAX_TICKET: [1, 1e5],
  DEFAULT_MOVES: [0, 1e5]
};
// Read only the app's committed public keys; private signing material is never needed.
const publicKeySource = readFileSync(new URL("../../src/licensing/keys.py", import.meta.url), "utf8");
const publicKeyBlock = publicKeySource.match(/^LICENCE_PUBLIC_KEYS\s*:\s*dict\[str,\s*str\]\s*=\s*(\{[\s\S]*?^\})/m);
if (!publicKeyBlock) throw new Error("Could not read LICENCE_PUBLIC_KEYS from src/licensing/keys.py.");
const licencePublicKeys = JSON.parse(publicKeyBlock[1].replace(/,\s*}/g, "}"));
const devValue = (value) =>
  /(?:^|[.@:/_-])(?:dev|test|localhost|example|invalid)(?:[.@:/_-]|$)|replace|placeholder|changeme|127\.0\.0\.1|0\.0\.0\.0/i.test(value);
const host = (value) => /^(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$/i.test(value);
export function checkConfig(config, secretNames) {
  const errors = [];
  const vars = config.vars ?? {};
  const db = config.d1_databases?.find((item) => item.binding === "DB");
  if (!db || !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(db.database_id ?? "")
    || /^0{8}-0{4}-0{4}-0{4}-0{12}$/.test(db.database_id)) errors.push("Set the real production D1 database id.");
  if (vars.ENVIRONMENT !== "production") errors.push("ENVIRONMENT must be production.");
  if (!vars.ACTIVE_KID || /^test-/i.test(vars.ACTIVE_KID)
    || devValue(vars.ACTIVE_KID)) errors.push("Set a production ACTIVE_KID without the test- prefix.");
  try {
    if (typeof vars.LEASE_VERIFY_KEYS !== "string") throw new Error();
    const keys = JSON.parse(vars.LEASE_VERIFY_KEYS);
    if (!keys || typeof keys !== "object" || Array.isArray(keys)) throw new Error();
    if (!Object.hasOwn(keys, vars.ACTIVE_KID)) errors.push("LEASE_VERIFY_KEYS must contain ACTIVE_KID.");
    for (const [kid, encoded] of Object.entries(keys)) {
      if (typeof encoded !== "string" || !/^[A-Za-z0-9+/]{43}=$/.test(encoded)
        || Buffer.from(encoded, "base64").length !== 32 || Buffer.from(encoded, "base64").toString("base64") !== encoded) {
        errors.push(`LEASE_VERIFY_KEYS ${kid} must be a base64-encoded 32-byte Ed25519 public key.`);
      }
      if (/^test-/i.test(kid)) errors.push("LEASE_VERIFY_KEYS must not contain test- kids in production.");
      if (!Object.hasOwn(licencePublicKeys, kid) || licencePublicKeys[kid] !== encoded) {
        errors.push(`LEASE_VERIFY_KEYS ${kid} must match LICENCE_PUBLIC_KEYS in src/licensing/keys.py.`);
      }
    }
    for (const kid of Object.keys(licencePublicKeys)) {
      if (!Object.hasOwn(keys, kid)) errors.push(`LEASE_VERIFY_KEYS must include the app public key ${kid}.`);
    }
  } catch {
    errors.push("LEASE_VERIFY_KEYS must be a JSON object mapping kids to base64 public keys.");
  }
  for (const [name, [min, max]] of Object.entries(ranges)) {
    const value = String(vars[name] ?? "");
    if (!/^\d+$/.test(value) || !Number.isSafeInteger(Number(value)) || Number(value) < min
      || Number(value) > max) errors.push(`${name} must be an integer from ${min} to ${max}.`);
  }
  if (Number(vars.DEMO_VM_SCANS) > Number(vars.DEMO_SCANS)) errors.push("DEMO_VM_SCANS must not exceed DEMO_SCANS.");
  if (vars.CASHFREE_MODE !== "production") errors.push("CASHFREE_MODE must be production.");
  if (vars.CASHFREE_API_VERSION !== "2026-01-01") errors.push("CASHFREE_API_VERSION must be 2026-01-01.");
  if (!["true", "false"].includes(vars.SHOP_OPEN)) errors.push("SHOP_OPEN must be true or false.");
  for (const name of ["SHOP_SITE_ORIGIN", "SHOP_API_ORIGIN"]) {
    try {
      const origin = new URL(vars[name]);
      if (origin.protocol !== "https:" || vars[name] !== origin.origin || !host(origin.hostname)
        || origin.port || origin.username || origin.password || devValue(vars[name])) throw new Error();
    } catch { errors.push(`${name} must be a production HTTPS origin without a trailing slash.`); }
  }
  for (const name of ["ADMIN_HOST", "SITE_ORIGIN", "ACCESS_TEAM_DOMAIN", "ACCESS_AUD", "ADMIN_EMAILS", "EXPORT_CLIENT_IDS"]) {
    const value = String(vars[name] ?? "").trim();
    if (!value || devValue(value) || value.split(",").some((part) => !part.trim())) errors.push(`Set a real production ${name}.`);
  }
  if (!host(vars.ADMIN_HOST ?? "")) errors.push("ADMIN_HOST must be a hostname without a scheme or port.");
  if (!host(vars.ACCESS_TEAM_DOMAIN ?? "")
    || !String(vars.ACCESS_TEAM_DOMAIN).endsWith(".cloudflareaccess.com")) {
    errors.push("ACCESS_TEAM_DOMAIN must be your Cloudflare Access team hostname.");
  }
  try {
    const site = new URL(vars.SITE_ORIGIN);
    if (site.protocol !== "https:" || !host(site.hostname) || site.port || site.username || site.password
      || site.pathname !== "/" || site.search || site.hash || vars.SITE_ORIGIN.endsWith("/")) throw new Error();
  } catch {
    errors.push("SITE_ORIGIN must be an HTTPS origin without a trailing slash.");
  }
  if (String(vars.ADMIN_EMAILS ?? "").split(",").some((email) => !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()))) {
    errors.push("ADMIN_EMAILS must contain valid email addresses.");
  }
  for (const name of ["SIGNING_KEYS", "KEY_PEPPER",
    "KEY_ENC_KEY"]) if (!secretNames.includes(name)) errors.push(`Upload the required secret named ${name}.`);
  // Optional for licensing. Opening checkout requires payment and delivery credentials.
  if (vars.SHOP_OPEN === "true") {
    for (const name of ["CASHFREE_APP_ID", "CASHFREE_SECRET_KEY", "RESEND_API_KEY"]) {
      if (!secretNames.includes(name)) errors.push(`Upload ${name} before setting SHOP_OPEN=true (optional for licensing).`);
    }
  }
  return errors;
}
export function namesFromList(text) {
  const list = JSON.parse(text.replace(/^\uFEFF/, ""));
  if (!Array.isArray(list)
    || list.some((item) => !item || typeof item.name !== "string" || Object.keys(item).some((key) => !["name", "type"].includes(key)))) {
    throw new Error("Supply only the JSON secret-name list from Wrangler, never secret values.");
  }
  return list.map((item) => item.name);
}
export function run(configPath, namesPath) {
  // Use the already-pinned Wrangler TOML parser; no added package or network call.
  const require = createRequire(new URL("../worker/package.json", import.meta.url));
  const { unstable_readConfig } = require("wrangler");
  const config = unstable_readConfig({ config: configPath, env: "production" });
  return checkConfig(config, namesFromList(readFileSync(namesPath, "utf8")));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    if (process.argv.length !== 4) throw new Error("Usage: node licensing/tools/check_deploy.mjs <wrangler.toml> <secret-names.json>");
    const errors = run(process.argv[2], process.argv[3]);
    if (errors.length) {
      console.error(errors.join("\n"));
      process.exitCode = 1;
    } else console.log("Production configuration and required secret names passed. CASHFREE_APP_ID, CASHFREE_SECRET_KEY and "
      + "RESEND_API_KEY are optional for licensing and required when SHOP_OPEN=true. Secret values were not read or checked.");
  } catch (error) {
    console.error(error instanceof Error && error.message.startsWith("Usage:") ? error.message
      : "Could not check deployment. Check the TOML config and the JSON secret-name file.");
    process.exitCode = 1;
  }
}
