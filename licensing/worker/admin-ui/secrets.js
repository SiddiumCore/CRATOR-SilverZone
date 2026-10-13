import { copy, download, esc, number, run } from "./shared.js";
let clearCurrent = () => {
};
export function clearSecrets() {
  clearCurrent();
}
export function showKeys(host, keys, settings) {
  if (!host?.isConnected) return;
  clearSecrets();
  let values = keys.map((item) => ({ ...item }));
  let offset = 0;
  const deadline = Date.now() + 6e5;
  const message = (item) => `Your CRATOR ${item.type === "demo" ? "demo" : "full licence"} key: ${item.key}
Download CRATOR from ${settings.downloadUrl} and enter the key when asked.`;
  const check = () => {
    if (Date.now() >= deadline) {
      clearCurrent();
      return false;
    }
    return true;
  };
  const render = () => {
    host.hidden = false;
    host.innerHTML = `
  <h2>${number(values.length)} ${values.length === 1 ? "key ready" : "keys ready"}</h2>
  <p class="warning">
    Full keys are shown only here and on Reveal. Copy or download them now. They will be hidden after 10 minutes.
  </p>
  <div class="actions">
    <button id="copy-all">Copy all keys</button>
    <button id="keys-csv">Download CSV</button>
    <button id="hide-keys">Hide keys now</button>
  </div>
  <div id="secret-rows">${values.slice(offset, offset + 25).map((item, i) => `
  <div class="secret-row">
    <a href="#key/${esc(item.id)}">${esc(item.id)}</a>
    <span class="secret-key">${esc(item.key)}</span>
    <details open>
      <summary>Message for WhatsApp or e-mail</summary>
      <p>${esc(message(item)).replace(/\n/g, `
  <br>
`)}</p>
    </details>
    <div class="actions">
      <button data-copy="${offset + i}">Copy key</button>
      <button data-message="${offset + i}">Copy message</button>
    </div>
  </div>
`).join("")}</div>
  <div class="pager">
    <span>${offset + 1}–${Math.min(offset + 25, values.length)} of ${number(values.length)}</span>
    <button id="secret-prev" ${offset ? "" : "disabled"} >Previous keys</button>
    <button id="secret-next" ${offset + 25 >= values.length ? "disabled" : ""} >Next keys</button>
  </div>
`;
    host.querySelector("#copy-all").onclick = (event) => run(event.currentTarget, async () => {
      if (check()) await copy(values.map((item) => item.key).join("\n"));
    });
    host.querySelector("#keys-csv").onclick = () => {
      if (check()) download("id,type,key\r\n" + values.map((item) => `${item.id},${item.type},${item.key}`).join("\r\n") + "\r\n",
        "CRATOR-new-keys.csv", "text/csv");
    };
    host.querySelector("#hide-keys").onclick = () => clearCurrent();
    host.querySelectorAll("[data-copy],[data-message]").forEach((button) => button.onclick = () => run(button, async () => {
      if (!check()) return;
      const item = values[Number(button.dataset.copy ?? button.dataset.message)];
      await copy(button.dataset.message === undefined ? item.key : message(item));
      button.textContent = "Copied";
    }));
    host.querySelector("#secret-prev").onclick = () => {
      if (check()) {
        offset -= 25;
        render();
      }
    };
    host.querySelector("#secret-next").onclick = () => {
      if (check()) {
        offset += 25;
        render();
      }
    };
  };
  const timer = setTimeout(() => clearCurrent(), 6e5);
  const visibility = () => check();
  document.addEventListener("visibilitychange", visibility);
  clearCurrent = () => {
    clearTimeout(timer);
    document.removeEventListener("visibilitychange", visibility);
    values.forEach((item) => item.key = "");
    values = [];
    host.replaceChildren();
    host.hidden = true;
    clearCurrent = () => {
    };
  };
  render();
}
