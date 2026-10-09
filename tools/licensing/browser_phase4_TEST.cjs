/* Synthetic loopback-only API. Uses the existing Playwright installation. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const { chromium } = require(process.env.CRATOR_PLAYWRIGHT_PACKAGE || "playwright-core");
const dist = path.resolve(__dirname, "../../web/dist");
const out = process.argv[2];
assert.ok(out, "Supply the screenshot directory");
fs.mkdirSync(out, { recursive: true });
const maximal = require("../../tests/fixtures/licensing/telemetry_full_TEST.json");
const MIME = { ".js": "application/javascript", ".css": "text/css", ".html": "text/html", ".png": "image/png",
  ".woff2": "font/woff2", ".webp": "image/webp" };
const server = http.createServer((req, res) => {
  const file = path.resolve(dist, "." + new URL(req.url, "http://localhost").pathname.replace(/\/$/, "/index.html"));
  if (!file.startsWith(dist + path.sep)) {
    res.writeHead(403).end();
    return;
  }
  fs.readFile(file, (error, bytes) => {
    if (error) res.writeHead(404).end();
    else {
      res.setHeader("Content-Type", MIME[path.extname(file)] || "application/octet-stream");
      res.end(bytes);
    }
  });
});
const NOW = 1800000000;
const BASE_STATUS = {
  state: "licensed", reason: null, enforced: true, type: "paid", licensee: "TEST School", keyHint: "0101V",
  seats: 1, pcsUsed: 1, movesLeft: 2, offline: false, leaseExpires: NOW + 30 * 86400, renewDue: NOW + 23 * 86400,
  validUntil: null, updatesUntil: NOW + 365 * 86400, demo: null, features: {},
  installId: "123e4567-e89b-42d3-a456-426614174000", checkedAt: NOW, siteBase: null,
  termsRequired: false, institution: "TEST School",
};
const KEY_BODY = "0101010101010101010";
const alphabet = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
const key = KEY_BODY + alphabet[require("node:crypto").createHash("sha256").update(KEY_BODY).digest()[0] & 31];

(async () => {
  await new Promise((resolve) => server.listen(18802, "127.0.0.1", resolve));
  const browser = await chromium.launch({ headless: true, args: ["--disable-background-networking", "--disable-component-update"] });
  let checks = 0;
  let shots = 0;
  try {
    for (const theme of ["light", "dark"]) {
      for (const [width, height] of [[1440, 900], [1280, 720]]) {
        const context = await browser.newContext({ viewport: { width, height }, reducedMotion: "reduce" });
        await context.addInitScript((theme) => localStorage.setItem("crator-theme", theme), theme);
        const page = await context.newPage();
        const errors = [];
        const activations = [];
        const agreements = [];
        const offlineLinks = [];
        let status = { ...BASE_STATUS, state: "unlicensed", type: null };
        let usage = { enabled: true, required: false };
        let updater = { state: "idle", currentVersion: "1.0.0", supported: false,
          updatesDisabled: false, updatePolicyOn: false, busy: false };
        let scene = 0;
        const wire = JSON.stringify({ install: BASE_STATUS.installId, reports: [maximal] }, null, 2);
        page.on("pageerror", (error) => errors.push(error.message));
        await context.route("**/*", async (route) => {
          const url = new URL(route.request().url());
          if (url.hostname === "127.0.0.1" && url.port === "18802") return route.continue();
          if (url.hostname !== "127.0.0.1" || url.port !== "18803") return route.abort();
          let data = {};
          if (url.pathname === "/api/licence") data = status;
          else if (url.pathname === "/api/licence/activate") {
            activations.push(route.request().postDataJSON());
            status = { ...BASE_STATUS };
            data = status;
          } else if (url.pathname === "/api/licence/terms") {
            agreements.push(route.request().postDataJSON());
            status = { ...BASE_STATUS };
            data = status;
          } else if (url.pathname === "/api/licence/offline-request") {
            offlineLinks.push(route.request().postDataJSON());
            const payload = { key, install: BASE_STATUS.installId, terms: offlineLinks.at(-1).terms };
            data = { available: true, url: "http://127.0.0.1:18802/offline#"
              + Buffer.from(JSON.stringify(payload)).toString("base64url") };
          } else if (url.pathname === "/api/usage/preview") {
            return route.fulfill({ contentType: "application/json", body: wire });
          } else if (url.pathname === "/api/usage") {
            if (route.request().method() === "POST") usage = { ...usage, ...route.request().postDataJSON() };
            data = usage;
          } else if (url.pathname === "/api/meta") {
            data = { platform: "windows", userTemplatesDir: "TEST", bubbleKinds: [], kindPresets: {}, symbologies: {} };
          } else if (url.pathname === "/api/templates") data = { templates: [] };
          else if (url.pathname === "/api/runs") data = { runs: [] };
          else if (url.pathname === "/health") data = { ok: true };
          else if (url.pathname === "/api/gemini/status") data = { configured: false, source: "none" };
          else if (url.pathname === "/updater/settings") {
            assert.equal(updater.updatePolicyOn, false);
            updater = { ...updater, updatesDisabled: route.request().postDataJSON().disableUpdates };
            data = updater;
          } else if (url.pathname.startsWith("/updater/")) data = updater;
          await route.fulfill({ contentType: "application/json", body: JSON.stringify(data) });
        });
        const load = async (next, screen = "settings?section=privacy") => {
          status = { ...BASE_STATUS, ...next };
          usage = { enabled: true, required: status.type === "demo" };
          await page.goto(`http://127.0.0.1:18802/?agent=18803&scene=${++scene}#/${screen}`);
          await page.locator(".agent-status:not(.down)").waitFor();
        };
        const shot = async (name) => {
          await page.waitForTimeout(250);
          await page.screenshot({ path: path.join(out, `${theme}_${width}x${height}_${name}.png`), animations: "disabled" });
          shots += 1;
        };
        await load({ state: "unlicensed", type: null, licensee: null, keyHint: null, leaseExpires: null,
          renewDue: null, updatesUntil: null, institution: "", seats: null, pcsUsed: null, movesLeft: null });
        const activate = page.getByRole("button", { name: "Activate", exact: true });
        assert.equal(await activate.isDisabled(), true);
        assert.equal(await page.getByRole("dialog").getByRole("checkbox").isChecked(), false);
        await page.locator("#licence-key").fill(key);
        assert.equal(await activate.isDisabled(), true);
        await page.locator("#licence-institution").fill("   ");
        await page.getByRole("dialog").getByRole("checkbox").check();
        assert.equal(await activate.isDisabled(), true);
        await page.locator("#licence-institution").fill("x".repeat(121));
        assert.equal((await page.locator("#licence-institution").inputValue()).length, 120);
        await page.getByRole("dialog").getByRole("checkbox").uncheck();
        await page.locator("#licence-institution").fill("TEST School");
        assert.equal(await activate.isDisabled(), true);
        assert.equal(await page.getByRole("dialog").getByRole("button", { name: "Privacy policy", exact: true }).count(), 1);
        await shot("activation");
        await page.getByRole("button", { name: "No internet on this PC?", exact: true }).click();
        const offlineButton = page.getByRole("button", { name: "Create activation link", exact: true });
        assert.equal(await offlineButton.isDisabled(), true);
        assert.equal(await page.getByRole("dialog").getByRole("checkbox").isChecked(), false);
        await page.getByRole("dialog").getByRole("checkbox").check();
        await offlineButton.click();
        await page.getByRole("img", { name: "Offline activation link", exact: true }).waitFor();
        assert.equal(offlineLinks[0].terms.institution, "TEST School");
        const offlineUrl = await page.locator("textarea.licence-link").inputValue();
        const offlinePayload = JSON.parse(Buffer.from(offlineUrl.split("#")[1], "base64url").toString("utf8"));
        assert.deepEqual(offlinePayload.terms, offlineLinks[0].terms);
        await shot("offline-qr");
        await page.getByRole("button", { name: "Close", exact: true }).click();
        checks += 3;
        await page.getByRole("dialog").getByRole("button", { name: "Terms of use", exact: true }).click();
        await page.getByRole("dialog").getByText("Version 2026-10-2", { exact: false }).waitFor();
        assert.ok(await page.locator(".legal-body mark").count() > 0);
        await page.getByRole("button", { name: "Close", exact: true }).click();
        await page.getByRole("dialog").getByRole("checkbox").check();
        assert.equal(await activate.isEnabled(), true);
        await activate.click();
        await page.getByText("CRATOR is activated", { exact: true }).waitFor();
        assert.equal(activations[0].terms.institution, "TEST School");
        assert.equal(activations[0].terms.version, "2026-10-2");
        assert.equal(activations[0].terms.privacyVersion, "2026-10-2");
        assert.ok(Number.isInteger(activations[0].terms.acceptedAt));
        checks += 10;
        await load({});
        await page.getByRole("heading", { name: "Privacy and data", exact: true }).waitFor();
        assert.equal(await page.locator("#privacy-settings strong").first().textContent(),
          "Your sheets, student details, results and templates stay on this PC.");
        assert.equal(await page.locator("#privacy-settings li").count(), 6);
        const toggle = page.getByRole("switch", { name: "Usage statistics", exact: true });
        await toggle.click();
        await page.waitForFunction(() => document.querySelector('[role="switch"][aria-label="Usage statistics"]').checked === false);
        assert.equal(usage.enabled, false);
        await toggle.click();
        await page.waitForFunction(() => document.querySelector('[role="switch"][aria-label="Usage statistics"]').checked === true);
        assert.equal(usage.enabled, true);
        await shot("privacy-settings");
        const updates = page.getByRole("switch", { name: "Let IT staff manage updates (turn off update checks)", exact: true });
        await updates.scrollIntoViewIfNeeded();
        assert.equal(await updates.isChecked(), false);
        await updates.click();
        await page.getByText("Updates are managed by your IT team.", { exact: true }).waitFor();
        assert.equal(await updates.isChecked(), true);
        assert.equal(updater.updatesDisabled, true);
        await updates.click();
        await page.getByText("Updates are managed by your IT team.", { exact: true }).waitFor({ state: "hidden" });
        assert.equal(await updates.isChecked(), false);
        assert.equal(updater.updatesDisabled, false);
        await shot("updates-switch");
        updater = { ...updater, updatesDisabled: false, updatePolicyOn: true };
        await load({});
        await updates.scrollIntoViewIfNeeded();
        assert.equal(await updates.isChecked(), true);
        assert.equal(await updates.isDisabled(), true);
        await page.getByText("Updates are managed by your IT team.", { exact: true }).waitFor();
        await shot("updates-it-policy");
        await page.locator("#privacy-settings").scrollIntoViewIfNeeded();
        checks += 14;
        await page.getByRole("button", { name: "See exactly what CRATOR sends", exact: true }).click();
        await page.locator(".usage-json").waitFor();
        assert.equal(await page.locator(".usage-json").textContent(), wire);
        await shot("json-viewer");
        await page.getByRole("button", { name: "Close", exact: true }).click();
        for (const name of ["privacy", "terms", "refund", "contact"]) {
          await page.evaluate((name) => window.dispatchEvent(new CustomEvent("crator-legal", { detail: name })), name);
          await page.locator(".legal-body").waitFor();
          assert.ok(await page.locator(".legal-body mark").count() > 0);
          await shot(`legal-${name}`);
          await page.getByRole("button", { name: "Close", exact: true }).click();
          checks += 1;
        }
        await load({ type: "demo", state: "demo", demo: { endsAt: NOW + 86400, scansLeft: 100, vm: false } });
        await page.getByText("Required during the demo", { exact: true }).waitFor();
        assert.equal(await page.getByRole("switch", { name: "Usage statistics", exact: true }).count(), 0);
        await shot("demo-privacy-settings");
        await load({ termsRequired: true });
        await page.getByRole("dialog", { name: "Please agree to the updated Terms", exact: true }).waitFor();
        const agree = page.getByRole("button", { name: "Agree and continue", exact: true });
        assert.equal(await agree.isDisabled(), true);
        await shot("reacceptance");
        await page.getByRole("button", { name: "Use existing results", exact: true }).click();
        await page.getByRole("dialog").waitFor({ state: "hidden" });
        await page.getByRole("button", { name: "Read and agree", exact: true }).click();
        assert.equal(await agree.isDisabled(), true);
        await page.getByRole("dialog").getByRole("checkbox").check();
        await agree.click();
        await page.getByRole("dialog").waitFor({ state: "hidden" });
        assert.equal(agreements[0].institution, "TEST School");
        checks += 7;
        assert.deepEqual(errors, []);
        await context.close();
      }
    }
    const report = { checks, screenshots: shots, dimensions: [[1440, 900], [1280, 720]], themes: ["light", "dark"], pageErrors: 0 };
    fs.writeFileSync(path.join(out, "browser_phase4_TEST.json"), JSON.stringify(report, null, 2));
    console.log(JSON.stringify(report));
  } finally {
    await browser.close();
    await new Promise((resolve) => server.close(resolve));
  }
})().catch((error) => {
  console.error(error);
  server.close();
  process.exitCode = 1;
});
