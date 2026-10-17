import { api, date, download, esc, page, pager, run, table, title } from "./shared.js";

export async function ordersPage() {
  page.innerHTML = title("Orders", "Check payments, delivery and refunds.",
    '<button id="orders-export">Export CSV</button>') + `<section class="card">
    <form id="order-search" class="filters">
      <label>Search<input name="q" maxlength="200" placeholder="School, buyer, e-mail or order id"></label>
      <label>Status<select name="status"><option value="">All statuses</option>
        ${["created", "paid", "failed", "expired", "refunded"].map(value => `<option>${value}</option>`).join("")}
      </select></label>
      <label>E-mail<select name="emailStatus"><option value="">All delivery states</option>
        ${["pending", "sent", "failed", "off"].map(value => `<option>${value}</option>`).join("")}
      </select></label><button class="primary">Search</button>
    </form><div id="results"></div><div id="pager" class="pager"></div></section>`;
  const params = () => {
    const result = new URLSearchParams(new FormData(page.querySelector("#order-search")));
    for (const [name, value] of [...result]) if (!value) result.delete(name);
    return result;
  };
  const load = async offset => {
    const query = params(); query.set("offset", offset); query.set("limit", 50);
    const data = await api("orders?" + query);
    page.querySelector("#results").innerHTML = table(
      ["Order / school", "Buyer", "Invoice", "Amount", "Status", "Last attempt", "E-mail", "Created"],
      data.orders.map(order => [
        `<a href="#order/${esc(order.id)}">${esc(order.id)}</a><br>${esc(order.customer_school)}`,
        `${esc(order.customer_name)}<br><small>${esc(order.customer_email)}</small>`,
        [order.invoice_number, order.invoice_needed ? "Invoice needed" : "",
          order.credit_note_needed ? "Credit note needed" : "",
          order.customer_legal_name || (order.region === "international" ? order.customer_school : ""),
          order.customer_trade_name, order.customer_gstin, order.customer_address1, order.customer_address2,
          order.customer_city, order.customer_postal_code, order.state || order.country].filter(Boolean).map(esc).join("<br>"),
        esc(`${order.currency} ${order.amount}`), esc(order.status) + (order.needs_review ? " · Needs review" : ""),
        esc(order.last_attempt ?? "—"), esc(order.email_status), date(order.created_at)
      ]), "No orders match this search.");
    pager(offset, data.orders.length, load);
  };
  page.querySelector("#order-search").onsubmit = event => { event.preventDefault(); run(event.submitter, () => load(0)); };
  page.querySelector("#orders-export").onclick = event => run(event.currentTarget, async () => {
    const query = params(); query.set("limit", 500);
    const pages = [];
    let offset = "0";
    do {
      query.set("offset", offset);
      const response = await fetch("/admin/api/orders/export.csv?" + query, { cache: "no-store" });
      if (!response.ok) throw new Error("The CSV export could not be completed. Try again.");
      const csv = (await response.text()).replace(/^\uFEFF/, "");
      pages.push(pages.length ? csv.slice(csv.indexOf("\r\n") + 2) : csv);
      offset = response.headers.get("X-Next-Offset");
    } while (offset !== null);
    download("\uFEFF" + pages.join(""), "crator-orders.csv", "text/csv;charset=utf-8");
  });
  await load(0);
}

export async function orderPage(id) {
  const render = async data => {
    const order = data.order;
    const labels = { status: "Order status", last_attempt: "Last attempt", amount: "Amount", currency: "Currency",
      mode: "Payment environment",
      customer_school: "Licensed school", customer_name: "Buyer", customer_email: "E-mail", customer_phone: "Phone",
      region: "Region", state: "State / UT", country: "Country", customer_gstin: "GSTIN",
      customer_legal_name: "Legal name", customer_trade_name: "Trade name", customer_address1: "Address line 1",
      customer_address2: "Address line 2", customer_city: "City", customer_postal_code: "PIN / postal code",
      created_at: "Order created", paid_at: "Paid", refunded_at: "Refunded", accepted_at: "Agreement accepted",
      terms_version: "Terms version", privacy_version: "Privacy version", refund_version: "Refund policy version",
      cf_order_id: "Cashfree order reference", cf_payment_id: "Cashfree payment reference", payment_method: "Payment method",
      international_payment: "International payment", email_status: "E-mail delivery", email_attempts: "Delivery attempts",
      email_sent_at: "E-mail sent", email_error: "Delivery error", last_checked_at: "Last payment / refund check",
      needs_review: "Needs review", invoice_number: "Invoice number", invoice_needed: "Invoice needed",
      credit_note_needed: "Credit note needed" };
    const value = name => {
      if (name.endsWith("_at")) return date(order[name]);
      if (["international_payment", "needs_review", "invoice_needed", "credit_note_needed"].includes(name)) return order[name] == null ? "—" : order[name] ? "Yes" : "No";
      return esc(order[name] ?? "—");
    };
    page.innerHTML = title(order.id, order.customer_school, '<a class="button" href="#orders">Back to orders</a>')
      + `<section class="card"><div class="actions"><button id="order-reconcile">Reconcile payment / refund</button>
        <button id="order-email" ${order.status === "paid" ? "" : "disabled"}>Resend e-mail</button>
        <button id="order-invoice" ${order.can_issue_invoice ? "" : "disabled"}>Issue missing invoice</button>
        ${order.invoice_number ? `<a href="/admin/api/invoices/${esc(order.id)}/pdf">Download invoice PDF</a>` : ""}
        ${order.key_id ? `<a href="#key/${esc(order.key_id)}">Open licence</a>` : ""}</div>`
      + table(["Detail", "Value"], Object.entries(labels).map(([name, label]) => [esc(label), value(name)])) + "</section>"
      + '<section class="card"><h2>Event history</h2>' + table(["When", "Event", "Payment", "Detail"],
        data.events.map(event => [date(event.created_at), esc(event.kind), esc(event.cf_payment_id), esc(event.detail)]))
      + "</section>";
    for (const action of ["reconcile", "email", "invoice"]) page.querySelector("#order-" + action).onclick = event =>
      run(event.currentTarget, async () => render(await api(`orders/${id}/${action}`, {})));
  };
  await render(await api("orders/" + id));
}
