import { errors, localErrors } from "./messages.js";
export const page = document.querySelector("#page");
let actionButton;
const returnFocus = new WeakSet();
const entities = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (value) => String(value ?? "").replace(/[&<>"']/g, char => entities[char]);
export const number = (value) => Number(value ?? 0).toLocaleString("en-IN");
export const date = (value) => value == null ? "—"
  : new Date(value * 1e3).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" }) + " UTC";
export const dayInput = (value) => value == null ? "" : new Date(value * 1e3).toISOString().slice(0, 10);
export const timeValue = (value) => value ? Math.floor(Date.parse(value + "T23:59:59Z") / 1e3) : null;
export const typeLabel = (value) => value === "paid" ? "Full licence" : "Demo";
export const statusLabel = (value) => ({ active: "Active", paused: "Paused", revoked: "Cancelled" })[value] ?? value;
export function notice(text = "", tone = "error") {
  const node = document.querySelector("#notice");
  node.textContent = text;
  node.dataset.tone = tone;
  node.hidden = !text;
}
export async function api(path, body, method = body === undefined ? "GET" : "POST") {
  let response;
  try {
    response = await fetch("/admin/api/" + path,
      { method, headers: body === undefined ? {} : { "Content-Type": "application/json" }, body: body === undefined
        ? undefined : JSON.stringify(body), cache: "no-store" });
  } catch {
    throw new Error(localErrors.network);
  }
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error(localErrors.response);
  }
  if (!response.ok) {
    const message = errors[data.error] ?? "This action could not be completed. Check the details and try again.";
    const field = String(data.field ?? "").replace(/^customer\./, "").replace(/([A-Z])/g, " $1").toLowerCase();
    const input = document.getElementsByName(data.field)[0] ?? document.getElementsByName(field)[0];
    if (input) {
      input.setAttribute("aria-invalid", "true");
      input.focus();
    }
    throw new Error(message + (field ? ` Check: ${field}.` : "") + (data.error === "rate_limited"
      && data.retryAfter ? ` Retry in ${data.retryAfter} seconds.` : ""));
  }
  return data;
}
export async function run(button, action) {
  if (button?.disabled) return;
  if (button) button.disabled = true;
  actionButton = button;
  notice();
  try {
    await action();
  } catch (error) {
    notice(error.message ?? localErrors.response);
  } finally {
    if (button) {
      button.disabled = false;
      if (button.isConnected
        && (returnFocus.has(button) || document.activeElement === document.body)) button.focus({ preventScroll: true });
      returnFocus.delete(button);
    }
    if (actionButton === button) actionButton = undefined;
  }
}
export function confirmAction(sentence) {
  return new Promise((resolve) => {
    const dialog = document.querySelector("#confirmation");
    const trigger = actionButton;
    document.querySelector("#confirm-text").textContent = sentence;
    const finish = (answer) => {
      if (!answer && trigger) returnFocus.add(trigger);
      dialog.close();
      dialog.oncancel = null;
      document.querySelector("#confirm-ok").onclick = null;
      document.querySelector("#confirm-cancel").onclick = null;
      resolve(answer);
    };
    document.querySelector("#confirm-ok").onclick = () => finish(true);
    document.querySelector("#confirm-cancel").onclick = () => finish(false);
    dialog.oncancel = (event) => {
      event.preventDefault();
      finish(false);
    };
    dialog.showModal();
    document.querySelector("#confirm-cancel").focus();
  });
}
export function table(headers, rows, empty = "Nothing to show yet.") {
  if (!rows.length) return `
  <p class="muted">${esc(empty)}</p>
`;
  return `
  <div class="table-wrap">
    <table class="responsive">
      <thead>
        <tr>${headers.map((h) => `
  <th scope="col">${esc(h)}</th>
`).join("")}</tr>
      </thead>
      <tbody>${rows.map((row) => `
  <tr>${row.map((cell, i) => `
  <td data-label="${esc(headers[i])}">${cell}</td>
`).join("")}</tr>
`).join("")}</tbody>
    </table>
  </div>
`;
}
export function title(name, subtitle, action = "") {
  const current = document.querySelector("#current-page");
  if (current) {
    current.textContent = name;
    current.title = name;
  }
  document.title = `${name} · CRATOR Licence desk`;
  return `
  <div class="page-head">
    <div>
      <h1>${esc(name)}</h1>
      <p class="muted">${esc(subtitle)}</p>
    </div>
    ${action}
  </div>
`;
}
export function download(text, name, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1e3);
}
export async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    throw new Error(localErrors.copy);
  }
}
export function pager(offset, count, load, size = 50) {
  const host = document.querySelector("#pager");
  host.innerHTML = `
  <span>${number(offset + (count ? 1 : 0))}–${number(offset + count)}</span>
  <button id="previous" ${offset ? "" : "disabled"} >Previous</button>
  <button id="next" ${count < size ? "disabled" : ""} >Next</button>
`;
  host.querySelector("#previous").onclick = (event) => run(event.currentTarget, () => load(Math.max(0, offset - size)));
  host.querySelector("#next").onclick = (event) => run(event.currentTarget, () => load(offset + size));
}
