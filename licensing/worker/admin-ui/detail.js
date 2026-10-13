import { api, confirmAction, date, esc, notice, number, page, pager, run, statusLabel, table, timeValue, title,
  typeLabel } from "./shared.js";
import { confirmations, localErrors } from "./messages.js";
import { keyFields, readFields, setupFields } from "./forms.js";
import { clearSecrets, showKeys } from "./secrets.js";
import { icon } from "./icons.js";
const description = (entries) => `
  <dl>${entries.map(([label, value]) => `
  <dt>${esc(label)}</dt>
  <dd>${esc(value)}</dd>
`).join("")}</dl>
`;
const auditRows = (rows) => table(["When", "Who", "Action", "Details"], rows.map((row) => [date(row.at), esc(row.actor), esc(row.action), `
  <pre>${esc(row.changes_json)}</pre>
`]));
export async function detailPage(id, settings) {
  let data = await api("keys/" + encodeURIComponent(id));
  const refresh = async () => {
    data = await api("keys/" + encodeURIComponent(id));
    seatsOffset = 0;
    clearSecrets();
    render();
  };
  let seatsOffset = 0;
  const loadSeats = async (offset) => {
    data = await api(`keys/${encodeURIComponent(id)}?seatsOffset=${offset}`);
    seatsOffset = offset;
    clearSecrets();
    render();
  };
  const patch = (body) => api("keys/" + id, body, "PATCH");
  const render = () => {
    const k = data.key, demo = k.type === "demo", started = k.demo_started_at;
    const previous = data.audit.find((row) => row.action === "key.replace" && row.target_id !== id)?.target_id;
    page.innerHTML = title(k.customer_school || k.customer_name || "Licence details", `${typeLabel(k.type)} · ${id}`, `
  <a class="button" href="#keys">Back to keys</a>
`) + (previous ? `
  <p>
    This key replaces
    <a href="#key/${esc(previous)}">${esc(previous)}</a>. Open the previous key for earlier PC history and demo batches.
  </p>
` : "") + `
  <div class="detail-status">
    <span class="badge badge-${esc(k.status)}">${statusLabel(k.status)}</span>
    <span class="badge ${demo ? "badge-demo" : "badge-paid"}">${typeLabel(k.type)}</span>
    <span class="badge ${k.origin === "app" ? "badge-app" : "badge-origin"}">${k.origin === "app" ? "Started from the app" : "Made by you"}</span>
    <span class="muted">Created ${date(k.created_at)}</span>
  </div>
  <section id="revealed" class="card" hidden></section>
  <div class="grid">
    <section class="card">
      <div class="section-heading">${icon("school")}<h2>School and contact</h2></div>
      ${description([
        ["Name", k.customer_name || "\u2014"],
        ["School", k.customer_school || "\u2014"],
        ["E-mail", k.customer_email || "\u2014"],
        ["Phone", k.customer_phone || "\u2014"],
        ["GSTIN", k.customer_gstin || "\u2014"],
        ["Billing name", k.customer_billing_name || "\u2014"],
        ["Billing address", k.customer_billing_address || "\u2014"],
        ["Notes", k.notes || "\u2014"]
      ])}
    </section>
    <section class="card">
      <div class="section-heading">${icon("keys")}<h2>Licence</h2></div>
      ${description([
        ["PCs allowed", number(k.seats)],
        ["Moves per year", number(k.moves_per_year)],
        ["Moves left", demo ? "Not used for demos" : number(data.movesLeft)],
        ["Moves reset", date(k.moves_reset_at)],
        ["Updates until", k.updates_until == null ? "No end date" : date(k.updates_until)],
        ["Licence end", k.valid_until == null ? "Lifetime" : date(k.valid_until)],
        ["Offline allowed", k.allow_offline ? "Yes" : "No"]
      ])}
    </section>
  </div>
  ${demo ? `
  <section class="card">
    <div class="section-heading">${icon("demo")}<h2>Demo usage</h2></div>
    ${description([
      ["Scans used", number(k.demo_scans_used)],
      ["Scans left", k.demo_scans_total == null ? "Set when first activated"
        : number(Math.max(0, k.demo_scans_total - k.demo_scans_used))],
      ["Scan limit", k.demo_scans_total == null ? "Normal / virtual PC defaults" : number(k.demo_scans_total)],
      ["Started", started == null ? "Not activated yet" : date(started)],
      ["Ends", started == null ? "After " + k.demo_days + " days from activation" : date(started + k.demo_days * 86400)]
    ])}
    <details id="extend">
      <summary>Extend demo</summary>
      <form id="extend-form" class="form-grid">
        <label>
          Extra days
          <input name="extraDays" type="number" min="0" max="3650" value="0" required>
        </label>
        <label>
          Extra scans
          <input name="extraScans" type="number" min="0" max="1000000000" value="0" required>
        </label>
        <div class="wide actions">
          <button class="primary">Extend demo</button>
        </div>
      </form>
      <p class="muted">For an ended demo, add enough days to move the end date into the future.</p>
    </details>
    <details id="convert">
      <summary>Convert demo to full licence</summary>
      <form id="convert-form" class="form-grid">
        <label>
          PCs allowed
          <input name="seats" type="number" min="1" max="100000" value="1" required>
        </label>
        <label>
          Updates until (UTC)
          <input name="updatesUntil" type="date" value="${new Date(Date.now() + 365 * 864e5).toISOString().slice(0, 10)}">
        </label>
        <label>
          Licence end (UTC; empty = lifetime)
          <input name="validUntil" type="date">
        </label>
        <div class="wide actions">
          <button class="primary">Convert to full licence</button>
        </div>
      </form>
    </details>
  </section>
` : ""}
  <section class="card">
    <details>
      <summary>Edit details and settings</summary>
      <p class="muted">An empty customer field clears it. Empty licence end means lifetime.</p>
      <form id="edit-form">
        ${keyFields(k, settings, false)}
        <div class="actions">
          <button class="primary">Save changes</button>
        </div>
      </form>
    </details>
  </section>
  <section class="card">
    <div class="section-heading">${icon("monitor")}<h2>PCs on this key</h2></div>
    ${table(["PC / status", "Last seen", "CRATOR / operating system", "Virtual PC", "Terms acceptance", "Actions"],
      data.seats.map((seat) => [
      `
  ${esc(seat.pc_id)}
  <br>
  <span class="badge ${seat.active ? "badge-active" : "badge-inactive"}">${seat.active ? "Active" : "Inactive"}</span>
`,
      date(seat.last_seen),
      `
  ${esc(seat.last_app_version || "Unknown")}
  <br>
  ${esc(seat.last_os_name)} ${esc(seat.last_os_version)} · ${esc(seat.last_os_build)}
`,
      seat.is_vm ? `Yes · ${esc(seat.vm_vendor)}` : "No",
      seat.terms_version ? `
  ${esc(seat.institution)}
  <br>
  Terms ${esc(seat.terms_version)} · Privacy ${esc(seat.privacy_version)}
  <br>
  ${date(seat.accepted_at)}
` : "Not recorded",
      `
  <div class="actions">
    ${seat.active ? `
  <button class="danger" data-pc="${esc(seat.pc_id)}" data-seat="deactivate">Deactivate PC</button>
` : ""}
    <button data-pc="${esc(seat.pc_id)}" data-seat="allowDemo">Allow another demo</button>
  </div>
`
    ]), "No PC has activated this key yet.")}
    <div id="pager" class="pager"></div>
  </section>
  <section class="card">
    <div class="section-heading">${icon("activations")}<h2>Actions</h2></div>
    <div class="action-groups">
      <div class="actions">
        ${k.status === "active" ? '<button data-action="pause">Pause</button>' : ""}
        ${k.status === "paused" ? '<button data-action="resume">Resume</button>' : ""}
        <button data-action="reveal">Reveal key</button>
      </div>
      ${k.status !== "revoked" || !demo ? `
        <div class="danger-actions">
          <h3>Dangerous actions</h3>
          <div class="actions">
            ${k.status !== "revoked" ? '<button data-action="revoke" class="danger">Cancel licence</button><button data-action="replace" class="danger">Replace key</button>' : ""}
            ${!demo ? '<button data-action="reset" class="danger">Reset moves</button>' : ""}
          </div>
        </div>` : ""}
    </div>
  </section>
  <section class="card">
    <h2>Terms acceptances</h2>
    ${data.acceptances?.length ? table(
      ["PC", "Installation", "Institution", "Terms", "Privacy", "Accepted", "Received"],
      data.acceptances.map((row) => [esc(row.pc_id), esc(row.install), esc(row.institution),
        esc(row.terms_version), esc(row.privacy_version), date(row.accepted_at), date(row.received_at)])
    ) : "<p>Not recorded</p>"}
    ${data.acceptancesNext !== null && data.acceptancesNext !== undefined ?
      '<p class="muted">More acceptances are available in Export.</p>' : ""}
  </section>
  <section class="card">
    <h2>Recent demo batches · last 50</h2>
    ${table(["Batch", "PC", "Started", "Reserved / used", "Receipt"], data.tickets.map((ticket) => [`
  ${esc(ticket.id)}
  <br>
  <small>${esc(ticket.run_id)}</small>
`, esc(ticket.pc_id), date(ticket.created_at), `${number(ticket.granted)} / ${ticket.used == null
  ? "Awaiting completion" : number(ticket.used)}`, ticket.sealed ? `
  Completed ${date(ticket.sealed_at)}
  <br>
  <small>${esc(ticket.digest)}</small>
` : `Waiting · permission ends ${date(ticket.expires_at)}`]))}
  </section>
  <section class="card">
    <h2>PC history · latest 100</h2>
    ${table(["When", "PC", "What happened"],
      data.events.map((event) => [date(event.at), esc(event.pc_id),
        esc({ activation: "Activated", move: "Moved to another PC", deactivation: "Customer deactivated PC",
          admin_deactivation: "Owner deactivated PC" }[event.event] ?? event.event)]))}
    <p class="muted">Reset moves keeps previous events here.</p>
  </section>
  <section class="card">
    <h2>Audit trail · latest 100</h2>
    ${auditRows(data.audit)}
  </section>
`;
    pager(seatsOffset, data.seats.length, loadSeats, 100);
    const form = page.querySelector("#edit-form");
    setupFields(form, k.type);
    form.onsubmit = (event) => {
      event.preventDefault();
      run(event.submitter, async () => {
        if (!await confirmAction(confirmations.edit)) return;
        await patch(readFields(form, k.type, false));
        await refresh();
        notice("Customer details and licence settings saved.", "success");
      });
    };
    page.querySelectorAll("[data-action]").forEach((button) => button.onclick = () => run(button, async () => {
      const action = button.dataset.action;
      if (!await confirmAction(confirmations[action])) return;
      if (action === "reveal") {
        const result = await api(`keys/${id}/reveal`, {});
        showKeys(page.querySelector("#revealed"), [{ ...k, key: result.key }], settings);
        page.querySelector("#revealed").scrollIntoView({ block: "start" });
        return;
      }
      if (action === "replace") {
        const result = await api(`keys/${id}/replace`, {});
        await refresh();
        showKeys(page.querySelector("#revealed"), [result], settings);
        page.querySelector("#revealed").scrollIntoView({ block: "start" });
        return;
      }
      await patch(action === "reset" ? { resetMoves: true } : { status: { pause: "paused", resume: "active", revoke: "revoked" }[action] });
      await refresh();
      notice(action === "reset" ? "Move allowance reset. Previous history is still available." : "Licence status updated.", "success");
    }));
    page.querySelectorAll("[data-seat]").forEach((button) => button.onclick = () => run(button, async () => {
      if (!await confirmAction(confirmations[button.dataset.seat])) return;
      const path = button.dataset.seat === "deactivate" ? `keys/${id}/seats/${button.dataset.pc}/deactivate`
        : `pcs/${button.dataset.pc}/allow-demo`;
      await api(path, {});
      await refresh();
      notice(button.dataset.seat === "deactivate" ? "PC deactivated. One PC place is now free." : "This PC can activate another demo key.", "success");
    }));
    if (demo) {
      const extend = page.querySelector("#extend-form");
      extend.onsubmit = (event) => {
        event.preventDefault();
        run(event.submitter, async () => {
          const days = Number(extend.elements.extraDays.value), scans = Number(extend.elements.extraScans.value);
          if (!days && !scans) throw new Error(localErrors.extend);
          if (!await confirmAction(confirmations.extend)) return;
          const body = { demoDays: k.demo_days + days };
          if (scans) body.demoScansTotal = (k.demo_scans_total ?? settings.demoScans) + scans;
          await patch(body);
          await refresh();
          notice("Demo limits extended.", "success");
        });
      };
      const convert = page.querySelector("#convert-form");
      convert.onsubmit = (event) => {
        event.preventDefault();
        run(event.submitter, async () => {
          if (!await confirmAction(confirmations.convert)) return;
          await api(`keys/${id}/convert`,
            { seats: Number(convert.elements.seats.value),
              updatesUntil: timeValue(convert.elements.updatesUntil.value), validUntil: timeValue(convert.elements.validUntil.value) });
          await refresh();
          notice("Demo converted to a full licence. The key stays the same.", "success");
        });
      };
    }
  };
  render();
}
