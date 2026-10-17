import { ApiError, json } from "./http";
import { amountText, findOrder, ORDER_ID, reconcileOrder, sendOrderEmail, type OrderRow } from "./shop";
import type { AdminPrincipal, Env } from "./types";
import { bad } from "./validation";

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
  if (request.method === "GET" && ["/admin/api/orders", "/admin/api/orders/export.csv"].includes(path)) {
    const exporting = path.endsWith(".csv");
    const limit = integer(url, "limit", exporting ? 500 : 100, 1000, 1);
    const offset = integer(url, "offset", 0, 1_000_000_000);
    const filter = filters(url);
    const rows = await env.DB.prepare(`SELECT orders.*,
      EXISTS(SELECT 1 FROM order_events WHERE order_id=orders.id AND kind IN ('mismatch','partial_refund')) AS needs_review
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
  const match = path.match(/^\/admin\/api\/orders\/([^/]+)(?:\/(reconcile|email))?$/);
  if (match && ORDER_ID.test(match[1]!)) {
    const id = match[1]!;
    const order = await findOrder(env, id);
    if (!order) throw new ApiError("order_not_found", 404);
    if (request.method === "POST" && match[2]) {
      await audit(env, principal, `order.${match[2]}`, id, now);
      if (match[2] === "reconcile") {
        await reconcileOrder(env, id, now, { attempts: true });
        await sendOrderEmail(env, id, now);
      } else await sendOrderEmail(env, id, now, true);
    } else if (request.method !== "GET" || match[2]) throw new ApiError("not_found", 404);
    else await audit(env, principal, "order.view", id, now);
    const events = await env.DB.prepare("SELECT * FROM order_events WHERE order_id=?1 ORDER BY id DESC LIMIT 100")
      .bind(id).all();
    return json({ order: safeOrder((await findOrder(env, id))!), events: events.results });
  }
  throw new ApiError("not_found", 404);
}
