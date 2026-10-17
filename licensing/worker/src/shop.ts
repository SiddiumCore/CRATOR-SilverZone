import { insertKeyStatement, makeKey } from "./admin";
import { b64url, CROCKFORD, decryptKey, displayKey, fromB64, hmacHex, sha256 } from "./crypto";
import { checkRateLimit, clientIp, findKeyById, revokeKeyStatement } from "./db";
import { ApiError, json, readJson } from "./http";
import { findInvoice, invoiceFilename, invoicePdf, invoiceResponse, issueInvoice, type InvoiceRow } from "./invoices";
import { parseShopOrder } from "./shop-validation";
import type { Env } from "./types";
import { object, string } from "./validation";

export interface OrderRow {
  id: string;
  token_hash: string;
  mode: "sandbox" | "production";
  status: "created" | "paid" | "failed" | "expired" | "refunded";
  last_attempt: "NOT_ATTEMPTED" | "PENDING" | "FAILED" | "USER_DROPPED" | "VOID" | "CANCELLED" | null;
  currency: "INR" | "USD";
  amount_minor: number;
  cf_order_id: string | null;
  cf_payment_id: string | null;
  payment_method: string | null;
  international_payment: number | null;
  customer_school: string;
  customer_name: string;
  customer_email: string;
  customer_phone: string;
  region: "india" | "international";
  state: string;
  country: string;
  customer_gstin: string;
  customer_legal_name: string;
  customer_trade_name: string;
  customer_address1: string;
  customer_address2: string;
  customer_city: string;
  customer_postal_code: string;
  terms_version: string;
  privacy_version: string;
  refund_version: string;
  accepted_at: number;
  key_id: string | null;
  email_status: "pending" | "sent" | "failed" | "off";
  email_attempts: number;
  email_sent_at: number | null;
  email_error: string | null;
  email_last_attempt_at: number | null;
  email_claim: string | null;
  email_claimed_at: number | null;
  paid_at: number | null;
  refunded_at: number | null;
  last_checked_at: number | null;
  created_at: number;
  updated_at: number;
}

export const ORDER_ID = /^CRT[0-9A-HJKMNP-TV-Z]{20}$/;
const encoder = new TextEncoder();
const webhookKeys = new Map<string, CryptoKey>();

export function requireShop(env: Env): void {
  if (env.SHOP_OPEN !== "true" || !env.CASHFREE_APP_ID?.trim() || !env.CASHFREE_SECRET_KEY?.trim()
    || !["sandbox", "production"].includes(env.CASHFREE_MODE ?? "")
    || env.CASHFREE_API_VERSION !== "2026-01-01") throw new ApiError("unavailable", 503);
}

export const amountText = (minor: number): string => (minor / 100).toFixed(2);

// Reject extra precision rather than rounding a mismatched payment into the configured price.
export function minorUnits(value: unknown): number | null {
  if ((typeof value !== "number" && typeof value !== "string") || !/^\d+(?:\.\d{1,2})?$/.test(String(value))) return null;
  const [whole, fraction = ""] = String(value).split(".");
  const result = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
  return Number.isSafeInteger(result) ? result : null;
}

export async function findOrder(env: Env, id: string): Promise<OrderRow | null> {
  return env.DB.prepare("SELECT * FROM orders WHERE id=?1").bind(id).first<OrderRow>();
}

export function eventStatement(env: Env, id: string, kind: string, detail: Record<string, unknown>, now: number,
  payment = ""): D1PreparedStatement {
  return env.DB.prepare(`INSERT OR IGNORE INTO order_events(order_id,kind,cf_payment_id,detail,created_at)
    VALUES(?1,?2,?3,?4,?5)`).bind(id, kind, payment, JSON.stringify(detail), now);
}

async function bytes(body: Request | Response, limit: number): Promise<Uint8Array> {
  if (Number(body.headers.get("Content-Length")) > limit) throw new ApiError("payload_too_large", 413);
  const reader = body.body?.getReader();
  if (!reader) return new Uint8Array();
  const chunks: Uint8Array[] = [];
  let length = 0;
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      length += chunk.value.byteLength;
      if (length > limit) { await reader.cancel(); throw new ApiError("payload_too_large", 413); }
      chunks.push(chunk.value);
    }
  } finally { reader.releaseLock(); }
  const result = new Uint8Array(length);
  let offset = 0;
  for (const chunk of chunks) { result.set(chunk, offset); offset += chunk.length; }
  return result;
}

export interface CallBudget { remaining: number }

class CashfreeFailure extends ApiError {
  constructor(public readonly upstreamStatus: number, public readonly operation: string) {
    super("payment_unavailable", 502);
  }
}

