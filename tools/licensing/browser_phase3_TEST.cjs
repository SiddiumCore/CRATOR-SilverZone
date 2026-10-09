/* Real isolated agent + loopback-only browser checks and review screenshots. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const http = require("node:http");
const path = require("node:path");
const { chromium } = require(process.env.CRATOR_PLAYWRIGHT_PACKAGE || "playwright-core");
const out = path.resolve(process.argv[2]);
const dist = path.resolve(__dirname, "../../web/dist");
const MIME = {
  ".js": "application/javascript",
  ".css": "text/css",
  ".html": "text/html",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".woff2": "font/woff2",
  ".webp": "image/webp",
};
const server = http.createServer((req, res) => {
  const url = new URL(req.url, "http://localhost");
  if (url.pathname === "/TEST/artwork") {
    const kind = url.searchParams.get("kind");
    const theme = url.searchParams.get("theme");
    res.setHeader("Content-Type", "text/html");
    res.end(
      `<html><body style="margin:0;background:${theme === "dark" ? "#151923" : "#eff2f7"};` +
      `height:100vh;display:flex;align-items:center;justify-content:center">` +
      `<img alt="Demo ${kind}" style="height:98vh;max-width:98vw;object-fit:contain" ` +
      `src="http://127.0.0.1:18793/TEST/image/${kind}"></body></html>`
    );
    return;
  }
  const file = path.resolve(dist, "." + url.pathname.replace(/\/$/, "/index.html"));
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

(async () => {
  fs.mkdirSync(out, { recursive: true });
  await new Promise(resolve => server.listen(18792, "127.0.0.1", resolve));
  const browser = await chromium.launch({ headless: true });
  const info = await (await fetch("http://127.0.0.1:18793/TEST/info")).json();
  let checks = 0;
  const problems = [];
  try {
    for (const theme of ["light", "dark"]) {
      const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
      await context.addInitScript(({theme, info}) => {
        localStorage.setItem("crator-theme", theme);
        localStorage.setItem("crator-prefs-v2", JSON.stringify({ templateId: "silverzone-olympiad", inputDir: info.input,
          outputDir: info.processOutput, formats: ["csv", "xlsx"], handwriting: "off", workersMode: "custom", workers: 1,
          outputMode: "replace", infoThreads: 1, sidebarCollapsed: false, handwritingRules: 5 }));
      }, {theme, info});
      // Do not let the settings endpoint touch an owner's runtime credential file.
      await context.route("**/*", async route => {
        const url = new URL(route.request().url());
        if (url.hostname !== "127.0.0.1" || !["18792", "18793"].includes(url.port)) return route.abort();
        if (url.pathname === "/gemini/settings") return route.fulfill({contentType: "application/json",
          body: JSON.stringify({ configured: false, source: "none", model: "TEST", configPath: "TEST" })});
        return route.continue();
      });
      const page = await context.newPage();
      page.on("pageerror", error => problems.push(error.message));
      const scene = async name => {
        const response = await context.request.post("http://127.0.0.1:18793/TEST/scene", { data: { scene: name },
          headers: { Origin: "http://127.0.0.1:18792" } });
        assert.equal(response.status(), 200);
      };
      const opened = await context.request.post("http://127.0.0.1:18793/api/runs/open", {
        data: {dir: info.output}, headers: {Origin: "http://127.0.0.1:18792"}
      });
      assert.equal(opened.status(), 200, await opened.text());
      const load = async hash => page.goto(`http://127.0.0.1:18792/?agent=18793#/${hash}`);
      const shot = async name => {
        await page.locator("img").evaluateAll(images => Promise.all(images.map(img => img.decode().catch(() => {}))));
        await page.waitForTimeout(250); // let menu/notice entrances reach their final frame
        await page.screenshot({ path: path.join(out, `${theme}_${name}_TEST.png`), animations: "disabled" });
      };
      const refusals = {
        scans: "This batch has 2 sheets, but your demo has 1 scans left. Choose a smaller folder.",
        ended: "This demo has ended. Buy CRATOR or enter a full licence key.",
        offline: "The demo needs the internet to start a batch. Connect for a minute (a phone hotspot works) and try again.",
        rate: "Please wait a little before trying again.",
      };
      for (const [name, message] of Object.entries(refusals)) {
        await scene(name);
        await load("process");
        await page.getByRole("button", { name: "Start processing", exact: true }).click();
        const notice = page.getByText(message, {exact: true});
        await notice.waitFor();
        await notice.scrollIntoViewIfNeeded();
        await shot(`batch_${name}`);
        checks++;
      }
      await scene("pending");
      await load(`results?dir=${encodeURIComponent(info.output)}`);
      await page.getByText("Waiting to confirm this batch with the CRATOR server — connect to the internet.", { exact: true }).waitFor();
      await shot("pending_seal");
      checks++;
      await scene("failed");
      await load(`results?dir=${encodeURIComponent(info.output)}`);
      await page.getByText(
        "This batch could not be confirmed. Contact CRATOR support, or use a full licence to evaluate it.",
        { exact: true }
      ).waitFor();
      assert.equal(await page.getByText(/Waiting to confirm this batch/).count(), 0);
      await shot("failed_seal");
      checks++;
      await scene("ready");
      await load("templates");
      await page.getByRole("button", { name: "My templates", exact: true }).click();
      await page.getByLabel("Protected: opens only on this PC", {exact: true}).first().waitFor();
      await shot("templates_locked");
      checks++;
      await page.getByRole("button", {name: "Template actions", exact: true}).first().click();
      assert.equal(await page.getByRole("button", { name: "Export file", exact: true }).isDisabled(), true);
      await page.getByText("Exporting templates needs a full licence.", { exact: true }).waitFor();
      await shot("templates_locked_export");
      checks++;
      await scene("invalid");
      await load(`evaluate?dir=${encodeURIComponent(info.output)}&tab=results`);
      await page.getByRole("button", {name: "Grade again", exact: true}).first().click();
      await page.getByText("This batch was not read by CRATOR on this PC, so the demo cannot evaluate it.", {exact: true}).waitFor();
      await shot("evaluate_refusal");
      checks++;
      for (const kind of ["checked", "pdf"]) {
        await page.goto(`http://127.0.0.1:18792/TEST/artwork?kind=${kind}&theme=${theme}`);
        await page.getByRole("img").evaluate(img => img.decode());
        await shot(`${kind}_demo_mark`);
        checks++;
      }
      await context.close();
    }
    assert.deepEqual(problems, []);
    fs.writeFileSync(
      path.join(out, "browser_results_TEST.json"),
      JSON.stringify({ checks, viewport: [1440, 900], themes: ["light", "dark"], pageErrors: problems }, null, 2)
    );
    console.log(`${checks} checks passed; light/dark 1440x900 screenshots saved; no page errors.`);
  } finally {
    await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
})().catch(error => {
  console.error(error);
  server.close();
  process.exitCode = 1;
});
