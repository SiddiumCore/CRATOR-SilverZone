import { api, confirmAction, date, esc, notice, page, pager, run, table, title } from "./shared.js";
import { confirmations } from "./messages.js";
export async function releasesPage() {
  page.innerHTML = title("Releases", "Blocked versions are never installed by updates. Installed copies stay on the PC.") + `
  <section class="card">
    <h2>Set a version policy</h2>
    <form id="release-form" class="filters">
      <label>
        Version
        <input name="version" placeholder="1.2.3" pattern="[0-9]+.[0-9]+.[0-9]+" maxlength="32" required>
      </label>
      <label>
        Policy
        <select name="state">
          <option value="blocked">Block</option>
          <option value="allowed">Allow</option>
        </select>
      </label>
      <button class="primary">Save policy</button>
    </form>
    <div id="release-list"></div>
    <div id="pager" class="pager"></div>
  </section>
`;
  let offset = 0;
  const load = async (start = offset) => {
    offset = start;
    const data = await api(`releases?limit=50&offset=${offset}`);
    page.querySelector("#release-list").innerHTML = table(["Version", "Policy", "Updated", "Action"],
      data.releases.map((item) => [esc(item.version), `<span class="badge ${item.state === "blocked" ? "badge-revoked" : "badge-active"}">${item.state === "blocked" ? "Blocked" : "Allowed"}</span>`, date(item.updated_at), `
  <button data-version="${esc(item.version)}" data-state="${item.state === "blocked" ? "allowed" : "blocked"}">
    ${item.state === "blocked" ? "Allow" : "Block"}
  </button>
`]));
    pager(offset, data.releases.length, load);
    page.querySelectorAll("[data-version]").forEach((button) => button.onclick = () => run(button,
      () => save(button.dataset.version, button.dataset.state)));
  };
  const save = async (version, state) => {
    if (!await confirmAction(confirmations[state === "blocked" ? "block" : "allow"])) return;
    await api("releases", { version, state }, "PUT");
    await load();
    notice("Version policy saved.", "success");
  };
  const form = page.querySelector("#release-form");
  form.onsubmit = (event) => {
    event.preventDefault();
    run(event.submitter, () => save(form.elements.version.value, form.elements.state.value));
  };
  await load();
}