async function cashfree(env: Env, path: string, now: number, body?: Record<string, unknown>,
  idempotency?: string, budget?: CallBudget): Promise<any> {
  requireShop(env);
  if (budget) {
    if (budget.remaining <= 0) throw new ApiError("payment_unavailable", 502);
    budget.remaining--;
  }
  const operation = body ? "create" : path.endsWith("/payments") ? "payments"
    : path.endsWith("/refunds") ? "refunds" : "get";
  const sandbox = env.CASHFREE_MODE === "sandbox";
  const limits = sandbox ? { create: 30, get: 60, payments: 30, refunds: 60 }
    : { create: 200, get: 400, payments: 100, refunds: 30 };
  try {
    await checkRateLimit(env, `cashfree-${env.CASHFREE_MODE}-${operation}`, "account", limits[operation], 60, now);
    const headers: Record<string, string> = { "x-client-id": env.CASHFREE_APP_ID!,
      "x-client-secret": env.CASHFREE_SECRET_KEY!, "x-api-version": env.CASHFREE_API_VERSION!,
      "x-request-id": crypto.randomUUID(), "Content-Type": "application/json" };
    if (idempotency) headers["x-idempotency-key"] = idempotency;
    const response = await fetch(`${sandbox ? "https://sandbox.cashfree.com/pg" : "https://api.cashfree.com/pg"}${path}`, {
      method: body ? "POST" : "GET", headers, body: body ? JSON.stringify(body) : undefined,
      // Workers reject redirect "error"; "manual" returns any 3xx unfollowed, and !ok makes it a failure.
      redirect: "manual", signal: AbortSignal.timeout(15_000)
    });
    if (!response.ok) {
      console.error(`Cashfree ${operation} HTTP ${response.status}${await failureDetail(response, sandbox)}`);
      throw new CashfreeFailure(response.status, operation);
    }
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(await bytes(response, 128 * 1024)));
  } catch (error) {
    if (error instanceof CashfreeFailure) throw error;
    let detail = "";
    if (sandbox && error instanceof Error) {
      detail = error.message;
      for (const secret of [env.CASHFREE_APP_ID, env.CASHFREE_SECRET_KEY]) if (secret) detail = detail.split(secret).join("[secret]");
      detail = ` ${detail.slice(0, 300)}`;
    }
    console.error(`Cashfree ${operation} failed: ${error instanceof Error ? error.name : "unknown"}${detail}`);
    throw new CashfreeFailure(0, operation);
  }
}

