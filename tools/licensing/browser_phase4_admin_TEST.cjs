/* Render the real admin UI with synthetic API replies; every request is intercepted. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require(process.env.CRATOR_PLAYWRIGHT_PACKAGE || "playwright-core");
const root = path.resolve(__dirname, "../../licensing/worker/admin-ui");
const out = process.argv[2];
assert.ok(out, "Supply the screenshot directory");
fs.mkdirSync(out, { recursive: true });
const NOW = 1800000000;
const keyId = "k_010101010101";
const consent = {
  key_id: keyId, pc_id: "p_TEST", install: "123e4567-e89b-42d3-a456-426614174000",
  terms_version: "2026-10-2", privacy_version: "2026-10-2", institution: "Synthetic Acceptance School",
  accepted_at: NOW, received_at: NOW + 1,
};
const settings = { demoScans: 10000, demoVmScans: 1000, demoDays: 7, movesPerYear: 2 };
const detail = {
  key: { id: keyId, type: "paid", status: "active", customer_school: "Synthetic School", seats: 1,
    moves_per_year: 2, created_at: NOW, updates_until: null, valid_until: null, allow_offline: 1 },
  movesLeft: 2, audit: [], tickets: [], events: [], acceptances: [], acceptancesNext: null,
  seats: [{ pc_id: "p_TEST", install: consent.install, active: 1, terms_version: null }],
};

(async () => {
  const browser = await chromium.launch({ headless: true,
    args: ["--disable-background-networking", "--disable-component-update"] });
  let checks = 0;
  let screenshots = 0;
  const check = (condition) => {
    assert.ok(condition);
    checks += 1;
  };
  try {
    for (const theme of ["light", "dark"]) {
      for (const [width, height] of [[1440, 900], [1280, 720]]) {
        const context = await browser.newContext({ viewport: { width, height }, colorScheme: theme });
        const page = await context.newPage();
        const errors = [];
        let recorded = false;
        page.on("pageerror", error => errors.push(error.message));
        await context.route("**/*", async route => {
          const url = new URL(route.request().url());
          if (url.hostname !== "127.0.0.1" || url.port !== "18806") return route.abort();
          if (url.pathname.startsWith("/admin/api/")) {
            let data;
            if (url.pathname.endsWith("/settings")) data = settings;
            else if (url.pathname.includes("/keys/")) {
              data = recorded ? { ...detail, acceptances: [consent], seats: [{ ...detail.seats[0], ...consent }] } : detail;
            } else if (url.pathname.endsWith("/export")) {
              check(url.searchParams.get("table") === "acceptances");
              if (url.searchParams.get("format") === "csv") {
                const body = "terms_version,privacy_version,institution\r\n2026-10-2,2026-10-2,Synthetic Acceptance School\r\n";
                return route.fulfill({ contentType: "text/csv", body });
              }
              data = { rows: [consent], next: null };
            } else throw new Error("Unexpected admin endpoint: " + url.pathname);
            return route.fulfill({ contentType: "application/json", body: JSON.stringify(data) });
          }
          const file = path.resolve(root, "." + (url.pathname === "/" ? "/index.html" : url.pathname));
          check(file.startsWith(root + path.sep));
          if (!fs.existsSync(file)) return route.fulfill({ status: 404, body: "" });
          const contentType = file.endsWith(".js") ? "application/javascript"
            : file.endsWith(".css") ? "text/css" : "text/html";
          return route.fulfill({ contentType, body: fs.readFileSync(file) });
        });
        const shot = async name => {
          await page.screenshot({ path: path.join(out, `${theme}_${width}x${height}_admin-${name}.png`) });
          screenshots += 1;
        };
        await page.goto(`http://127.0.0.1:18806/#key/${keyId}`);
        await page.getByRole("heading", { name: "Terms acceptances", exact: true }).waitFor();
        check(await page.getByText("Not recorded", { exact: true }).count() === 2);
        await shot("old-client");
        recorded = true;
        await page.reload();
        await page.getByRole("cell", { name: consent.institution, exact: true }).waitFor();
        check(await page.getByText("Not recorded", { exact: true }).count() === 0);
        check(await page.getByRole("cell", { name: consent.terms_version, exact: true }).count() === 2);
        await shot("acceptances");
        await page.getByRole("link", { name: "Export", exact: true }).click();
        await page.locator('select[name="table"]').selectOption("acceptances");
        await shot("export");
        for (const format of ["json", "csv"]) {
          await page.locator('select[name="format"]').selectOption(format);
          const downloaded = page.waitForEvent("download");
          await page.getByRole("button", { name: "Download export", exact: true }).click();
          const file = await downloaded;
          const filename = path.join(out, `admin_acceptances_TEST.${format}`);
          await file.saveAs(filename);
          const text = fs.readFileSync(filename, "utf8");
          check(text.includes(consent.institution) && text.includes(consent.terms_version));
          if (format === "json") check(JSON.parse(text).rows[0].accepted_at === consent.accepted_at);
        }
        check(errors.length === 0);
        await context.close();
      }
    }
    const result = { checks, screenshots, pageErrors: 0 };
    fs.writeFileSync(path.join(out, "browser_phase4_admin_TEST.json"), JSON.stringify(result, null, 2));
    console.log(JSON.stringify(result));
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
