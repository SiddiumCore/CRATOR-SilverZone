import { api, date, esc, page, pager, table, title } from "./shared.js";
export async function auditPage() {
  page.innerHTML = title("Audit log", "Every owner action and key reveal, newest first.") + `
  <section class="card">
    <div id="audit-rows"></div>
    <div id="pager" class="pager"></div>
  </section>
`;
  const load = async (offset) => {
    const data = await api(`audit?limit=50&offset=${offset}`);
    page.querySelector("#audit-rows").innerHTML = table(["When", "Who", "Action / item", "Changes"],
      data.audit.map((item) => [date(item.at), esc(item.actor), `
  ${esc(item.action)}
  <br>
  <small>${esc(item.target_id)}</small>
`, `
  <details>
    <summary>View changes</summary>
    <pre>${esc(item.changes_json)}</pre>
  </details>
`]));
    pager(offset, data.audit.length, load);
  };
  await load(0);
}
