import { api, esc, number, page, pager, run, statusLabel, table, title, typeLabel } from "./shared.js";
import { keyFields, readFields, setupFields } from "./forms.js";
import { clearSecrets, showKeys } from "./secrets.js";
export async function keysPage(settings) {
  page.innerHTML = title("Keys", "Find a school, check a licence, or issue new keys.", `
  <a class="button primary" href="#create">Create keys</a>
`) + `
  <section class="card">
    <form id="search" class="filters">
      <label>
        Search
        <input name="q" maxlength="200" placeholder="School, name, e-mail, phone, notes or key id">
      </label>
      <label>
        Type
        <select name="type">
          <option value="">All types</option>
          <option value="demo">Demo</option>
          <option value="paid">Full licence</option>
        </select>
      </label>
      <label>
        Status
        <select name="status">
          <option value="">All statuses</option>
          <option value="active">Active</option>
          <option value="paused">Paused</option>
          <option value="revoked">Cancelled</option>
        </select>
      </label>
      <label>
        Origin
        <select name="origin">
          <option value="">All origins</option>
          <option value="app">Started from the app</option>
          <option value="admin">Made by you</option>
        </select>
      </label>
      <button class="primary">Search</button>
    </form>
    <div id="results"></div>
    <div id="pager" class="pager"></div>
  </section>
`;
  const load = async (offset) => {
    const params = new URLSearchParams(new FormData(page.querySelector("#search")));
    for (const name of ["type", "status", "origin"]) if (!params.get(name)) params.delete(name);
    params.set("offset", offset);
    params.set("limit", "50");
    const data = await api("keys?" + params);
    page.querySelector("#results").innerHTML = table(["School / customer", "Type", "Origin", "Status", "PCs allowed", "Key id"],
      data.keys.map((key) => [
      `
  ${esc(key.customer_school || key.customer_name || "No customer yet")}
  <br>
  <small>${esc(key.customer_email)}</small>
`,
      typeLabel(key.type),
      key.origin === "app" ? "Started from the app" : "Made by you",
      `
  <span class="badge">${statusLabel(key.status)}</span>
`,
      esc(key.seats),
      `
  <a href="#key/${esc(key.id)}">${esc(key.id)}</a>
`
    ]), "No keys match this search.");
    pager(offset, data.keys.length, load);
  };
  page.querySelector("#search").onsubmit = (event) => {
    event.preventDefault();
    run(event.submitter, () => load(0));
  };
  await load(0);
}
export async function createPage(settings) {
  page.innerHTML = title("Create keys", "Issue a demo to a handpicked school or a full licence after sale.") + `
  <section class="card">
    <form id="create-form">
      ${keyFields({}, settings)}
      <div class="actions">
        <button class="primary">Create keys</button>
        <a href="#keys">Back to keys</a>
      </div>
    </form>
    <p id="create-progress" role="status" hidden></p>
    <button id="create-more" hidden>Create another batch</button>
  </section>
  <section id="new-keys" class="card" hidden></section>
`;
  const form = page.querySelector("#create-form");
  setupFields(form);
  page.querySelector("#create-more").onclick = () => {
    clearSecrets();
    page.querySelector("#create-progress").hidden = true;
    form.hidden = false;
    page.querySelector("#create-more").hidden = true;
    form.elements.type.focus();
  };
  form.onsubmit = (event) => {
    event.preventDefault();
    run(event.submitter, async () => {
      const options = readFields(form);
      const total = options.count;
      const created = [];
      const progress = page.querySelector("#create-progress");
      const showResults = () => {
        if (!created.length || !form.isConnected) return;
        showKeys(page.querySelector("#new-keys"), created, settings);
        form.hidden = true;
        page.querySelector("#create-more").hidden = false;
        page.querySelector("#new-keys").scrollIntoView({ block: "start" });
      };
      progress.hidden = false;
      progress.textContent = `Created 0 of ${number(total)}\u2026`;
      try {
        while (created.length < total && form.isConnected) {
          const count = Math.min(100, total - created.length);
          const result = await api("keys", { ...options, count });
          created.push(...result.keys);
          progress.textContent = `Created ${number(created.length)} of ${number(total)}\u2026`;
        }
        progress.textContent = `Created ${number(created.length)} of ${number(total)}.`;
        showResults();
      } catch (error) {
        progress.textContent = `Created ${number(created.length)} of ${number(total)}. Stopped.`;
        showResults();
        throw error;
      }
    });
  };
}
