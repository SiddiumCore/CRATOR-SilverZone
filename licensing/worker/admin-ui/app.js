import { api, notice, page, run } from "./shared.js";
import { clearSecrets } from "./secrets.js";
import { overviewPage } from "./overview.js";
import { keysPage, createPage } from "./keys.js";
import { detailPage } from "./detail.js";
import { usagePage } from "./usage.js";
import { releasesPage } from "./releases.js";
import { auditPage } from "./audit.js";
import { exportPage } from "./export.js";
import { ordersPage, orderPage } from "./orders.js";
import { invoicesPage } from "./invoices.js";
import { icon } from "./icons.js";

document.querySelectorAll("[data-icon]").forEach((node) => node.innerHTML = icon(node.dataset.icon));
const scheme = matchMedia("(prefers-color-scheme: dark)");
const themeButton = document.querySelector("#theme-toggle");
let theme;
try {
  const saved = localStorage.getItem("crator-panel-theme");
  if (saved === "light" || saved === "dark") theme = saved;
} catch { /* The system theme also works when browser storage is unavailable. */ }
const applyTheme = () => {
  const current = theme ?? (scheme.matches ? "dark" : "light");
  document.documentElement.dataset.theme = current;
  const label = `Switch to ${current === "dark" ? "light" : "dark"} theme`;
  themeButton.setAttribute("aria-label", label);
  themeButton.title = label;
  themeButton.innerHTML = icon(current === "dark" ? "sun" : "moon");
};
themeButton.onclick = () => {
  theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  try { localStorage.setItem("crator-panel-theme", theme); } catch { /* Keep this tab's preference. */ }
  applyTheme();
};
scheme.addEventListener("change", applyTheme);
applyTheme();

const mobile = matchMedia("(max-width: 760px)");
const menu = document.querySelector("#menu-toggle"), sidebar = document.querySelector("#sidebar");
const backdrop = document.querySelector("#menu-backdrop");
const setMenu = (open) => {
  const expanded = mobile.matches && open;
  document.body.classList.toggle("menu-open", expanded);
  menu.setAttribute("aria-expanded", String(expanded));
  menu.setAttribute("aria-label", expanded ? "Close menu" : "Open menu");
  menu.innerHTML = icon(expanded ? "close" : "menu");
  sidebar.inert = mobile.matches && !expanded;
  document.querySelector("main").inert = expanded;
  backdrop.hidden = !expanded;
};
menu.onclick = () => {
  setMenu(menu.getAttribute("aria-expanded") !== "true");
  if (menu.getAttribute("aria-expanded") === "true") {
    sidebar.querySelector('nav a[aria-current="page"]')?.focus();
  }
};
sidebar.addEventListener("click", (event) => {
  const link = event.target.closest("a");
  if (link && mobile.matches) {
    setMenu(false);
    if (link.hash === location.hash) document.querySelector("main").focus({ preventScroll: true });
  }
});
backdrop.onclick = () => { setMenu(false); menu.focus(); };
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && menu.getAttribute("aria-expanded") === "true") {
    setMenu(false);
    menu.focus();
  }
});
mobile.addEventListener("change", () => setMenu(false));
setMenu(false);
document.querySelector(".skip").addEventListener("click", (event) => {
  event.preventDefault();
  setMenu(false);
  document.querySelector("main").focus();
});
let settings, loading = false;
async function render() {
  if (loading) return;
  loading = true;
  const hash = location.hash;
  setMenu(false);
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
      usage: usagePage, releases: releasesPage, audit: auditPage, export: exportPage };
    document.querySelectorAll("nav a").forEach((link) => {
      if (link.hash === "#" + (area === "key" || area === "create" ? "keys" : area === "order" ? "orders" : area)) {
        link.setAttribute("aria-current", "page");
      }
      else link.removeAttribute("aria-current");
    });
    if (area === "order" && /^CRT[0-9A-HJKMNP-TV-Z]{20}$/.test(id ?? "")) await orderPage(id);
    else if (area === "orders") await ordersPage();
    else if (area === "invoices") await invoicesPage();
    else if (area === "key" && /^k_[0-9A-HJKMNP-TV-Z]{12}$/.test(id ?? "")) await detailPage(id, settings);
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
