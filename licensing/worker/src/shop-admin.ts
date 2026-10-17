import { ApiError, json } from "./http";
import { amountText, findOrder, ORDER_ID, reconcileOrder, sendOrderEmail, type OrderRow } from "./shop";
import type { AdminPrincipal, Env } from "./types";
import { bad } from "./validation";
import { findInvoice, invoiceMoney, invoiceResponse, issueInvoice, istDate, type InvoiceRow, type Buyer } from "./invoices";

function integer(url: URL, name: string, fallback: number, max: number, min = 0): number {
  const raw = url.searchParams.get(name);
  if (raw === null) return fallback;
  if (!/^\d{1,10}$/.test(raw) || Number(raw) < min || Number(raw) > max) bad(name);
  return Number(raw);
}

function filters(url: URL): { sql: string; values: string[] } {
  const conditions: string[] = [];
  const values: string[] = [];
  for (const [name, column, allowed] of [
    ["status", "status", ["created", "paid", "failed", "expired", "refunded"]],
    ["emailStatus", "email_status", ["pending", "sent", "failed", "off"]]
  ] as const) {
    const value = url.searchParams.get(name) ?? "";
    if (!value) continue;
    if (!(allowed as readonly string[]).includes(value)) bad(name);
    conditions.push(`${column}=?`); values.push(value);
  }
  const q = url.searchParams.get("q") ?? "";
  if (q.length > 200) bad("q");
  if (q) {
    conditions.push("(instr(lower(customer_school),lower(?)) OR instr(lower(customer_name),lower(?))"
      + " OR instr(lower(customer_email),lower(?)) OR instr(lower(id),lower(?)))");
    values.push(q, q, q, q);
  }
  return { sql: conditions.length ? `WHERE ${conditions.join(" AND ")}` : "", values };
}

function safeOrder(order: OrderRow): Record<string, unknown> {
  const { token_hash: _token, email_claim: _claim, email_claimed_at: _claimed, ...safe } = order;
  return { ...safe, amount: amountText(order.amount_minor) };
}

function audit(env: Env, principal: AdminPrincipal, action: string, target: string, now: number) {
  return env.DB.prepare("INSERT INTO audit(actor,action,target_id,at,changes_json) VALUES(?1,?2,?3,?4,'{}')")
    .bind(principal.actor, action, target, now).run();
}

const COLUMNS = ["id", "mode", "created_at", "accepted_at", "paid_at", "updated_at", "customer_school",
  "customer_name", "customer_email", "customer_phone", "region", "state", "country", "customer_gstin",
  "customer_legal_name", "customer_trade_name", "customer_address1", "customer_address2", "customer_city",
  "customer_postal_code", "currency", "amount", "cf_order_id", "cf_payment_id",
  "payment_method", "international_payment", "status", "last_attempt", "key_id", "refunded_at", "terms_version",
  "privacy_version", "refund_version", "email_status", "email_sent_at"];
const DATES = new Set(["created_at", "accepted_at", "paid_at", "updated_at", "refunded_at", "email_sent_at"]);

