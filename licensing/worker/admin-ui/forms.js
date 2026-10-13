import { dayInput, esc, timeValue } from "./shared.js";
const input = (name, label, value = "", type = "text", attributes = "") => `
  <label>
    ${label}
    <input name="${name}" type="${type}" value="${esc(value)}" ${attributes} >
  </label>
`;
export function keyFields(key = {}, settings, creating = true) {
  const paid = key.type === "paid";
  const updates = key.updates_until ?? (creating ? Math.floor(Date.now() / 1000) + 365 * 86400 : null);
  const demoField = creating ? "demoScans" : "demoScansTotal";
  return `
    ${creating ? `
      <fieldset>
        <legend>Key type and quantity</legend>
        <div class="form-grid">
        <label>
          Type
          <select name="type">
            <option value="demo">Demo</option>
            <option value="paid" ${paid ? "selected" : ""}>Full licence</option>
          </select>
        </label>
        ${input("count", "How many keys", 1, "number", 'min="1" max="10000" required')}
        </div>
        <p class="field-hint muted">Free demos start from the app. Use a demo key here for a special case.</p>
      </fieldset>
    ` : ""}
    <fieldset>
      <legend>School and contact</legend>
      <div class="form-grid">
      ${input("name", "Customer name", key.customer_name ?? "", "text", 'maxlength="80" autocomplete="name"')}
      ${input("school", "School", key.customer_school ?? "", "text", 'maxlength="80" autocomplete="organization"')}
      ${input("email", "E-mail", key.customer_email ?? "", "email", 'maxlength="254" autocomplete="email"')}
      ${input("phone", "Phone", key.customer_phone ?? "", "tel", 'maxlength="40" autocomplete="tel"')}
      </div>
    </fieldset>
    <fieldset>
      <legend>Billing details (optional)</legend>
      <div class="form-grid">
      ${input("gstin", "GSTIN", key.customer_gstin ?? "", "text",
        'maxlength="15" autocomplete="off" spellcheck="false" pattern="[0-9]{2}[A-Za-z]{5}[0-9]{4}[A-Za-z][1-9A-Za-z][Zz][0-9A-Za-z]" title="15 characters, for example 07ABCDE1234F1Z5"')}
      ${input("billing_name", "Billing name", key.customer_billing_name ?? "", "text", 'maxlength="80" autocomplete="organization"')}
      </div>
      <label>
        Billing address
        <textarea name="billing_address" maxlength="300" rows="3">${esc(key.customer_billing_address ?? "")}</textarea>
      </label>
    </fieldset>
    <fieldset>
      <legend>Licence and limits</legend>
      <div class="form-grid">
      ${input("seats", "PCs allowed", key.seats ?? 1, "number", 'min="1" max="100000" required data-paid')}
      ${input("movesPerYear", "Moves per year", key.moves_per_year ?? settings.movesPerYear,
        "number", 'min="0" max="100000" required data-paid')}
      ${input("updatesUntil", "Updates until (UTC)", dayInput(updates), "date", "data-paid")}
      ${input("validUntil", "Licence end (UTC; empty = lifetime)", dayInput(key.valid_until), "date")}
      <div data-demo>
        ${input(demoField, "Demo scans", key.demo_scans_total ?? settings.demoScans,
          "number", `min="${key.demo_scans_used ?? 0}" max="1000000000" required`)}
        <small>
          Default ${settings.demoScans.toLocaleString("en-IN")}; virtual PCs
          ${settings.demoVmScans.toLocaleString("en-IN")} unless you set a custom limit.
        </small>
      </div>
      <div data-demo>
        ${input("demoDays", "Demo days from activation", key.demo_days ?? settings.demoDays,
          "number", 'min="1" max="3650" required')}
      </div>
      <label class="check" data-paid>
        <input name="allowOffline" type="checkbox" ${key.allow_offline === 0 ? "" : "checked"}>
        Offline allowed
      </label>
      ${creating ? `
        <label class="check" data-demo>
          <input name="defaultDemoScans" type="checkbox" checked>
          Use normal / virtual PC defaults
        </label>
      ` : ""}
      </div>
      <p class="field-hint muted">Leave the licence end empty for a lifetime licence. Demo days start at the first activation.</p>
    </fieldset>
    <fieldset>
      <legend>Notes</legend>
      <label>
        Notes
        <textarea name="notes" maxlength="2000">${esc(key.notes ?? "")}</textarea>
      </label>
    </fieldset>
  `;
}

export function setupFields(form, type) {
  const update = () => {
    const paid = (form.elements.type?.value ?? type) === "paid";
    form.querySelectorAll("[data-paid]").forEach((node) => {
      (node.matches("input") ? node.closest("label") : node).hidden = !paid;
      if (node.matches("input")) node.disabled = !paid;
      node.querySelectorAll("input").forEach((input2) => input2.disabled = !paid);
    });
    form.querySelectorAll("[data-demo]").forEach((node) => {
      node.hidden = paid;
      node.querySelectorAll("input").forEach((input2) => input2.disabled = paid);
    });
    if (form.elements.defaultDemoScans) form.elements.demoScans.disabled = paid || form.elements.defaultDemoScans.checked;
  };
  form.elements.type?.addEventListener("change", update);
  form.elements.defaultDemoScans?.addEventListener("change", update);
  update();
}
export function readFields(form, type, creating = true) {
  const data = new FormData(form), paid = (data.get("type") ?? type) === "paid";
  const customer = Object.fromEntries(["name", "school", "email", "phone", "gstin", "billing_name", "billing_address"]
    .map((name) => [name, data.get(name)]));
  customer.gstin = String(customer.gstin ?? "").replace(/\s/g, "").toUpperCase();
  const body = { customer, validUntil: timeValue(data.get("validUntil")), notes: data.get("notes") };
  if (creating) {
    body.type = data.get("type");
    body.count = Number(data.get("count"));
  }
  if (paid) Object.assign(body,
    { seats: Number(data.get("seats")), movesPerYear: Number(data.get("movesPerYear")),
      updatesUntil: timeValue(data.get("updatesUntil")), allowOffline: data.has("allowOffline") });
  else {
    body.demoDays = Number(data.get("demoDays"));
    if (!creating || !data.has("defaultDemoScans")) body[creating ? "demoScans"
      : "demoScansTotal"] = Number(data.get(creating ? "demoScans" : "demoScansTotal"));
  }
  return body;
}
