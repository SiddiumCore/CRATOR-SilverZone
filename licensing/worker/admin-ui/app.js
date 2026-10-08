import { api, notice, page, run } from "./shared.js";
import { clearSecrets } from "./secrets.js";
import { overviewPage } from "./overview.js";
import { keysPage, createPage } from "./keys.js";
import { detailPage } from "./detail.js";
import { requestsPage } from "./requests.js";
import { usagePage } from "./usage.js";
import { releasesPage } from "./releases.js";
import { auditPage } from "./audit.js";
import { exportPage } from "./export.js";
let settings, loading = false;
async function render() {
  if (loading) return;
  loading = true;
  const hash = location.hash;
  clearSecrets();
  notice();
  page.innerHTML = `
  <p>Loading…</p>
  <button id="retry" hidden>Try again</button>
`;
  page.setAttribute("aria-busy", "true");
  try {
    settings ??= await api("settings");
    const [area, id] = (hash.slice(1) || "overview").split("/");
    const routes = { overview: overviewPage, keys: () => keysPage(settings), create: () => createPage(settings),
      requests: () => requestsPage(settings), usage: usagePage, releases: releasesPage, audit: auditPage, export: exportPage };
    document.querySelectorAll("nav a").forEach((link) => {
      if (link.hash === "#" + (area === "key" || area === "create" ? "keys" : area)) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    if (area === "key" && /^k_[0-9A-HJKMNP-TV-Z]{12}$/.test(id ?? "")) await detailPage(id, settings);
    else if (routes[area]) await routes[area]();
    else page.innerHTML = `
  <h1>Page not found</h1>
  <p>Choose a page from the navigation to continue.</p>
`;
    document.querySelector("main").focus({ preventScroll: true });
  } catch (error) {
    notice(error.message);
    const retry = page.querySelector("#retry");
    if (retry) {
      retry.hidden = false;
      retry.onclick = () => run(retry, render);
    }
  } finally {
    loading = false;
    page.removeAttribute("aria-busy");
    if (location.hash !== hash) render();
  }
}
window.addEventListener("hashchange", render);
window.addEventListener("pagehide", clearSecrets);
render();
