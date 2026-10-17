import { api, download, esc, page, pager, run, table, title } from "./shared.js";

export async function invoicesPage() {
  page.innerHTML = title("Invoices", "Download tax invoices and the CA's GSTR-1 working CSV.",
    '<button id="invoices-export">Export CSV</button>')
    + '<section class="card"><div id="results"></div><div id="pager" class="pager"></div></section>';
  const money = (invoice, field) => esc(invoice.currency + " " + (invoice[field] / 100).toFixed(2));
  const load = async offset => {
    const data = await api(`invoices?limit=50&offset=${offset}`);
    page.querySelector("#results").innerHTML = table(
      ["Number / PDF", "Date", "Order", "Buyer", "Kind", "Taxable", "CGST", "SGST", "IGST", "Total"],
      data.invoices.map(invoice => [
        `<a href="/admin/api/invoices/${esc(invoice.order_id)}/pdf">${esc(invoice.number)}</a>`,
        esc(new Date((invoice.issued_at + 19800) * 1000).toISOString().slice(0, 10) + " IST"),
        `<a href="#order/${esc(invoice.order_id)}">${esc(invoice.order_id)}</a>`, esc(invoice.buyer.name), esc(invoice.kind),
        ...["taxable_minor", "cgst_minor", "sgst_minor", "igst_minor", "total_minor"].map(field => money(invoice, field))
      ]), "No invoices have been issued.");
    pager(offset, data.invoices.length, load);
  };
  page.querySelector("#invoices-export").onclick = event => run(event.currentTarget, async () => {
    const pages = [];
    let offset = "0";
    do {
      const response = await fetch(`/admin/api/invoices/export.csv?limit=500&offset=${offset}`, { cache: "no-store" });
      if (!response.ok) throw new Error("The invoice CSV could not be completed. Try again.");
      const csv = (await response.text()).replace(/^\uFEFF/, "");
      pages.push(pages.length ? csv.slice(csv.indexOf("\r\n") + 2) : csv);
      offset = response.headers.get("X-Next-Offset");
    } while (offset !== null);
    download("\uFEFF" + pages.join(""), "crator-invoices.csv", "text/csv;charset=utf-8");
  });
  await load(0);
}
