import { api, confirmAction, date, esc, notice, page, pager, run, table, title } from "./shared.js";
import { confirmations } from "./messages.js";
import { showKeys } from "./secrets.js";
export async function requestsPage(settings) {
  let offset = 0;
  const load = async (start) => {
    offset = start;
    const data = await api(`demo-requests?limit=50&offset=${offset}`);
    page.innerHTML = title("Demo requests", "Newest requests first. Approve a school, then send its key yourself.") + `
  <section id="request-key" class="card" hidden></section>
  <section class="card">
    ${table(["School / contact", "Requested", "Message", "Status / action"], data.requests.map((item) => [
      `
  ${esc(item.school || item.name)}
  <br>
  ${esc(item.name)}
  <br>
  <small>${esc(item.email)} · ${esc(item.phone)}</small>
`,
      date(item.created_at),
      `
  ${esc(item.message)}
  <br>
  <small>Students: ${item.students ?? "Not given"}</small>
`,
      item.status === "new" ? `
  <div class="actions">
    <button data-request="${esc(item.id)}" data-choice="approve">Approve</button>
    <button data-request="${esc(item.id)}" data-choice="decline">Decline</button>
  </div>
` : `
  <span class="badge">${esc(item.status === "approved" ? "Approved" : "Declined")}</span>
  ${item.approved_key_id ? `
  <br>
  <a href="#key/${esc(item.approved_key_id)}">View key details</a>
` : ""}
`
    ]), "No demo requests yet.")}
    <div id="pager" class="pager"></div>
  </section>
`;
    pager(offset, data.requests.length, load);
    page.querySelectorAll("[data-choice]").forEach((button) => button.onclick = () => run(button, async () => {
      const choice = button.dataset.choice;
      if (!await confirmAction(confirmations[choice])) return;
      const result = await api(`demo-requests/${button.dataset.request}/${choice}`, {});
      const cell = button.closest("td");
      cell.innerHTML = `
  <span class="badge">${choice === "approve" ? "Approved" : "Declined"}</span>
`;
      if (choice === "approve") {
        showKeys(page.querySelector("#request-key"), [result], settings);
        page.querySelector("#request-key").scrollIntoView({ block: "start" });
      } else notice("Demo request declined.");
    }));
  };
  await load(0);
}
