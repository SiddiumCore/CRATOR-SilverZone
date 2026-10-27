/* Offline browser checks. Set CRATOR_PLAYWRIGHT_PACKAGE to an existing
 * playwright-core package; this script installs nothing and contacts no API. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const { chromium } = require(process.env.CRATOR_PLAYWRIGHT_PACKAGE || "playwright-core");
const dist = path.resolve(__dirname, "../../web/dist");
const MIME = { ".js": "application/javascript", ".css": "text/css", ".html": "text/html", ".png": "image/png", ".woff2": "font/woff2", ".webp": "image/webp" };
const server = http.createServer((req, res) => {
  const file = path.resolve(dist, "." + new URL(req.url, "http://localhost").pathname.replace(/\/$/, "/index.html"));
  if (!file.startsWith(dist + path.sep)) { res.writeHead(403).end(); return; }
  fs.readFile(file, (error, bytes) => { if (error) res.writeHead(404).end(); else { res.setHeader("Content-Type", MIME[path.extname(file)] || "application/octet-stream"); res.end(bytes); } });
});
const NOW = 1800000000;
const BASE_STATUS = { state: "licensed", reason: null, enforced: true, type: "paid", licensee: "Synthetic School", keyHint: "0101V", seats: 1, pcsUsed: null, movesLeft: null, offline: false, leaseExpires: NOW + 30 * 86400, renewDue: NOW + 23 * 86400, validUntil: null, updatesUntil: NOW + 365 * 86400, demo: null, features: {}, installId: "123e4567-e89b-42d3-a456-426614174000", checkedAt: NOW, siteBase: null };
const KEY_BODY = "0101010101010101010";
const ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
const KEY = KEY_BODY + ALPHABET[require("node:crypto").createHash("sha256").update(KEY_BODY).digest()[0] & 31];
const fp = { uuid: "1".repeat(32), disk: "2".repeat(32), guid: "3".repeat(32), board: "4".repeat(32) };
const offlinePayload = {
  key: KEY, fp, install: BASE_STATUS.installId, nonce: "TEST-nonce",
  app: { version: "2.0.0", build: "TEST", platform: "win-x64" },
};
const offlineURL = "https://site.test/activate#" + Buffer.from(JSON.stringify(offlinePayload)).toString("base64url");

(async () => {
  await new Promise((resolve) => server.listen(18792, "127.0.0.1", resolve));
  const browser = await chromium.launch({ headless: true });
  let checks = 0;
  try {
    for (const theme of ["light", "dark"]) {
      const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
      await context.addInitScript((theme) => localStorage.setItem("crator-theme", theme), theme);
      let status = { ...BASE_STATUS };
      let failure = null;
      let available = false;
      const activations = [];
      const errors = [];
      let scene = 0;
      const page = await context.newPage();
      page.on("pageerror", (error) => errors.push(error.message));
      await context.route("**/*", async (route) => {
        const url = new URL(route.request().url());
        if (url.port === "18792") return route.continue();
        if (url.hostname !== "127.0.0.1" || url.port !== "18793") return route.abort();
        let data = {};
        let code = 200;
        if (url.pathname === "/api/licence") data = status;
        else if (url.pathname === "/api/licence/activate") {
          const body = route.request().postDataJSON(); activations.push(body);
          if (failure && !body.move) { data = failure; code = 400; }
          else { status = { ...BASE_STATUS }; data = status; }
        } else if (url.pathname === "/api/licence/refresh") data = status;
        else if (url.pathname === "/api/licence/deactivate") { status = { ...BASE_STATUS, state: "unlicensed", type: null }; data = status; }
        else if (url.pathname === "/api/licence/offline-request") data = { available, url: available ? offlineURL : null };
        else if (url.pathname === "/api/licence/file") { status = { ...BASE_STATUS, offline: true }; data = status; }
        else if (url.pathname === "/api/meta") data = { platform: "windows", userTemplatesDir: "TEST", bubbleKinds: [], kindPresets: {}, symbologies: {} };
        else if (url.pathname === "/api/templates") data = { templates: [] };
        else if (url.pathname === "/api/runs") data = { runs: [] };
        else if (url.pathname === "/gemini/settings") data = { configured: false, source: "none", model: "TEST", configPath: "TEST" };
        else if (url.pathname.includes("update")) data = { supported: false, state: "idle" };
        else if (url.pathname === "/system/paths") data = { max_omr_threads: 8, recommended_omr_threads: 4, max_info_threads: 8 };
        await route.fulfill({ status: code, contentType: "application/json", body: JSON.stringify(data) });
      });
      const load = async (patch) => { status = { ...BASE_STATUS, ...patch }; await page.goto(`http://127.0.0.1:18792/?agent=18793&case=${scene++}#/settings?section=licence`); await page.locator("#licence-settings").waitFor(); };
      await load({ state: "dev", enforced: false });
      await page.getByText("In-house edition: no licence needed", { exact: true }).waitFor();
      assert.equal(await page.locator(".licence-banner").count(), 0); checks++;
      await load({ state: "checking" });
      await page.getByText("Checking your licence…", { exact: true }).waitFor(); checks++;
      await load({ state: "unlicensed", type: null });
      await page.getByRole("dialog").waitFor();
      await page.locator("#licence-key").pressSequentially("crtr-" + KEY.toLowerCase());
      assert.equal((await page.locator("#licence-key").inputValue()).replace(/[\s-]/g, ""), "CRTR" + KEY); checks++;
      await page.locator("#licence-key").fill("crtr-00000-00000-00000-00000");
      await page.getByRole("button", { name: "Activate", exact: true }).click();
      await page.getByText("This key has a typo — please check it.", { exact: true }).waitFor();
      assert.equal(activations.length, 0); checks++;
      await page.locator("#licence-key").fill(KEY.toLowerCase());
      assert.match(await page.locator("#licence-key").inputValue(), /^CRTR-(\w{5}-){3}\w{5}$/);
      failure = { detail: "TEST internal HTTP 500 detail" };
      await page.getByRole("button", { name: "Activate", exact: true }).click();
      await page.getByText("CRATOR could not complete this request. Try again in a minute.", { exact: true }).waitFor(); checks++;
      failure = { code: "no_seats", message: "This key is already used on another PC. Move it here?", movesLeft: 2 };
      await page.getByRole("button", { name: "Activate", exact: true }).click();
      await page.getByRole("button", { name: "Move here", exact: true }).click();
      await page.getByText("Activated", { exact: true }).waitFor();
      assert.equal(activations.at(-1).move, true); checks++;
      await page.getByRole("button", { name: "Move this licence to another PC", exact: true }).click();
      await page.getByRole("button", { name: "Stop scanning on this PC", exact: true }).click();
      await page.getByRole("button", { name: "Look around first", exact: true }).click();
      await page.locator(".licence-banner").getByText("Not activated", { exact: true }).waitFor(); checks++;
      await page.getByRole("button", { name: "Enter key", exact: true }).click();
      await page.getByRole("button", { name: "Privacy policy", exact: true }).click();
      assert.match(page.url(), /section=licence/); checks++;
      await load({ state: "demo", type: "demo", demo: { endsAt: NOW + 6 * 86400, scansLeft: 8214, vm: false } });
      await page.locator(".licence-banner").getByText(/Demo.*8,214 scans.*6 days left/).waitFor(); checks++;
      await load({ checkedAt: NOW + 23 * 86400 });
      await page.locator(".licence-banner").getByText("Connect to the internet for a minute so CRATOR can renew its licence", { exact: true }).waitFor(); checks++;
      for (const reason of ["expired", "paused", "revoked", "wrong_pc", "clock_behind", "demo_ended", "demo_used_up", "bad_lease"]) {
        await load({ state: "readonly", reason });
        await page.locator(".licence-banner button").waitFor();
        assert.equal(await page.locator(".licence-banner").count(), 1);
        assert.ok((await page.locator(".licence-banner").innerText()).length > 30); checks++;
      }
      await load({});
      await page.getByRole("button", { name: "This PC has no internet", exact: true }).click();
      await page.getByRole("button", { name: "Create activation link", exact: true }).click();
      await page.getByText("Offline activation is not available yet.", { exact: true }).waitFor();
      await page.getByRole("button", { name: "Close", exact: true }).click(); checks++;
      available = true;
      await page.getByRole("button", { name: "This PC has no internet", exact: true }).click();
      await page.getByRole("button", { name: "Create activation link", exact: true }).click();
      await page.getByRole("img", { name: "Offline activation link", exact: true }).waitFor();
      assert.equal(await page.getByRole("textbox").filter({ visible: true }).count() >= 1, true);
      assert.equal(await page.locator("textarea[readonly]").inputValue(), offlineURL);
      await page.locator("input[type=file]").last().setInputFiles({ name: "licence_TEST.json", mimeType: "application/json", buffer: Buffer.from("{}") });
      await page.getByText("Licence file loaded", { exact: true }).waitFor();
      await page.getByRole("button", { name: "Close", exact: true }).click(); checks++;
      await page.evaluate(() => window.dispatchEvent(new CustomEvent("crator-licence-blocked", { detail: "Enter your licence or demo key to start scanning." })));
      await page.getByRole("dialog").getByRole("button", { name: "Open licence settings", exact: true }).click(); checks++;
      assert.deepEqual(errors, []);
      await context.close();
    }
    console.log(`${checks} browser checks passed (light and dark); no page errors.`);
  } finally { await browser.close(); await new Promise((resolve) => server.close(resolve)); }
})().catch((error) => { console.error(error); server.close(); process.exitCode = 1; });