function csvCell(value: unknown): string {
  let text = value == null ? "" : String(value);
  if (/^[\s\u0000-\u001f]*[=+@-]/u.test(text)) text = "'" + text;
  return '"' + text.replace(/"/g, '""') + '"';
}

export async function handleShopAdmin(request: Request, env: Env, principal: AdminPrincipal, now: number): Promise<Response> {
  const url = new URL(request.url);
  const path = url.pathname;
  if (request.method === "GET" && ["/admin/api/invoices", "/admin/api/invoices/export.csv"].includes(path)) {
    const exporting = path.endsWith(".csv");
    const limit = integer(url, "limit", exporting ? 500 : 100, 1000, 1);
    const offset = integer(url, "offset", 0, 1_000_000_000);
    const rows = await env.DB.prepare("SELECT * FROM invoices ORDER BY issued_at DESC,number DESC LIMIT ?1 OFFSET ?2")
      .bind(limit + 1, offset).all<InvoiceRow>();
    const next = rows.results.length > limit ? offset + limit : null;
    const invoices = rows.results.slice(0, limit).map(invoice => ({ ...invoice,
      seller: JSON.parse(invoice.seller_json), buyer: JSON.parse(invoice.buyer_json) as Buyer }));
    await audit(env, principal, exporting ? "invoice.export" : "invoice.list", "invoices", now);
    if (!exporting) return json({ invoices, limit, offset, next });
    const columns = ["number", "date_ist", "order_id", "gstin", "legal_name", "state_code", "place_of_supply",
      "country", "kind", "currency", "sac", "rate_bp", "taxable", "cgst", "sgst", "igst", "total", "lut_arn"];
    const body = "\uFEFF" + [columns.map(csvCell).join(","), ...invoices.map(invoice => {
      const row: Record<string, unknown> = { ...invoice, date_ist: istDate(invoice.issued_at),
        gstin: invoice.buyer.gstin, legal_name: invoice.buyer.name, state_code: invoice.buyer.stateCode,
        country: invoice.buyer.country };
      for (const name of ["taxable", "cgst", "sgst", "igst", "total"] as const) {
        row[name] = invoiceMoney(invoice[`${name}_minor`], invoice.currency).split(" ")[1]!.replace(/,/g, "");
      }
      return columns.map(column => csvCell(row[column])).join(",");
    })].join("\r\n") + "\r\n";
    const headers: Record<string, string> = { "Content-Type": "text/csv; charset=utf-8", "Cache-Control": "no-store",
      "Content-Disposition": 'attachment; filename="crator-invoices.csv"' };
    if (next !== null) headers["X-Next-Offset"] = String(next);
    return new Response(body, { headers });
  }
  const pdf = path.match(/^\/admin\/api\/invoices\/([^/]+)\/pdf$/);
  if (request.method === "GET" && pdf && ORDER_ID.test(pdf[1]!)) {
    const invoice = await findInvoice(env, pdf[1]!);
    if (!invoice) throw new ApiError("invoice_not_found", 404);
    await audit(env, principal, "invoice.download", invoice.order_id, now);
    return invoiceResponse(invoice);
  }
  if (request.method === "GET" && ["/admin/api/orders", "/admin/api/orders/export.csv"].includes(path)) {
    const exporting = path.endsWith(".csv");
    const limit = integer(url, "limit", exporting ? 500 : 100, 1000, 1);
    const offset = integer(url, "offset", 0, 1_000_000_000);
    const filter = filters(url);
    const rows = await env.DB.prepare(`SELECT orders.*,
      EXISTS(SELECT 1 FROM order_events WHERE order_id=orders.id AND kind IN ('mismatch','partial_refund')) AS needs_review,
      (SELECT number FROM invoices WHERE order_id=orders.id) AS invoice_number,
      (status='paid' AND key_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM invoices WHERE order_id=orders.id)) AS invoice_needed,
      ((status='refunded' OR EXISTS(SELECT 1 FROM order_events WHERE order_id=orders.id AND kind='partial_refund'))
        AND EXISTS(SELECT 1 FROM invoices WHERE order_id=orders.id)) AS credit_note_needed
      FROM orders ${filter.sql} ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?`)
      .bind(...filter.values, limit + 1, offset).all<OrderRow>();
    const next = rows.results.length > limit ? offset + limit : null;
    const orders = rows.results.slice(0, limit).map(safeOrder);
    await audit(env, principal, exporting ? "order.export" : "order.list", "orders", now);
    if (!exporting) return json({ orders, limit, offset, next });
    const body = "\uFEFF" + [COLUMNS.map(csvCell).join(","), ...orders.map(order => COLUMNS.map(column => {
      const value = order[column];
      return csvCell(DATES.has(column) && typeof value === "number" ? new Date(value * 1000).toISOString() : value);
    }).join(","))].join("\r\n") + "\r\n";
    const headers: Record<string, string> = { "Content-Type": "text/csv; charset=utf-8", "Cache-Control": "no-store",
      "Content-Disposition": 'attachment; filename="crator-orders.csv"' };
    if (next !== null) headers["X-Next-Offset"] = String(next);
    return new Response(body, { headers });
  }
  const match = path.match(/^\/admin\/api\/orders\/([^/]+)(?:\/(reconcile|email|invoice))?$/);
  if (match && ORDER_ID.test(match[1]!)) {
    const id = match[1]!;
    const order = await findOrder(env, id);
    if (!order) throw new ApiError("order_not_found", 404);
    if (request.method === "POST" && match[2]) {
      await audit(env, principal, `order.${match[2]}`, id, now);
      if (match[2] === "reconcile") {
        await reconcileOrder(env, id, now, { attempts: true });
        await sendOrderEmail(env, id, now);
      } else if (match[2] === "invoice") {
        if (env.INVOICES_ON !== "true") throw new ApiError("invoice_unavailable", 409);
        if (!await issueInvoice(env, order, now, principal.actor)) throw new ApiError("invoice_unavailable", 409);
      } else await sendOrderEmail(env, id, now, true);
    } else if (request.method !== "GET" || match[2]) throw new ApiError("not_found", 404);
    else await audit(env, principal, "order.view", id, now);
    const events = await env.DB.prepare("SELECT * FROM order_events WHERE order_id=?1 ORDER BY id DESC LIMIT 100")
      .bind(id).all();
    const updated = (await findOrder(env, id))!;
    const invoice = await findInvoice(env, id);
    const partialRefund = !!invoice && await env.DB.prepare(
      "SELECT 1 FROM order_events WHERE order_id=?1 AND kind='partial_refund' LIMIT 1").bind(id).first();
    return json({ order: { ...safeOrder(updated), invoice_number: invoice?.number ?? null,
      invoice_needed: updated.status === "paid" && !!updated.key_id && !invoice,
      credit_note_needed: !!invoice && (updated.status === "refunded" || !!partialRefund),
      can_issue_invoice: env.INVOICES_ON === "true" && updated.status === "paid" && !!updated.key_id && !invoice
        && (updated.region === "india" || !!env.INVOICE_LUT_ARN?.trim()) }, events: events.results });
  }
  throw new ApiError("not_found", 404);
}
