import { api, download, esc, page, run, title } from "./shared.js";
import { errors, localErrors } from "./messages.js";
const tables = [
  ["keys", "Keys"], ["pcs", "PCs"], ["seats", "Seats"],
  ["usage", "Usage (30 days)"], ["demo_requests", "Demo requests"], ["acceptances", "Terms acceptances"]
];
export async function exportPage() {
  page.innerHTML = title("Export", "Download a read-only copy. Exports never include full licence keys or PC encryption keys.") + `
  <section class="card">
    <form id="export-form" class="filters">
      <label>
        Table
        <select name="table">
          ${tables.map(([value, label]) => `
  <option value="${value}">${esc(label)}</option>
`).join("")}</select>
      </label>
      <label>
        File type
        <select name="format">
          <option value="csv">CSV · Excel / Sheets</option>
          <option value="json">JSON</option>
        </select>
      </label>
      <button class="primary">Download export</button>
    </form>
    <p class="muted">
      CSV text that could act as a spreadsheet formula is prefixed with an apostrophe.
      The Google Sheet mirror uses a separate read-only access token.
    </p>
  </section>
`;
  const form = page.querySelector("#export-form");
  form.onsubmit = (event) => {
    event.preventDefault();
    run(event.submitter, async () => {
      const table = form.elements.table.value, format = form.elements.format.value;
      if (format === "json") {
        const rows = [];
        let offset2 = 0;
        do {
          const data = await api(`export?table=${table}&format=json&limit=500&offset=${offset2}`);
          rows.push(...data.rows);
          offset2 = data.next;
        } while (offset2 !== null);
        download(JSON.stringify({ table, rows }, null, 2), `CRATOR-${table}.json`, "application/json");
        return;
      }
      const parts = [];
      let offset = 0;
      do {
        let response;
        try {
          response = await fetch(`/admin/api/export?table=${table}&format=csv&limit=500&offset=${offset}`, { cache: "no-store" });
        } catch {
          throw new Error(localErrors.network);
        }
        if (!response.ok) {
          let data;
          try {
            data = await response.json();
          } catch {
            throw new Error(localErrors.response);
          }
          throw new Error(errors[data.error] ?? errors.server_error);
        }
        const text = await response.text();
        parts.push(offset === 0 ? text : text.slice(text.indexOf("\r\n") + 2));
        const next = response.headers.get("X-Next-Offset");
        offset = next === null ? null : Number(next);
      } while (offset !== null);
      download(parts.join(""), `CRATOR-${table}.csv`, "text/csv");
    });
  };
}