// Cashfree's error code/type help diagnose a refusal; the message may echo request values, so only
// sandbox (synthetic test data) logs it. Never logs headers or the request body.
async function failureDetail(response: Response, sandbox: boolean): Promise<string> {
  try {
    const body = JSON.parse(new TextDecoder().decode(await bytes(response, 8 * 1024)));
    const clean = (value: unknown, length: number) =>
      typeof value === "string" ? value.replace(/[^\w .:,'()/-]/g, "").slice(0, length) : "";
    return ` code=${clean(body?.code, 80)} type=${clean(body?.type, 40)}`
      + (sandbox ? ` message=${clean(body?.message, 200)}` : "");
  } catch {
    await response.body?.cancel().catch(() => undefined);
    return "";
  }
}

export async function orderIdempotency(id: string): Promise<string> {
  const digest = await sha256(id);
  digest[6] = (digest[6]! & 15) | 80;
  digest[8] = (digest[8]! & 63) | 128;
  const hex = Array.from(digest.subarray(0, 16), value => value.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

export async function createOrder(request: Request, env: Env, now: number): Promise<Response> {
  requireShop(env);
  const source = object(await readJson(request));
  const rawPrice = source.region === "india" ? env.SHOP_PRICE_INR_PAISE : env.SHOP_PRICE_USD_CENTS;
  const amount = Number(rawPrice);
  if (!/^\d+$/.test(rawPrice ?? "") || !Number.isSafeInteger(amount) || amount <= 0) throw new ApiError("unavailable", 503);
  const contact = parseShopOrder(source, source.region === "india" ? amount : 0);
  await checkRateLimit(env, "shop-create-ip", clientIp(request), 10, 3600, now);
  await checkRateLimit(env, "shop-create-email", contact.email.toLowerCase(), 5, 3600, now);
  const currency = contact.region === "india" ? "INR" : "USD";
  const id = "CRT" + Array.from(crypto.getRandomValues(new Uint8Array(20)), byte => CROCKFORD[byte & 31]).join("");
  const token = b64url(crypto.getRandomValues(new Uint8Array(32)));
  const returnUrl = `${env.SHOP_SITE_ORIGIN}/buy/done/?order=${id}&t=${token}`;
  const notifyUrl = `${env.SHOP_API_ORIGIN}/v1/shop/cashfree`;
  if (!validOrigin(env.SHOP_SITE_ORIGIN, env) || !validOrigin(env.SHOP_API_ORIGIN, env)
    || returnUrl.length > 250 || notifyUrl.length > 250) throw new ApiError("unavailable", 503);
  await env.DB.prepare(`INSERT INTO orders(id,token_hash,mode,status,currency,amount_minor,customer_school,
    customer_name,customer_email,customer_phone,region,state,country,customer_gstin,customer_legal_name,
    customer_trade_name,customer_address1,customer_address2,customer_city,customer_postal_code,
    terms_version,privacy_version,refund_version,accepted_at,email_status,created_at,updated_at)
    VALUES(?1,?2,?3,'created',?4,?5,?6,?7,?8,?9,?10,?11,?12,?13,?14,?15,?16,?17,?18,?19,?20,?21,?22,?23,?24,?23,?23)`)
    .bind(id, await hmacHex(env.KEY_PEPPER, token), env.CASHFREE_MODE!, currency, amount, contact.school,
      contact.name, contact.email, contact.phone, contact.region, contact.state, contact.country, contact.gstin,
      contact.legalName, contact.tradeName, contact.address1, contact.address2, contact.city,
      contact.region === "india" ? contact.pin : contact.postalCode, contact.terms, contact.privacy, contact.refund, now,
      env.RESEND_API_KEY?.trim() ? "pending" : "off").run();
  let result;
  try {
    result = await cashfree(env, "/orders", now, { order_id: id, order_amount: Number(amountText(amount)),
      order_currency: currency, customer_details: { customer_id: "c" + id,
        ...(contact.name.length >= 3 && contact.name.length <= 100 ? { customer_name: contact.name } : {}),
        ...(contact.email.length <= 100 ? { customer_email: contact.email } : {}),
        customer_phone: contact.region === "india" ? contact.phone.slice(3) : contact.phone },
      order_meta: { return_url: returnUrl, notify_url: notifyUrl }, order_note: "CRATOR licence, one PC, for life",
      order_tags: { product: "crator-licence", region: contact.region },
      order_expiry_time: new Date((now + 2 * 86400) * 1000).toISOString() }, await orderIdempotency(id));
  } catch (error) {
    if (error instanceof CashfreeFailure && [400, 401, 403, 422].includes(error.upstreamStatus)) {
      await env.DB.batch([
        env.DB.prepare("UPDATE orders SET status='failed',updated_at=?2 WHERE id=?1 AND status='created' AND key_id IS NULL")
          .bind(id, now),
        eventStatement(env, id, "create_failed", { status: error.upstreamStatus }, now)
      ]);
    }
    throw error;
  }
  if (result?.order_id !== id || typeof result?.payment_session_id !== "string" || !result.payment_session_id
    || !["string", "number"].includes(typeof result.cf_order_id)) {
    console.error(`Cashfree create returned an unexpected body: order_id=${result?.order_id === id}`
      + ` session=${typeof result?.payment_session_id} cf_order_id=${typeof result?.cf_order_id}`);
    throw new ApiError("payment_unavailable", 502);
  }
  await env.DB.prepare("UPDATE orders SET cf_order_id=?2,updated_at=?3 WHERE id=?1")
    .bind(id, String(result.cf_order_id), now).run();
  return json({ order: id, token, sessionId: result.payment_session_id, mode: env.CASHFREE_MODE,
    amount: amountText(amount), currency });
}

function validOrigin(value: string | undefined, env: Env): boolean {
  try {
    const url = new URL(value!);
    return value === url.origin && !url.username && !url.password
      && (url.protocol === "https:" || (env.ENVIRONMENT !== "production" && url.hostname === "localhost"));
  } catch { return false; }
}

function constantEqual(left: string, right: string): boolean {
  let difference = left.length ^ right.length;
  for (let index = 0; index < 64; index++) difference |= (left.charCodeAt(index) || 0) ^ (right.charCodeAt(index) || 0);
  return difference === 0;
}

async function authenticatedOrder(request: Request, env: Env, now: number): Promise<OrderRow> {
  requireShop(env);
  await checkRateLimit(env, "shop-status-ip", clientIp(request), 120, 3600, now);
  const source = object(await readJson(request));
  const id = string(source, "order", 45);
  const token = string(source, "token", 100);
  const order = ORDER_ID.test(id) ? await findOrder(env, id) : null;
  const hash = await hmacHex(env.KEY_PEPPER, token);
  if (!order || order.mode !== env.CASHFREE_MODE || !constantEqual(hash, order.token_hash)) {
    throw new ApiError("order_not_found", 404);
  }
  await checkRateLimit(env, "shop-status-order", id, 60, 3600, now);
  return order;
}

export async function orderInvoice(request: Request, env: Env, now: number): Promise<Response> {
  const order = await authenticatedOrder(request, env, now);
  const invoice = await findInvoice(env, order.id);
  if (!invoice) throw new ApiError("invoice_not_found", 404);
  return invoiceResponse(invoice);
}

export async function orderStatus(request: Request, env: Env, now: number, ctx?: ExecutionContext): Promise<Response> {
  const { id } = await authenticatedOrder(request, env, now);
  // Claim the five-second poll interval atomically; a simultaneous webhook can still reconcile safely.
  const claimed = await env.DB.prepare(`UPDATE orders SET last_checked_at=?2 WHERE id=?1 AND status='created'
    AND (last_checked_at IS NULL OR last_checked_at<=?2-5) RETURNING id`).bind(id, now).first();
  if (claimed) {
    // The next poll and the safety net retry; log only the fact, never provider details.
    try { await reconcileOrder(env, id, now, { attempts: true }); }
    catch { console.error("Shop status reconcile failed"); }
  }
  queueEmail(env, id, now, ctx);
  return json(await statusBody(env, (await findOrder(env, id))!));
}

async function statusBody(env: Env, order: OrderRow): Promise<Record<string, unknown>> {
  const at = order.customer_email.lastIndexOf("@");
  const body: Record<string, unknown> = { status: order.status === "created" ? "pending" : order.status,
    school: order.customer_school, amount: amountText(order.amount_minor), currency: order.currency,
    email: order.email_status, paidAt: order.paid_at,
    maskedEmail: order.customer_email.slice(0, 1) + "\u2022\u2022\u2022" + order.customer_email.slice(at) };
  if (order.status === "created") {
    if (["FAILED", "VOID"].includes(order.last_attempt ?? "")) body.attempt = "failed";
    if (["USER_DROPPED", "CANCELLED"].includes(order.last_attempt ?? "")) body.attempt = "cancelled";
    if (body.attempt) body.status = "unpaid";
  }
  if (order.status === "paid" && order.key_id) {
    const key = await findKeyById(env, order.key_id);
    if (key) body.key = displayKey(await decryptKey(key.key_enc, env));
  }
  const invoice = await env.DB.prepare("SELECT number FROM invoices WHERE order_id=?1")
    .bind(order.id).first<{ number: string }>();
  if (invoice) body.invoice = { number: invoice.number };
  return body;
}

async function fulfil(env: Env, order: OrderRow, payment: any, now: number): Promise<void> {
  const made = await makeKey(env, { type: "paid", seats: 1, movesPerYear: Number(env.DEFAULT_MOVES),
    updatesUntil: now + 365 * 86400, validUntil: null, allowOffline: true, demoScans: null,
    demoDays: Number(env.DEMO_DAYS), notes: `Shop order ${order.id}`, customer: { school: order.customer_school,
      name: order.customer_name, email: order.customer_email, phone: order.customer_phone, gstin: order.customer_gstin,
      billingName: "", billingAddress: "" } }, now);
  const paymentId = String(payment.cf_payment_id);
  const international = payment.international_payment === true || payment.international_payment === 1
    || payment.international_payment?.international === true;
  const method = typeof payment.payment_group === "string" ? payment.payment_group.slice(0, 80)
    : Object.keys(payment.payment_method ?? {}).filter(name => /^[a-z_]{1,40}$/.test(name)).slice(0, 1).join("");
  // D1 batches are serialized transactions. The loser inserts nothing, then cannot claim the winner's key.
  await env.DB.batch([
    insertKeyStatement(env, made.record, undefined, order.id),
    env.DB.prepare(`UPDATE orders SET status='paid',key_id=?2,cf_payment_id=?3,payment_method=?4,
      international_payment=?5,paid_at=?6,updated_at=?6,email_status=?7
      WHERE id=?1 AND key_id IS NULL AND status<>'refunded' AND EXISTS(SELECT 1 FROM keys WHERE id=?2)`)
      .bind(order.id, made.result.id, paymentId, method, international ? 1 : 0, now,
        env.RESEND_API_KEY?.trim() ? "pending" : "off"),
    env.DB.prepare(`INSERT INTO audit(actor,action,target_id,at,changes_json)
      SELECT 'shop','order.fulfil',?1,?2,?3 WHERE changes()=1`)
      .bind(order.id, now, JSON.stringify({ order: order.id, keyId: made.result.id })),
    env.DB.prepare(`INSERT OR IGNORE INTO order_events(order_id,kind,cf_payment_id,detail,created_at)
      SELECT ?1,'fulfil',?2,'{}',?3 FROM orders WHERE id=?1 AND key_id=?4`)
      .bind(order.id, paymentId, now, made.result.id)
  ]);
  if (env.INVOICES_ON === "true") await issueInvoiceSafely(env, order.id, now);
}

// An invoice must never block or delay a licence: a failure is logged, the key flow continues, and the order stays
// "invoice needed" for the next reconcile, the e-mail or the owner's "Issue invoice".
async function issueInvoiceSafely(env: Env, id: string, now: number): Promise<void> {
  try { await issueInvoice(env, (await findOrder(env, id))!, now); }
  catch { console.error("Shop invoice issue failed"); }
}

function lastAttempt(payments: any[]): OrderRow["last_attempt"] {
  const known = payments.filter(value => value && typeof value === "object" && !Array.isArray(value)
    && ["SUCCESS", "NOT_ATTEMPTED", "PENDING", "FAILED", "USER_DROPPED", "VOID", "CANCELLED"]
      .includes(value.payment_status));
  if (known.some(value => value.payment_status === "SUCCESS")) return null;
  if (known.some(value => value.payment_status === "PENDING")) return "PENDING";
  let latest: { status: OrderRow["last_attempt"]; time: number; id: string } | undefined;
  for (const payment of known) {
    const parsed = Date.parse(typeof payment.payment_time === "string" ? payment.payment_time : "");
    const time = Number.isNaN(parsed) ? -Infinity : parsed;
    const rawId = ["string", "number"].includes(typeof payment.cf_payment_id) ? String(payment.cf_payment_id) : "";
    const id = /^\d+$/.test(rawId) ? rawId : "";
    if (!latest || time > latest.time || (time === latest.time
      && (id.length > latest.id.length || (id.length === latest.id.length && id > latest.id)))) {
      latest = { status: payment.payment_status, time, id };
    }
  }
  return latest?.status ?? "NOT_ATTEMPTED";
}

export async function reconcileOrder(env: Env, id: string, now: number,
  options: { attempts?: boolean; budget?: CallBudget } = {}): Promise<void> {
  requireShop(env);
  const { budget } = options;
  const order = await findOrder(env, id);
  if (!order || order.mode !== env.CASHFREE_MODE || order.status === "refunded") return;
  if (order.status === "paid") {
    if (env.INVOICES_ON === "true") await issueInvoiceSafely(env, order.id, now);
    await checkRefunds(env, order, now, budget); return;
  }
  let result;
  try { result = await cashfree(env, `/orders/${id}`, now, undefined, undefined, budget); }
  catch (error) {
    // An ambiguous Create Order failure may leave a local order that Cashfree never received.
    if (order.status === "created" && order.created_at < now - 30 * 60
      && error instanceof CashfreeFailure && error.operation === "get" && error.upstreamStatus === 404) {
      const [updated] = await env.DB.batch([
        env.DB.prepare(`UPDATE orders SET status='failed',last_checked_at=?2,updated_at=?2
          WHERE id=?1 AND status='created' AND key_id IS NULL AND refunded_at IS NULL`)
          .bind(id, now),
        env.DB.prepare(`INSERT OR IGNORE INTO order_events(order_id,kind,cf_payment_id,detail,created_at)
          SELECT ?1,'create_failed','','{"status":404}',?2 WHERE changes()=1`).bind(id, now)
      ]);
      if (updated!.meta.changes === 1) return;
    }
    throw error;
  }
  if (!result || result.order_id !== id || typeof result.order_status !== "string") {
    throw new ApiError("payment_unavailable", 502);
  }
  await env.DB.batch([
    env.DB.prepare("UPDATE orders SET last_checked_at=?2,updated_at=?2,cf_order_id=COALESCE(cf_order_id,?3) WHERE id=?1")
      .bind(id, now, ["string", "number"].includes(typeof result.cf_order_id) ? String(result.cf_order_id).slice(0, 80) : null),
    eventStatement(env, id, "check", { status: ["ACTIVE", "PAID", "EXPIRED", "TERMINATED", "TERMINATION_REQUESTED"]
      .includes(result.order_status) ? result.order_status : "unknown" }, now)
  ]);
  if (result.order_status === "PAID") {
    const payments = await cashfree(env, `/orders/${id}/payments`, now, undefined, undefined, budget);
    if (!Array.isArray(payments)) throw new ApiError("payment_unavailable", 502);
    const matches = result.order_currency === order.currency && minorUnits(result.order_amount) === order.amount_minor;
    const payment = matches && payments.find(value => value?.payment_status === "SUCCESS"
      && value.payment_currency === order.currency && minorUnits(value.payment_amount) === order.amount_minor
      && ["string", "number"].includes(typeof value.cf_payment_id));
    if (!payment) { await eventStatement(env, id, "mismatch", { reason: "amount_currency_or_payment" }, now).run(); return; }
    await fulfil(env, order, payment, now);
  } else if (result.order_status === "ACTIVE" && options.attempts) {
    const payments = await cashfree(env, `/orders/${id}/payments`, now, undefined, undefined, budget);
    if (!Array.isArray(payments)) throw new ApiError("payment_unavailable", 502);
    const attempt = lastAttempt(payments);
    if (attempt !== null) {
      await env.DB.prepare("UPDATE orders SET last_attempt=?1,updated_at=?2 WHERE id=?3 AND status='created'")
        .bind(attempt, now, id).run();
    }
  } else if (["EXPIRED", "TERMINATED"].includes(result.order_status)) {
    await env.DB.prepare(`UPDATE orders SET status=?2,updated_at=?3 WHERE id=?1 AND key_id IS NULL AND status<>'refunded'`)
      .bind(id, result.order_status === "EXPIRED" ? "expired" : "failed", now).run();
  }
}

export async function checkRefunds(env: Env, order: OrderRow, now: number, budget?: CallBudget): Promise<void> {
  if (order.status !== "paid" || !order.key_id || order.mode !== env.CASHFREE_MODE) return;
  const refunds = await cashfree(env, `/orders/${order.id}/refunds`, now, undefined, undefined, budget);
  if (!Array.isArray(refunds)) throw new ApiError("payment_unavailable", 502);
  // Auto-refunds for an extra successful attempt must not cancel the retained payment's licence.
  const seen = new Set<string>();
  let total = 0;
  for (const refund of refunds) {
    if (refund?.refund_status !== "SUCCESS" || refund.refund_currency !== order.currency
      || String(refund.cf_payment_id) !== order.cf_payment_id) continue;
    const refundId = String(refund.cf_refund_id ?? refund.refund_id ?? "");
    if (!refundId || seen.has(refundId)) continue;
    seen.add(refundId);
    const minor = minorUnits(refund.refund_amount);
    if (minor !== null) total += minor;
  }
  await env.DB.prepare("UPDATE orders SET last_checked_at=?2 WHERE id=?1").bind(order.id, now).run();
  if (total >= order.amount_minor) {
    await env.DB.batch([
      env.DB.prepare(`UPDATE orders SET status='refunded',refunded_at=?2,updated_at=?2 WHERE id=?1 AND status='paid'`)
        .bind(order.id, now),
      env.DB.prepare(`INSERT INTO audit(actor,action,target_id,at,changes_json)
        SELECT 'shop','order.refund',?1,?2,?3 WHERE changes()=1`)
        .bind(order.id, now, JSON.stringify({ order: order.id, keyId: order.key_id })),
      revokeKeyStatement(env, order.key_id, now),
      eventStatement(env, order.id, "refund", { amountMinor: total }, now, order.cf_payment_id ?? "")
    ]);
  } else if (total > 0) {
    await eventStatement(env, order.id, "partial_refund", { amountMinor: total }, now, String(total)).run();
  }
}

export async function cashfreeWebhook(request: Request, env: Env, now: number, ctx?: ExecutionContext): Promise<Response> {
  requireShop(env);
  const timestamp = request.headers.get("x-webhook-timestamp") ?? "";
  const signature = request.headers.get("x-webhook-signature") ?? "";
  if (!/^\d{13}$/.test(timestamp) || Math.abs(Number(timestamp) - now * 1000) > 300_000
    || !/^[A-Za-z0-9+/]{43}=$/.test(signature)) throw new ApiError("unauthorized", 401);
  const raw = await bytes(request, 64 * 1024);
  let key = webhookKeys.get(env.CASHFREE_SECRET_KEY!);
  if (!key) {
    key = await crypto.subtle.importKey("raw", encoder.encode(env.CASHFREE_SECRET_KEY!),
      { name: "HMAC", hash: "SHA-256" }, false, ["verify"]);
    webhookKeys.set(env.CASHFREE_SECRET_KEY!, key);
  }
  const prefix = encoder.encode(timestamp);
  const signed = new Uint8Array(prefix.length + raw.length);
  signed.set(prefix); signed.set(raw, prefix.length);
  if (!await crypto.subtle.verify("HMAC", key, Uint8Array.from(fromB64(signature)).buffer, signed.buffer)) {
    throw new ApiError("unauthorized", 401);
  }
  let payload: any;
  try { payload = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(raw)); }
  catch { throw new ApiError("bad_request", 400); }
  const type = payload?.type;
  const paymentEvent = ["PAYMENT_SUCCESS_WEBHOOK", "PAYMENT_FAILED_WEBHOOK", "PAYMENT_USER_DROPPED_WEBHOOK"]
    .includes(type);
  const refundEvent = ["REFUND_STATUS_WEBHOOK", "AUTO_REFUND_STATUS_WEBHOOK"].includes(type);
  if (!paymentEvent && !refundEvent && type !== "PAYMENT_CHARGES_WEBHOOK") return json({ ok: true });
  const data = payload?.data;
  const id = data?.order?.order_id ?? data?.refund?.order_id ?? data?.auto_refund?.order_id;
  if (typeof id !== "string" || !ORDER_ID.test(id)) return json({ ok: true });
  const order = await findOrder(env, id);
  if (!order || order.mode !== env.CASHFREE_MODE) return json({ ok: true });
  const rawPaymentId = data?.payment?.cf_payment_id ?? data?.refund?.cf_payment_id ?? data?.auto_refund?.cf_payment_id;
  const paymentId = ["string", "number"].includes(typeof rawPaymentId) ? String(rawPaymentId).slice(0, 80) : "";
  // Store no payload fields other than an identifier. Refund ids distinguish successive partial refunds.
  const refundId = data?.refund?.cf_refund_id ?? data?.auto_refund?.cf_refund_id;
  const delivery = refundEvent ? `${paymentId}:${String(refundId ?? "").slice(0, 80)}` : paymentId;
  await eventStatement(env, id, type, {}, now, delivery).run();
  if (paymentEvent) await reconcileOrder(env, id, now, {
    attempts: ["PAYMENT_FAILED_WEBHOOK", "PAYMENT_USER_DROPPED_WEBHOOK"].includes(type)
  });
  if (refundEvent) await checkRefunds(env, order, now);
  if (type !== "PAYMENT_CHARGES_WEBHOOK") queueEmail(env, id, now, ctx);
  return json({ ok: true });
}

function htmlEscape(value: string): string {
  const entities: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  return value.replace(/[&<>"']/g, char => entities[char]!);
}

export function licenceEmail(order: OrderRow, key: string, env: Env, invoice?: InvoiceRow | null) {
  const lines = ["Thank you for buying CRATOR.", "", key, `Licensed to ${order.customer_school}`,
    `Order: ${order.id}`, `Date: ${new Date((order.paid_at ?? order.created_at) * 1000).toISOString().slice(0, 10)}`,
    `Amount paid: ${order.currency} ${amountText(order.amount_minor)}`, "",
    ...(invoice ? [`Your tax invoice ${invoice.number} is attached as a PDF.`, ""] : []),
    'Download CRATOR from https://crator.eleway.in/download/ → open it → "Have a licence key?" → paste the key → Activate.',
    "", "One PC for life, with 1 year of updates. A 48-hour refund requires the PC to be online.",
    `Need help? ${env.MAIL_SUPPORT_URL}`];
  const support = htmlEscape(env.MAIL_SUPPORT_URL ?? "https://crator.eleway.in/contact/");
  return { from: env.MAIL_FROM, to: [order.customer_email], reply_to: env.MAIL_REPLY_TO,
    subject: "Your CRATOR licence key", text: lines.join("\n"),
    ...(invoice ? { attachments: [{ filename: invoiceFilename(invoice),
      content: btoa(String.fromCharCode(...invoicePdf(invoice))) }] } : {}),
    html: '<div style="font-family:Arial,sans-serif;line-height:1.6;color:#202020">'
      + lines.filter(Boolean).map(line => line.startsWith("Need help?")
        ? `<p>Need help? <a href="${support}">Contact CRATOR</a></p>` : `<p>${htmlEscape(line)}</p>`).join("") + "</div>" };
}

export async function sendOrderEmail(env: Env, id: string, now: number, force = false, budget?: CallBudget): Promise<void> {
  if (!env.RESEND_API_KEY?.trim()) {
    await env.DB.prepare("UPDATE orders SET email_status='off' WHERE id=?1 AND email_status<>'sent'").bind(id).run();
    return;
  }
  if (budget && budget.remaining <= 0) return;
  const claim = crypto.randomUUID();
  const order = await env.DB.prepare(`UPDATE orders SET email_claim=?2,email_claimed_at=?3,
    email_last_attempt_at=?3,email_attempts=email_attempts+1,email_status='pending'
    WHERE id=?1 AND status='paid' AND key_id IS NOT NULL
      AND (email_claim IS NULL OR email_claimed_at<=?3-600)
      AND (?4=1 OR (email_status IN ('pending','failed') AND email_attempts<5
        AND (email_last_attempt_at IS NULL OR email_last_attempt_at<=?3-900*(1 << MAX(0,email_attempts-1)))))
    RETURNING *`).bind(id, claim, now, force ? 1 : 0).first<OrderRow>();
  if (!order) return;
  let error = "mail_failed";
  try {
    const key = await findKeyById(env, order.key_id!);
    if (!key) throw new Error("key missing");
    // The invoice is a bonus to this e-mail: if it cannot be issued or rendered, the key is still sent without it
    // and the admin panel shows "invoice needed".
    let invoice: InvoiceRow | null = null;
    try {
      invoice = env.INVOICES_ON === "true" ? await issueInvoice(env, order, now) : await findInvoice(env, id);
      if (invoice) invoicePdf(invoice);
    } catch { console.error("Shop invoice for e-mail failed"); invoice = null; }
    const mail = licenceEmail(order, displayKey(await decryptKey(key.key_enc, env)), env, invoice);
    if (budget) budget.remaining--;
    const response = await fetch("https://api.resend.com/emails", { method: "POST", redirect: "manual",
      signal: AbortSignal.timeout(15_000), headers: { Authorization: `Bearer ${env.RESEND_API_KEY}`,
        "Content-Type": "application/json", "Idempotency-Key": `${id}-${order.email_attempts}` }, body: JSON.stringify(mail) });
    const ok = response.ok;
    await response.body?.cancel();
    if (!ok) { error = `mail_http_${response.status}`; throw new Error("mail failed"); }
    await env.DB.batch([
      env.DB.prepare(`UPDATE orders SET email_status='sent',email_sent_at=?3,email_error=NULL,
        email_claim=NULL,email_claimed_at=NULL,updated_at=?3 WHERE id=?1 AND email_claim=?2`).bind(id, claim, now),
      eventStatement(env, id, "email", { status: "sent", attempt: order.email_attempts }, now)
    ]);
  } catch {
    await env.DB.batch([
      env.DB.prepare(`UPDATE orders SET email_status='failed',email_error=?3,email_claim=NULL,
        email_claimed_at=NULL,updated_at=?4 WHERE id=?1 AND email_claim=?2`).bind(id, claim, error, now),
      eventStatement(env, id, "email", { status: "failed", attempt: order.email_attempts }, now)
    ]);
  }
}

export function queueEmail(env: Env, id: string, now: number, ctx?: ExecutionContext): void {
  if (ctx) ctx.waitUntil(sendOrderEmail(env, id, now));
}

export async function shopCron(env: Env, now: number): Promise<void> {
  try { requireShop(env); } catch { return; }
  const budget: CallBudget = { remaining: 2 };
  if (env.RESEND_API_KEY?.trim()) {
    const mail = await env.DB.prepare(`SELECT id FROM orders WHERE status='paid' AND mode=?1
      AND key_id IS NOT NULL AND email_status IN ('pending','failed') AND email_attempts<5
      AND (email_claim IS NULL OR email_claimed_at<=?2-600)
      AND COALESCE(email_last_attempt_at+900*(1 << MAX(0,email_attempts-1)),0)<=?2
      ORDER BY COALESCE(email_last_attempt_at+900*(1 << MAX(0,email_attempts-1)),0),created_at,id LIMIT 2`)
      .bind(env.CASHFREE_MODE!, now).all<{ id: string }>();
    for (const order of mail.results) await sendOrderEmail(env, order.id, now, false, budget);
  }
  // Reserve both calls for Get Order + possible Get Payments; never strand a PAID reconciliation.
  if (budget.remaining >= 2) {
    const pending = await env.DB.prepare(`SELECT * FROM (
      SELECT * FROM (SELECT * FROM orders WHERE status='created' AND mode=?1 AND created_at>?2
        AND (last_checked_at IS NULL OR last_checked_at<=?3)
        AND NOT EXISTS(SELECT 1 FROM order_events WHERE order_id=orders.id AND kind='mismatch')
        ORDER BY created_at DESC,id LIMIT 1)
      UNION ALL
      SELECT * FROM (SELECT * FROM orders WHERE status='created' AND mode=?1 AND created_at<=?2 AND created_at>?4
        AND (last_checked_at IS NULL OR last_checked_at<=?5)
        AND NOT EXISTS(SELECT 1 FROM order_events WHERE order_id=orders.id AND kind='mismatch')
        ORDER BY created_at DESC,id LIMIT 1)
      UNION ALL
      SELECT * FROM (SELECT * FROM orders WHERE status='created' AND mode=?1 AND created_at<=?4
        AND (last_checked_at IS NULL OR last_checked_at<=?6)
        AND NOT EXISTS(SELECT 1 FROM order_events WHERE order_id=orders.id AND kind='mismatch')
        ORDER BY created_at DESC,id LIMIT 1)
      ) ORDER BY created_at DESC,id LIMIT 1`).bind(env.CASHFREE_MODE!, now - 3600, now - 900,
      now - 6 * 3600, now - 3600, now - 6 * 3600).all<OrderRow>();
    for (const order of pending.results) {
      try {
        await reconcileOrder(env, order.id, now, { budget });
        // An upstream failure or a PAID mismatch never silently expires an order.
        if (order.created_at < now - 3 * 86400) {
          await env.DB.prepare(`UPDATE orders SET status='expired',updated_at=?2 WHERE id=?1 AND status='created'
            AND NOT EXISTS(SELECT 1 FROM order_events WHERE order_id=?1 AND kind='mismatch')`)
            .bind(order.id, now).run();
        }
      } catch { /* Retry when due. */ }
    }
  }
  if (budget.remaining < 1) return;
  const paid = await env.DB.prepare(`SELECT * FROM (
    SELECT * FROM (SELECT * FROM orders WHERE status='paid' AND mode=?1 AND paid_at>=?2 AND paid_at<=?3
      AND key_id IS NOT NULL AND last_checked_at IS NULL ORDER BY last_checked_at,id LIMIT ?5)
    UNION ALL
    SELECT * FROM (SELECT * FROM orders WHERE status='paid' AND mode=?1 AND paid_at>=?2 AND paid_at<=?3
      AND key_id IS NOT NULL AND last_checked_at<?4 ORDER BY last_checked_at,id LIMIT ?5)
    ) ORDER BY last_checked_at,id LIMIT ?5`).bind(env.CASHFREE_MODE!, now - 10 * 86400, now,
      now - 86400, budget.remaining).all<OrderRow>();
  for (const order of paid.results) {
    if (budget.remaining < 1) break;
    try { await checkRefunds(env, order, now, budget); } catch { /* Retry next run. */ }
  }
}
