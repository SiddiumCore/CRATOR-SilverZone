/* All API responses are synthetic; only the temporary local UI server is contacted. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const { chromium } = require(process.env.CRATOR_PLAYWRIGHT_PACKAGE || "playwright-core");
const output = path.resolve(process.argv[2]);
const dist = path.resolve(__dirname, "../../web/dist");
const MIME = {
  ".js": "application/javascript",
  ".css": "text/css",
  ".html": "text/html",
  ".woff2": "font/woff2",
  ".png": "image/png",
  ".webp": "image/webp",
};
const server = http.createServer((request, response) => {
  const pathname = new URL(request.url, "http://localhost").pathname.replace(/\/$/, "/index.html");
  const file = path.resolve(dist, "." + pathname);
  if (!file.startsWith(dist + path.sep)) {
    response.writeHead(403).end();
    return;
  }
  fs.readFile(file, (error, bytes) => {
    if (error) response.writeHead(404).end();
    else {
      response.setHeader("Content-Type", MIME[path.extname(file)] || "application/octet-stream");
      response.end(bytes);
    }
  });
});
const NOTES = "School update TEST notes\n<img src=x onerror=window.TEST_attack=true>\nSecond line.";
const scenes = {
  idle: "Ready to check for updates",
  checking: "Checking for updates",
  available: "CRATOR 9.1.0 is ready to install.",
  current: "CRATOR is up to date",
  check_failed: "Could not check for updates",
  downloading: "Downloading CRATOR 9.1.0",
  validating: "Verifying the downloaded update",
  ready: "Download verified; preparing installation",
  downloaded: "The verified macOS ZIP is in Downloads. Quit CRATOR, extract the ZIP, and replace CRATOR.app in Applications.",
  installing: "Installing CRATOR 9.1.0 and restarting",
  updated: "Updated successfully",
  failed: "Update could not be installed",
  rolled_back: "The previous working CRATOR version was restored.",
  renewal_required: "CRATOR 9.1.0 is available with an updates renewal. Your licence includes updates released until 8 October 2026.",
  plan_missing: "CRATOR 9.1.0 is available with an updates plan. Your licence does not include paid updates.",
  blocked: "This version is paused by CRATOR.",
  verification_failed: "The update could not be verified, so it was not installed.",
  website_required: "Download the new version from the website.",
  managed: "Updates are managed by your IT team.",
  stale: "This update is older than one CRATOR has already checked. Try again later.",
  no_asset: "This update is not available for this computer.",
};
const licence = {
  state: "licensed", reason: null, enforced: true, type: "paid", licensee: "Synthetic School",
  keyHint: "TEST", seats: 1, pcsUsed: 1, movesLeft: 2, offline: false,
  leaseExpires: 1900000000, renewDue: 1900000000, validUntil: null, updatesUntil: 1791503999,
  demo: null, features: {}, installId: "TEST", checkedAt: 1791504000, siteBase: null,
};

(async () => {
  fs.mkdirSync(output, { recursive: true });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const port = server.address().port;
  const browser = await chromium.launch({ headless: true });
  const captures = [];
  let checks = 0;
  const pageErrors = [];
  try {
    for (const theme of ["light", "dark"]) {
      const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
      await context.addInitScript(theme => {
        localStorage.setItem("crator-theme", theme);
        localStorage.setItem("crator-prefs-v2", JSON.stringify({ sidebarCollapsed: false }));
      }, theme);
      let updater = {};
      let licenceStatus = licence;
      let checksRequested = 0;
      let installsRequested = 0;
      const settingsSaved = [];
      await context.route("**/*", async route => {
        const url = new URL(route.request().url());
        if (url.hostname === "127.0.0.1" && Number(url.port) === port) return route.continue();
        if (url.hostname !== "127.0.0.1" || url.port !== "18816") return route.abort();
        let data = {};
        if (url.pathname === "/health") data = { status: "ok", appId: "crator", version: "1.2.0" };
        else if (url.pathname === "/api/licence") data = licenceStatus;
        else if (url.pathname === "/api/meta") {
          data = { platform: "windows", userTemplatesDir: "TEST", bubbleKinds: [], kindPresets: {}, symbologies: {} };
        } else if (url.pathname === "/api/templates") data = { templates: [] };
        else if (url.pathname === "/api/runs") data = { runs: [] };
        else if (url.pathname === "/gemini/settings") {
          data = { configured: false, source: "none", model: "TEST", configPath: "TEST" };
        } else if (url.pathname === "/system/paths") {
          data = { max_omr_threads: 8, recommended_omr_threads: 4, max_info_threads: 8 };
        } else if (url.pathname === "/updater/check") {
          checksRequested++;
          data = updater;
        } else if (url.pathname === "/updater/install") {
          installsRequested++;
          data = { ...updater, started: false };
        } else if (url.pathname === "/updater/settings") {
          const saved = route.request().postDataJSON();
          settingsSaved.push(saved);
          updater = {
            ...updater, disableUpdates: saved.disableUpdates, updatesDisabled: saved.disableUpdates,
            state: saved.disableUpdates ? "managed" : "idle",
            message: saved.disableUpdates ? scenes.managed : scenes.idle,
          };
          data = updater;
        } else if (url.pathname === "/updater/status") data = updater;
        await route.fulfill({ contentType: "application/json", body: JSON.stringify(data) });
      });
      const page = await context.newPage();
      page.on("pageerror", error => pageErrors.push(error.message));
      let loadId = 0;
      const load = async (state, patch = {}) => {
        updater = {
          appId: "crator", currentVersion: "1.2.0", latestVersion: "9.1.0",
          supported: true, packaged: true, busy: false, platform: "windows", installMode: "automatic",
          updateAvailable: state === "available", state, message: scenes[state], notes: NOTES,
          updatesDisabled: state === "managed", updatePolicyOn: state === "managed", disableUpdates: false,
          assetSize: 1024 * 1024, bytesDownloaded: 512 * 1024, downloadPercent: 50,
          archiveOpened: true, siteUrl: null, ...patch,
        };
        await page.goto(`http://127.0.0.1:${port}/?agent=18816&scene=${state}&case=${++loadId}#\/settings`);
        await page.getByRole("heading", { name: "Settings", exact: true }).waitFor();
        await page.locator(".sidebar-footer").getByText("Version 1.2.0", { exact: true }).waitFor();
      };
      const shot = async name => {
        await page.waitForTimeout(100);
        const file = `${theme}_${name}_TEST.png`;
        await page.screenshot({ path: path.join(output, file), animations: "disabled" });
        captures.push(file);
      };
      for (const state of Object.keys(scenes)) {
        const before = checksRequested;
        const patch = state === "downloaded" ? { platform: "macos", installMode: "assisted" }
          : state === "plan_missing" ? { state: "renewal_required" } : {};
        await load(state, patch);
        if (["renewal_required", "plan_missing", "website_required"].includes(state)) {
          assert.equal(await page.getByRole("link", { name: "Visit the website" }).count(), 0);
        }
        if (state === "managed") {
          assert.equal(checksRequested, before, "Lab mode must make no check request on mount");
          assert.equal(await page.locator(".sidebar-footer").getByRole("button", { name: "Check for updates" }).count(), 0);
          assert.equal(await page.getByRole("checkbox", { name: /Let IT staff/ }).isDisabled(), true);
        } else {
          if (await page.getByRole("dialog").count() === 0) {
            await page.getByRole("button", { name: "Release notes", exact: true }).click();
          }
          const dialog = page.getByRole("dialog");
          await dialog.waitFor();
          assert.equal(await dialog.locator("img").count(), 0, "Release notes must be plain escaped text");
          assert.equal(await page.evaluate(() => window.TEST_attack), undefined);
          assert.equal(await dialog.getByText(NOTES, { exact: true }).count(), 1);
          const information = [
            "available", "renewal_required", "plan_missing", "blocked", "verification_failed", "website_required", "stale", "no_asset",
          ];
          if (information.includes(state)) {
            assert.equal(await dialog.getByText(scenes[state], { exact: true }).count(), 1);
          }
        }
        await shot(state);
        checks++;
      }
      for (const state of ["renewal_required", "website_required"]) {
        await load(state, { siteUrl: "https://site.TEST/" });
        assert.equal(await page.locator(".sidebar-footer").getByRole("link", { name: "Visit the website" }).count(), 1);
        await shot(`${state}_website_link`);
        checks++;
      }
      await load("managed", { updatePolicyOn: false, disableUpdates: true });
      let savedResponse = page.waitForResponse(response => response.url().endsWith("/updater/settings"));
      await page.getByText("Let IT staff manage updates (turn off update checks)", { exact: true }).click();
      await savedResponse;
      assert.equal(settingsSaved.at(-1).disableUpdates, false);
      await page.locator(".sidebar-footer").getByRole("button", { name: "Check for updates" }).waitFor();
      savedResponse = page.waitForResponse(response => response.url().endsWith("/updater/settings"));
      await page.getByText("Let IT staff manage updates (turn off update checks)", { exact: true }).click();
      await savedResponse;
      assert.equal(settingsSaved.at(-1).disableUpdates, true);
      await shot("lab_setting");
      checks++;
      licenceStatus = { ...licence, state: "readonly", reason: "update_not_covered" };
      await load("current");
      await page.locator(".licence-banner").getByText(/This version of CRATOR needs an updates renewal/).waitFor();
      assert.equal(await page.getByText(/until \{date\}/).count(), 0, "Both licence views must substitute the coverage date");
      await shot("manually_installed_uncovered_paid");
      checks++;
      licenceStatus = {
        ...licence, state: "readonly", reason: "update_not_covered",
        updatesUntil: Date.UTC(2026, 9, 9, 23, 59, 58) / 1000,
      };
      await load("current");
      const boundaryBanner = page.locator(".licence-banner");
      await boundaryBanner.getByText(/until 8 October 2026\./).waitFor();
      assert.equal(await boundaryBanner.getByText(/until 9 October 2026/).count(), 0);
      await shot("partial_day_coverage");
      checks++;
      licenceStatus = { ...licence, updatesUntil: Date.UTC(2026, 9, 9, 23, 59, 59) / 1000 };
      await load("current");
      await page.locator(".licence-banner").getByText(/needs an updates renewal/).waitFor({ state: "hidden" });
      assert.equal(await page.locator(".licence-banner").getByText(/needs an updates renewal/).count(), 0);
      await shot("covered_renewal_resolved");
      checks++;
      assert.equal(installsRequested, 0, "Restricted or review-only scenes must never request installation");
      await context.close();
    }
    assert.deepEqual(pageErrors, []);
    const result = { checks, screenshots: captures.length, pageErrors, captures };
    fs.writeFileSync(path.join(output, "browser_TEST.json"), JSON.stringify(result, null, 2));
    console.log(JSON.stringify(result));
  } finally {
    await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
})().catch(error => {
  console.error(error);
  server.close();
  process.exitCode = 1;
});
