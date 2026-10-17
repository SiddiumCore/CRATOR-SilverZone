import { applyD1Migrations, env, createExecutionContext, waitOnExecutionContext } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import worker from "../src/index";
import { hmacHex } from "../src/crypto";
import { enforceAdminRoute } from "../src/auth";
import { INDIA_STATES, parseShopOrder } from "../src/shop-validation";
import { eventStatement, findOrder, licenceEmail, minorUnits, orderIdempotency, reconcileOrder,
  sendOrderEmail, shopCron } from "../src/shop";
import type { Env } from "../src/types";
import { clearDatabase, demoBody, NOW } from "./helpers";
import ordersUi from "../admin-ui/orders.js?raw";
import { ERROR_MESSAGES } from "../src/http";
import panelMessages from "../admin-ui/messages.js?raw";
import { syntheticGstin } from "./shop-fixtures";

const INPUT = { school: "TEST School", name: "TEST Buyer", email: "buyer@school.test", phone: "9876543210",
  region: "india", state: "Delhi", accept: { terms: "2026-10-x", privacy: "2026-10-x", refund: "2026-10-x" } };
const ADDRESS = { address1: "123 Test Road", address2: "Test Floor", city: "Test City", pin: "110001" };
const B2B = { ...INPUT, ...ADDRESS, gstin: syntheticGstin("07"), legalName: "TEST Legal", tradeName: "TEST Trade" };
const INTERNATIONAL = { ...INPUT, region: "international", phone: "+14155550123", state: undefined, country: "US",
  address1: "123 Test Road", city: "Test City" };
// Shapes recorded in the supplied Cashfree 2026-01-01 Get Order/Get Payments/Get Refunds documentation.
const PAYMENT = { cf_payment_id: "1453002795", payment_status: "SUCCESS", payment_amount: 38000,
  payment_currency: "INR", payment_time: "2027-01-15T08:00:00+05:30", payment_group: "upi",
  payment_method: { upi: { channel: "collect", upi_id: "synthetic@test" } }, international_payment: { international: false } };
const REFUND = { cf_refund_id: "11325632", cf_payment_id: PAYMENT.cf_payment_id, refund_id: "test_refund",
  refund_amount: 38000, refund_currency: "INR", refund_status: "SUCCESS" };
let state: { status: string; amount: number; currency: string; payments: any[]; refunds: any[];
  createStatus: number; mailStatus: number; failPath: string; failStatus: number; gate?: () => Promise<void> };
let fetcher: ReturnType<typeof vi.fn>;
let calls: Array<{ url: string; method: string; headers: Headers; body: any }>;

beforeEach(async () => {
  await clearDatabase();
  state = { status: "ACTIVE", amount: 38000, currency: "INR", payments: [structuredClone(PAYMENT)], refunds: [],
    createStatus: 200, mailStatus: 200, failPath: "", failStatus: 500 };
  calls = [];
  fetcher = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ url, method: init?.method ?? "GET", headers: new Headers(init?.headers), body });
    // Workers' fetch accepts only "follow" or "manual" (it throws TypeError for "error"); a mocked fetch
    // cannot catch that, so every provider call must ask for "manual" and treat a 3xx as a failure.
    expect(init?.redirect).toBe("manual");
    if (state.failPath && url.includes(state.failPath)) return new Response('{"message":"upstream fake"}', { status: state.failStatus });
    if (url === "https://api.resend.com/emails") return Response.json({ id: "fake-email" }, { status: state.mailStatus });
    expect(url).toMatch(/^https:\/\/(sandbox|api)\.cashfree\.com\/pg\/orders/);
    if (init?.method === "POST") return Response.json({ cf_order_id: "2149460581", order_id: body.order_id,
      payment_session_id: "session_FAKE", order_status: "ACTIVE" }, { status: state.createStatus });
    if (url.endsWith("/payments")) { if (state.gate) await state.gate(); return Response.json(state.payments); }
    if (url.endsWith("/refunds")) return Response.json(state.refunds);
    return Response.json({ order_id: url.split("/").at(-1), cf_order_id: "2149460581", order_status: state.status,
      order_amount: state.amount, order_currency: state.currency });
  });
  vi.stubGlobal("fetch", fetcher);
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

async function call(path: string, body: unknown = {}, options: { env?: Env; now?: number; method?: string;
  headers?: Record<string, string>; host?: string; raw?: string; drain?: boolean } = {}) {
  const ctx = createExecutionContext();
  const method = options.method ?? "POST";
  const request = new Request(`https://${options.host ?? "api.test"}${path}`, { method,
    headers: { "Content-Type": "application/json", "X-Test-Now": String(options.now ?? NOW),
      "CF-Connecting-IP": "192.0.2.5", ...options.headers },
    body: ["GET", "OPTIONS"].includes(method) ? undefined : options.raw ?? JSON.stringify(body) });
  const response = await worker.fetch(request, options.env ?? env, ctx);
  if (options.drain !== false) await waitOnExecutionContext(ctx);
  return response;
}
const adminCall = (path: string, body: unknown = {}, method = "GET") => call("/admin/api/orders" + path, body,
  { host: "admin.test", method, headers: { "X-Dev-Admin": "owner@test.invalid" } });
const count = async (table: string, where = "") => (await env.DB.prepare(`SELECT COUNT(*) AS n FROM ${table} ${where}`).first<any>()).n;
const get = (id: string) => findOrder(env, id);
async function create(input: unknown = INPUT, overrides: Partial<Env> = {}) {
  const response = await call("/v1/shop/orders", input, { env: { ...env, ...overrides } });
  expect(response.status).toBe(200);
  return response.json<any>();
}
async function paid() {
  const order = await create(); state.status = "PAID";
  await reconcileOrder(env, order.order, NOW);
  return order;
}
function payload(id: string, type = "PAYMENT_SUCCESS_WEBHOOK") {
  return { data: { order: { order_id: id, order_amount: 1, order_currency: "USD" },
    payment: { cf_payment_id: PAYMENT.cf_payment_id, payment_status: "SUCCESS", payment_amount: 1 } }, type };
}
async function signature(raw: string, timestamp: string, secret = env.CASHFREE_SECRET_KEY!) {
  const hex = await hmacHex(secret, timestamp + raw);
  return btoa(String.fromCharCode(...hex.match(/../g)!.map(pair => parseInt(pair, 16))));
}
async function webhook(value: any, options: { secret?: string; timestamp?: string; sent?: string; env?: Env } = {}) {
  const raw = typeof value === "string" ? value : JSON.stringify(value);
  const timestamp = options.timestamp ?? String(NOW * 1000);
  return call("/v1/shop/cashfree", {}, { raw: options.sent ?? raw, env: options.env,
    headers: { "Content-Type": "text/plain", "x-webhook-timestamp": timestamp,
      "x-webhook-signature": await signature(raw, timestamp, options.secret) } });
}
function barrier() {
  let arrivals = 0;
  let release!: () => void;
  const ready = new Promise<void>(resolve => { release = resolve; });
  return async () => { if (++arrivals === 2) release(); await ready; };
}

const expectedStatus = (status = "pending", extra: Record<string, unknown> = {}) => ({ status, school: INPUT.school,
  amount: "38000.00", currency: "INR", email: "pending", paidAt: null, maskedEmail: "b\u2022\u2022\u2022@school.test", ...extra });

describe("shop validation", () => {
  it("defines 28 states, 8 UTs and GST Other Territory once", () => {
    expect(Object.keys(INDIA_STATES)).toHaveLength(37);
    for (const [name, code] of Object.entries(INDIA_STATES)) {
      expect(parseShopOrder({ ...B2B, state: name, gstin: syntheticGstin(code) }).state).toBe(name);
    }
  });
  it.each(["9876543210", "+919876543210", "09876543210"])("normalizes Indian phone %s", phone => {
    expect(parseShopOrder({ ...INPUT, phone }).phone).toBe("+919876543210");
  });
  it.each([
    [INPUT, "98765 43210", "+919876543210"], [INPUT, "+91 98765-43210", "+919876543210"],
    [INPUT, "098765 43210", "+919876543210"], [INPUT, "(98765).43210", "+919876543210"],
    [INTERNATIONAL, "+1 4155550123", "+14155550123"],
    [INTERNATIONAL, "+1 (415) 555-0123", "+14155550123"], [INTERNATIONAL, "+1.415.555.0123", "+14155550123"]
  ])("accepts and stores formatted phone %s %s", async (input, phone, normalized) => {
    const order = await create({ ...input, phone });
    expect((await get(order.order))!.customer_phone).toBe(normalized);
    expect(calls[0]!.body.customer_details.customer_phone).toBe(input.region === "india" ? "9876543210" : normalized);
  });
  it.each(["x", "/", "_", "\t", "\u00a0", "\u2013"])("rejects unapproved phone character %j in both regions", async character => {
    for (const input of [INPUT, INTERNATIONAL]) {
      const phone = input.region === "india" ? `98765${character}43210` : `+1415${character}5550123`;
      expect((await call("/v1/shop/orders", { ...input, phone })).status).toBe(400);
    }
    expect(await count("orders")).toBe(0); expect(fetcher).not.toHaveBeenCalled();
  });
  it.each([
    ["school missing", { school: undefined }], ["school short", { school: "x" }], ["school long", { school: "x".repeat(81) }],
    ["school whitespace", { school: " School" }], ["school control", { school: "School\n" }],
    ["name missing", { name: undefined }], ["name short", { name: "x" }], ["name long", { name: "x".repeat(81) }],
    ["name whitespace", { name: " Name" }], ["name control", { name: "Buyer\u0000" }],
    ["email missing", { email: undefined }], ["email invalid", { email: "bad" }], ["email long", { email: "x".repeat(255) }],
    ["email control", { email: "a\n@b.test" }], ["phone missing", { phone: undefined }],
    ["phone short", { phone: "987654321" }], ["phone first digit", { phone: "5876543210" }],
    ["phone international", { phone: "+14155550123" }], ["phone letters", { phone: "+91x9876543210" }],
    ["phone bare code", { phone: "919876543210" }], ["phone double code", { phone: "+9109876543210" }],
    ["region missing", { region: undefined }], ["region invalid", { region: "India" }],
    ["state missing", { state: undefined }], ["state invalid", { state: "not a state" }], ["state null", { state: null }],
    ["country forbidden", { country: "US" }], ["country empty forbidden", { country: "" }],
    ["gstin invalid", { gstin: "bad" }], ["gstin wrong state", { gstin: syntheticGstin("29") }],
    ["gstin null", { gstin: null }], ["legal name long", { legalName: "x".repeat(101) }],
    ["legal name control", { legalName: "bill\n" }], ["address long", { address1: "x".repeat(101) }],
    ["address control", { address1: "a\tb" }], ["accept missing", { accept: undefined }],
    ["accept null", { accept: null }], ["terms missing", { accept: { privacy: "v", refund: "v" } }],
    ["privacy missing", { accept: { terms: "v", refund: "v" } }], ["refund missing", { accept: { terms: "v", privacy: "v" } }],
    ["version empty", { accept: { ...INPUT.accept, terms: "" } }],
    ["version long", { accept: { ...INPUT.accept, privacy: "x".repeat(33) } }],
    ["version whitespace", { accept: { ...INPUT.accept, refund: " " } }],
    ["version type", { accept: { ...INPUT.accept, refund: 1 } }],
    ["accept extra", { accept: { ...INPUT.accept, other: "v" } }],
    ["request amount", { amount: 1 }], ["request currency", { currency: "USD" }], ["request price", { amount_minor: 1 }]
  ])("rejects %s before creating a row or calling Cashfree", async (_name, extra) => {
    expect((await call("/v1/shop/orders", { ...INPUT, ...extra })).status).toBe(400);
    expect(await count("orders")).toBe(0); expect(fetcher).not.toHaveBeenCalled();
  });
  it.each([
    ["country missing", { country: undefined }], ["country India", { country: "IN" }],
    ["country lowercase", { country: "us" }], ["country long", { country: "USA" }], ["country digits", { country: "12" }],
    ["state forbidden", { state: "Delhi" }], ["state empty forbidden", { state: "" }],
    ["GST forbidden", { gstin: syntheticGstin("07") }], ["India phone", { phone: "+919876543210" }],
    ["plus missing", { phone: "14155550123" }], ["phone too short", { phone: "+1234567" }],
    ["phone too long", { phone: "+1234567890123456" }], ["phone zero country", { phone: "+012345678" }],
    ["phone letters", { phone: "+1x4155550123" }]
  ])("rejects international %s", async (_name, extra) => {
    expect((await call("/v1/shop/orders", { ...INTERNATIONAL, ...extra })).status).toBe(400);
    expect(fetcher).not.toHaveBeenCalled();
  });
  it("accepts maximal invoice contact and version strings", async () => {
    const order = await create({ ...B2B, school: "s".repeat(80), name: "n".repeat(80), legalName: "b".repeat(100),
      address1: "a".repeat(100), address2: "b".repeat(100), city: "c".repeat(60),
      accept: { terms: "t".repeat(32), privacy: "p".repeat(32), refund: "r".repeat(32) } });
    expect((await get(order.order))!.customer_address1).toHaveLength(100);
  });
});

describe("order creation, CORS and availability", () => {
  it.each([[5_899_999, 200], [5_900_000, 400], [5_900_001, 400]])(
    "enforces the B2C taxable threshold using price var %i", async (price, status) => {
      const response = await call("/v1/shop/orders", INPUT, { env: { ...env, SHOP_PRICE_INR_PAISE: String(price) } });
      expect(response.status).toBe(status);
      expect(calls).toHaveLength(status === 200 ? 1 : 0);
      const order = await create({ ...INPUT, ...ADDRESS }, { SHOP_PRICE_INR_PAISE: String(price) });
      expect((await get(order.order))!.amount_minor).toBe(price);
    });
  it("keeps invoice details on the order and billing fields empty on shop keys and replacements", async () => {
    const order = await create({ ...B2B, legalName: "É".repeat(100) }); state.status = "PAID";
    const invoice = { customer_legal_name: "É".repeat(100), customer_trade_name: B2B.tradeName,
      customer_address1: ADDRESS.address1, customer_address2: ADDRESS.address2,
      customer_city: ADDRESS.city, customer_postal_code: ADDRESS.pin, customer_gstin: B2B.gstin };
    expect(await get(order.order)).toMatchObject(invoice);
    await reconcileOrder(env, order.order, NOW);
    const customer = { customer_school: INPUT.school, customer_name: INPUT.name, customer_email: INPUT.email,
      customer_phone: "+919876543210", customer_gstin: B2B.gstin, customer_billing_name: "",
      customer_billing_address: "", notes: `Shop order ${order.order}` };
    expect(await env.DB.prepare("SELECT * FROM keys").first()).toMatchObject(customer);
    const listed = (await (await adminCall("")).json<any>()).orders[0];
    const detail = (await (await adminCall(`/${order.order}`)).json<any>()).order;
    expect(listed).toMatchObject(invoice); expect(detail).toMatchObject(invoice);
    for (const field of Object.keys(invoice)) expect(ordersUi).toContain(field);
    expect(Object.keys(detail)).not.toContain("customer_billing_name");
    const replacement = await call(`/admin/api/keys/${detail.key_id}/replace`, {}, { host: "admin.test",
      headers: { "X-Dev-Admin": "owner@test.invalid" } });
    expect(replacement.status).toBe(200);
    const replacementId = (await replacement.json<any>()).id;
    expect(await env.DB.prepare("SELECT * FROM keys WHERE id=?1").bind(replacementId).first()).toMatchObject(customer);
    expect(await get(order.order)).toMatchObject({ ...invoice, key_id: replacementId });
  });
  it("issues a licence for the longest joined Indian invoice address without truncation", async () => {
    const input = { ...B2B, state: "Dadra and Nagar Haveli and Daman and Diu", gstin: syntheticGstin("26"),
      address1: "a".repeat(100), address2: "b".repeat(100), city: "c".repeat(60), legalName: "n".repeat(100) };
    const order = await create(input); state.status = "PAID"; await reconcileOrder(env, order.order, NOW);
    const expected = [input.address1, input.address2, input.city, input.pin, input.state].join("\n");
    expect(expected.length).toBeGreaterThan(300);
    expect(await get(order.order)).toMatchObject({ status: "paid", customer_legal_name: input.legalName,
      customer_address1: input.address1, customer_address2: input.address2, customer_city: input.city,
      customer_postal_code: input.pin, state: input.state });
    expect(await env.DB.prepare("SELECT customer_billing_name,customer_billing_address FROM keys").first())
      .toEqual({ customer_billing_name: "", customer_billing_address: "" });
  });
  it("stores export postal code and leaves the optional legal name available for school fallback", async () => {
    const order = await create({ ...INTERNATIONAL, postalCode: "AB12 3CD" });
    expect(await get(order.order)).toMatchObject({ customer_legal_name: "", customer_address1: INTERNATIONAL.address1,
      customer_city: INTERNATIONAL.city, customer_postal_code: "AB12 3CD", country: "US" });
    expect(ordersUi).toContain('order.customer_legal_name || (order.region === "international" ? order.customer_school : "")');
  });
  it("defines every new stable error in both message maps", () => {
    for (const name of ["unavailable", "shop_closed", "payment_unavailable", "order_not_found"]) {
      expect(ERROR_MESSAGES[name]).toEqual(expect.any(String)); expect(panelMessages).toContain(name + ":");
    }
  });
  it.each([[INPUT, "INR", "38000.00", 38000], [INTERNATIONAL, "USD", "499.00", 499]])(
    "creates the exact server-priced %s order", async (input, currency, amount, numeric) => {
      const order = await create(input);
      expect(order).toEqual({ order: expect.stringMatching(/^CRT[0-9A-HJKMNP-TV-Z]{20}$/),
        token: expect.stringMatching(/^[A-Za-z0-9_-]{43}$/), sessionId: "session_FAKE", mode: "sandbox", amount, currency });
      const cf = calls[0]!;
      expect(cf.url).toBe("https://sandbox.cashfree.com/pg/orders");
      expect(cf.headers.get("x-api-version")).toBe("2026-01-01");
      expect(cf.headers.get("x-client-id")).toBe("TEST_FAKE_APP_ID");
      expect(cf.headers.get("x-client-secret")).toBe("TEST_FAKE_SECRET_KEY");
      const idem = cf.headers.get("x-idempotency-key");
      expect(idem).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-5[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
      expect(await orderIdempotency(order.order)).toBe(idem);
      expect(cf.body).toEqual({ order_id: order.order, order_amount: numeric, order_currency: currency,
        customer_details: { customer_id: "c" + order.order, customer_name: INPUT.name, customer_email: INPUT.email,
          customer_phone: currency === "INR" ? "9876543210" : INTERNATIONAL.phone },
        order_meta: { return_url: `https://site.test/buy/done/?order=${order.order}&t=${order.token}`,
          notify_url: "https://api.test/v1/shop/cashfree" }, order_note: "CRATOR licence, one PC, for life",
        order_tags: { product: "crator-licence", region: currency === "INR" ? "india" : "international" },
        order_expiry_time: new Date((NOW + 172800) * 1000).toISOString() });
      const row = (await get(order.order))!;
      expect(row.cf_order_id).toBe("2149460581");
      expect(row.token_hash).toBe(await hmacHex(env.KEY_PEPPER, order.token));
      expect(JSON.stringify(row)).not.toContain(order.token);
      expect(row).toMatchObject({ terms_version: INPUT.accept.terms, privacy_version: INPUT.accept.privacy,
        refund_version: INPUT.accept.refund, accepted_at: NOW, status: "created" });
    });
  it.each([
    ["two-character name", "AB", INPUT.email], ["three-character name", "ABC", INPUT.email],
    ["maximal public name", "n".repeat(80), INPUT.email],
    ["100-character email", INPUT.name, "e".repeat(93) + "@a.test"],
    ["101-character email", INPUT.name, "e".repeat(94) + "@a.test"],
    ["254-character email", INPUT.name, "e".repeat(247) + "@a.test"]
  ])("sends only schema-valid optional contact fields for %s and keeps full values", async (_label, name, email) => {
    const order = await create({ ...INPUT, name, email });
    expect(calls[0]!.body.customer_details).toEqual({ customer_id: "c" + order.order,
      ...(name.length >= 3 ? { customer_name: name } : {}),
      ...(email.length <= 100 ? { customer_email: email } : {}), customer_phone: "9876543210" });
    expect((await get(order.order))!).toMatchObject({ customer_name: name, customer_email: email });
  });
  it("uses changed price vars and production provider base URL", async () => {
    const result = await create(INPUT, { CASHFREE_MODE: "production", SHOP_PRICE_INR_PAISE: "12345" });
    expect(result.amount).toBe("123.45"); expect(calls[0]!.body.order_amount).toBe(123.45);
    expect(calls[0]!.url).toBe("https://api.cashfree.com/pg/orders");
  });
  it.each(["", "0", "-1", "1.5", "NaN", "9007199254740992"])("refuses invalid price var %s", async value => {
    expect((await call("/v1/shop/orders", INPUT, { env: { ...env, SHOP_PRICE_INR_PAISE: value } })).status).toBe(503);
    expect(fetcher).not.toHaveBeenCalled();
  });
  it("guards origin and return URL configuration before creating an order", async () => {
    for (const origin of ["https://site.test/", "https://site.test/path", "https://" + "a".repeat(180) + ".test"]) {
      expect((await call("/v1/shop/orders", INPUT, { env: { ...env, SHOP_SITE_ORIGIN: origin } })).status).toBe(503);
    }
    expect(await count("orders")).toBe(0);
  });
  it.each([302, 400, 401, 403, 409, 422, 429, 500, 503])("maps Create Order HTTP %i to payment_unavailable and records definite rejection only", async status => {
    state.createStatus = status;
    const response = await call("/v1/shop/orders", INPUT);
    expect(response.status).toBe(502); expect(await response.json()).toMatchObject({ error: "payment_unavailable" });
    const definite = [400, 401, 403, 422].includes(status);
    expect(await count("keys")).toBe(0);
    expect(await count("orders", `WHERE status='${definite ? "failed" : "created"}'`)).toBe(1);
    const events = (await env.DB.prepare("SELECT kind,detail,cf_payment_id FROM order_events").all<any>()).results;
    expect(events).toEqual(definite ? [{ kind: "create_failed", detail: JSON.stringify({ status }), cf_payment_id: "" }] : []);
    calls.length = 0;
    await shopCron(env, NOW + 900);
    expect(calls).toHaveLength(definite ? 0 : 1);
    expect(await count("order_events", "WHERE kind='create_failed'")).toBe(definite ? 1 : 0);
  });
  it("maps network failure and malformed Create Order response to 502", async () => {
    fetcher.mockRejectedValueOnce(new Error("do not expose credential"));
    const response = await call("/v1/shop/orders", INPUT);
    expect(response.status).toBe(502); expect(await response.text()).not.toContain("credential");
    fetcher.mockResolvedValueOnce(Response.json({ order_id: "wrong" }));
    expect((await call("/v1/shop/orders", INPUT)).status).toBe(502);
    expect(await count("orders", "WHERE status='created'")).toBe(2);
    expect(await count("order_events", "WHERE kind='create_failed'")).toBe(0);
  });
  it.each(["/v1/shop/orders", "/v1/shop/status"])("allows shop origin and preflight only at %s", async path => {
    const allowed = await call(path, {}, { method: "OPTIONS", headers: { Origin: "https://site.test" } });
    expect(allowed.status).toBe(200); expect(allowed.headers.get("Access-Control-Allow-Origin")).toBe("https://site.test");
    expect(allowed.headers.get("Access-Control-Allow-Methods")).toBe("POST, OPTIONS");
    expect(allowed.headers.get("Access-Control-Allow-Headers")).toBe("Content-Type");
    const denied = await call(path, {}, { method: "OPTIONS", headers: { Origin: "https://evil.test" } });
    expect(denied.status).toBe(403); expect(denied.headers.has("Access-Control-Allow-Origin")).toBe(false);
    expect((await call(path, INPUT, { headers: { Origin: "https://evil.test" } })).status).toBe(403);
    expect((await call(path, INPUT, { method: "GET" })).status).toBe(404);
  });
  it("uses the shop CORS var separately and includes CORS on errors", async () => {
    const response = await call("/v1/shop/orders", {}, { env: { ...env, SHOP_SITE_ORIGIN: "https://shop.test" },
      headers: { Origin: "https://shop.test" } });
    expect(response.status).toBe(400); expect(response.headers.get("Access-Control-Allow-Origin")).toBe("https://shop.test");
    expect((await call("/v1/demo/start", {}, { method: "OPTIONS", headers: { Origin: "https://site.test" } })).status).toBe(404);
    expect((await call("/v1/shop/cashfree", {}, { method: "OPTIONS" })).status).toBe(404);
  });
  it.each([{ SHOP_OPEN: "false" }, { SHOP_OPEN: undefined }, { CASHFREE_APP_ID: "" }, { CASHFREE_SECRET_KEY: undefined }])(
    "returns unavailable for shop only when %s", async overrides => {
      for (const path of ["/v1/shop/orders", "/v1/shop/status", "/v1/shop/cashfree"]) {
        const response = await call(path, INPUT, { env: { ...env, ...overrides } });
        expect(response.status).toBe(503); expect(await response.json()).toMatchObject({ error: "unavailable" });
      }
      expect((await call("/v1/demo/start", demoBody(), { env: { ...env, ...overrides } })).status).toBe(200);
      expect(fetcher).not.toHaveBeenCalled();
    });
  it("keeps licensing working with all three optional provider secrets absent", async () => {
    const missing = { ...env, CASHFREE_APP_ID: undefined, CASHFREE_SECRET_KEY: undefined, RESEND_API_KEY: undefined };
    expect((await call("/v1/demo/start", demoBody(), { env: missing })).status).toBe(200);
  });
  it("enforces JSON and the normal body cap on browser routes", async () => {
    expect((await call("/v1/shop/orders", INPUT, { headers: { "Content-Type": "text/plain" } })).status).toBe(400);
    expect((await call("/v1/shop/orders", {}, { raw: "{" })).status).toBe(400);
    expect((await call("/v1/shop/orders", { ...INPUT, school: "a".repeat(17000) })).status).toBe(413);
  });
});

describe("shop rate limits and status", () => {
  it("limits an e-mail to five creates per hour across different IPs and case", async () => {
    for (let i = 0; i < 6; i++) {
      const response = await call("/v1/shop/orders", { ...INPUT, email: i % 2 ? "BUYER@school.test" : INPUT.email },
        { headers: { "CF-Connecting-IP": `192.0.2.${i + 1}` } });
      expect(response.status).toBe(i < 5 ? 200 : 429);
    }
    expect(await count("orders")).toBe(5);
    const counters = await env.DB.prepare("SELECT subject_hash FROM rate_limits").all<any>();
    expect(counters.results.every(row => /^[0-9a-f]{64}$/.test(row.subject_hash))).toBe(true);
  });
  it("limits an IP to ten creates per hour", async () => {
    for (let i = 0; i < 11; i++) expect((await call("/v1/shop/orders", { ...INPUT, email: `b${i}@school.test` })).status)
      .toBe(i < 10 ? 200 : 429);
  });
  it("returns 404 for absent order, wrong token and cross-mode token", async () => {
    const order = await create();
    for (const input of [{ order: "CRT" + "0".repeat(20), token: order.token }, { ...order, token: "wrong" }]) {
      const response = await call("/v1/shop/status", input);
      expect(response.status).toBe(404); expect(await response.json()).toMatchObject({ error: "order_not_found" });
    }
    expect((await call("/v1/shop/status", order, { env: { ...env, CASHFREE_MODE: "production" } })).status).toBe(404);
    expect(calls).toHaveLength(1);
  });
  it("returns the exact pending body and checks at most once every five seconds", async () => {
    const order = await create();
    const expected = { status: "pending", school: INPUT.school, amount: "38000.00", currency: "INR", email: "pending",
      paidAt: null, maskedEmail: "b•••@school.test" };
    expect(await (await call("/v1/shop/status", order)).json()).toEqual(expected);
    await call("/v1/shop/status", order, { now: NOW + 4 });
    expect(calls.filter(call => call.method === "GET")).toHaveLength(2);
    await call("/v1/shop/status", order, { now: NOW + 5 });
    expect(calls.filter(call => call.method === "GET")).toHaveLength(4);
  });
  it("returns the same recoverable key on every paid refresh and sends once", async () => {
    const order = await create(); state.status = "PAID";
    const first = await (await call("/v1/shop/status", order)).json<any>();
    const second = await (await call("/v1/shop/status", order)).json<any>();
    expect(first).toMatchObject({ status: "paid", key: expect.stringMatching(/^CRTR-/), paidAt: NOW });
    expect(second.key).toBe(first.key); expect(second.email).toBe("sent");
    expect(calls.filter(call => call.url.includes("resend"))).toHaveLength(1);
    const key = await env.DB.prepare("SELECT * FROM keys").first<any>();
    expect(key).toMatchObject({ type: "paid", origin: "admin", seats: 1, moves_per_year: 2, allow_offline: 1,
      valid_until: null, updates_until: NOW + 365 * 86400, customer_school: INPUT.school,
      customer_email: INPUT.email, customer_phone: "+919876543210" });
    expect((await get(order.order))!.international_payment).toBe(0);
    expect(await count("keys", "WHERE origin='app'")).toBe(0);
    expect((await call("/v1/demo/start", demoBody(), { env: { ...env, DEMO_STARTS_PER_DAY: "1" } })).status).toBe(200);
  });
  it.each(["get-500", "get-network", "get-malformed", "payments-500", "fulfilment-error"])(
    "returns pending after %s during a poll and fulfils on the next eligible poll", async failure => {
      const order = await create(); state.status = "PAID";
      if (failure === "get-500") state.failPath = order.order;
      if (failure === "get-network") fetcher.mockRejectedValueOnce(new Error("synthetic network failure"));
      if (failure === "get-malformed") fetcher.mockResolvedValueOnce(Response.json({ order_id: "wrong" }));
      if (failure === "payments-500") state.failPath = "/payments";
      if (failure === "fulfilment-error") await env.DB.prepare(`CREATE TRIGGER fail_poll_audit BEFORE INSERT ON audit
        WHEN NEW.action='order.fulfil' BEGIN SELECT RAISE(ABORT,'test failure'); END`).run();
      try {
        const response = await call("/v1/shop/status", order);
        expect(response.status).toBe(200);
        expect(await response.json()).toEqual({ status: "pending", school: INPUT.school, amount: "38000.00",
          currency: "INR", email: "pending", paidAt: null, maskedEmail: "b\u2022\u2022\u2022@school.test" });
        expect((await get(order.order))!).toMatchObject({ status: "created", key_id: null });
        expect(await count("keys")).toBe(0);
      } finally {
        if (failure === "fulfilment-error") await env.DB.prepare("DROP TRIGGER fail_poll_audit").run();
      }
      state.failPath = "";
      const recovered = await call("/v1/shop/status", order, { now: NOW + 5 });
      expect(recovered.status).toBe(200);
      expect(await recovered.json()).toMatchObject({ status: "paid", key: expect.stringMatching(/^CRTR-/), paidAt: NOW + 5 });
      expect(await count("keys")).toBe(1);
    });
  it("limits an order to sixty authenticated polls across IPs", async () => {
    const order = await create();
    for (let i = 0; i < 61; i++) expect((await call("/v1/shop/status", order,
      { headers: { "CF-Connecting-IP": `192.0.2.${i + 1}` } })).status).toBe(i < 60 ? 200 : 429);
  });
  it("limits an IP to 120 status requests including unknown orders", async () => {
    for (let i = 0; i < 121; i++) expect((await call("/v1/shop/status", { order: "unknown", token: "bad" })).status)
      .toBe(i < 120 ? 404 : 429);
  });
});

describe("shop payment attempts", () => {
  it.each([["USER_DROPPED", "cancelled"], ["CANCELLED", "cancelled"], ["FAILED", "failed"], ["VOID", "failed"]])(
    "maps %s to the exact unpaid/%s body while retaining a recoverable order", async (status, attempt) => {
      const order = await create(); state.payments = [{ ...PAYMENT, payment_status: status }];
      const response = await call("/v1/shop/status", order);
      expect(response.status).toBe(200); expect(await response.json()).toEqual(expectedStatus("unpaid", { attempt }));
      expect((await get(order.order))!).toMatchObject({ status: "created", last_attempt: status, updated_at: NOW });
      expect(await count("keys")).toBe(0);
    });
  it.each(["later", "equal", "older"])("clears a failed attempt for a %s-time PENDING retry", async when => {
    const order = await create(); const failed = { ...PAYMENT, payment_status: "FAILED", cf_payment_id: "99999999999999999999" };
    state.payments = [failed];
    expect(await (await call("/v1/shop/status", order)).json()).toEqual(expectedStatus("unpaid", { attempt: "failed" }));
    const paymentTime = when === "later" ? "2027-01-15T08:00:01+05:30"
      : when === "older" ? "2027-01-15T07:59:59+05:30" : PAYMENT.payment_time;
    state.payments = [{ ...PAYMENT, payment_status: "PENDING", payment_time: paymentTime,
      cf_payment_id: when === "equal" ? "100000000000000000000" : "1" }, failed];
    expect(await (await call("/v1/shop/status", order, { now: NOW + 5 })).json()).toEqual(expectedStatus());
    expect((await get(order.order))!).toMatchObject({ status: "created", last_attempt: "PENDING", updated_at: NOW + 5 });
  });
  it.each([false, true])("leaves last_attempt unchanged with SUCCESS before PAID (previous failure: %s)", async previous => {
    const order = await create();
    if (previous) await env.DB.prepare("UPDATE orders SET last_attempt='FAILED' WHERE id=?1").bind(order.order).run();
    state.payments = [{ ...PAYMENT, payment_status: "FAILED" }, { ...PAYMENT, payment_status: "PENDING" }, PAYMENT];
    expect(await (await call("/v1/shop/status", order)).json()).toEqual(previous
      ? expectedStatus("unpaid", { attempt: "failed" }) : expectedStatus());
    expect((await get(order.order))!.last_attempt).toBe(previous ? "FAILED" : null);
    expect(await count("keys")).toBe(0);
    state.status = "PAID";
    const paidBody = await (await call("/v1/shop/status", order, { now: NOW + 5 })).json<any>();
    expect(paidBody).toEqual(expectedStatus("paid", { paidAt: NOW + 5, key: expect.stringMatching(/^CRTR-/) }));
    expect(await (await call("/v1/shop/status", order, { now: NOW + 10 })).json()).toEqual({ ...paidBody, email: "sent" });
    expect(await count("keys")).toBe(1); expect(await count("order_events", "WHERE kind='fulfil'")).toBe(1);
  });
  it("fulfils an unpaid order after a later successful retry", async () => {
    const order = await create(); state.payments = [{ ...PAYMENT, payment_status: "USER_DROPPED" }];
    expect(await (await call("/v1/shop/status", order)).json()).toEqual(expectedStatus("unpaid", { attempt: "cancelled" }));
    state.status = "PAID"; state.payments.push(PAYMENT);
    const response = await call("/v1/shop/status", order, { now: NOW + 5 });
    expect(await response.json()).toEqual(expectedStatus("paid", { paidAt: NOW + 5,
      key: expect.stringMatching(/^CRTR-/) }));
    await call("/v1/shop/status", order, { now: NOW + 10 }); expect(await count("keys")).toBe(1);
  });
  it.each([false, true])("ignores unknown statuses and non-object entries (only ignored entries: %s)", async onlyIgnored => {
    const order = await create();
    state.payments = [null, false, 17, "FAILED", [], { payment_status: "FUTURE_STATUS", payment_time: "2099-01-01" }];
    if (!onlyIgnored) state.payments.unshift({ ...PAYMENT, payment_status: "VOID" });
    expect(await (await call("/v1/shop/status", order)).json()).toEqual(onlyIgnored
      ? expectedStatus() : expectedStatus("unpaid", { attempt: "failed" }));
    expect((await get(order.order))!.last_attempt).toBe(onlyIgnored ? "NOT_ATTEMPTED" : "VOID");
  });
  it.each(["NOT_ATTEMPTED", "PENDING", "empty"])("returns exact pending with no attempt field for %s", async status => {
    const order = await create(); state.payments = status === "empty" ? [] : [{ ...PAYMENT, payment_status: status }];
    expect(await (await call("/v1/shop/status", order)).json()).toEqual(expectedStatus());
    expect((await get(order.order))!.last_attempt).toBe(status === "empty" ? "NOT_ATTEMPTED" : status);
  });
  it.each([false, true])("uses initiation time including offsets, not array order (reversed: %s)", async reversed => {
    const order = await create();
    state.payments = [{ ...PAYMENT, payment_status: "FAILED", payment_time: "2027-01-15T08:00:00+05:30", cf_payment_id: "999" },
      { ...PAYMENT, payment_status: "CANCELLED", payment_time: "2027-01-15T02:31:00Z", cf_payment_id: "1" },
      { ...PAYMENT, payment_status: "VOID", payment_time: "bad", cf_payment_id: "999999999999999999999999" }];
    if (reversed) state.payments.reverse();
    expect(await (await call("/v1/shop/status", order)).json()).toEqual(expectedStatus("unpaid", { attempt: "cancelled" }));
    expect((await get(order.order))!.last_attempt).toBe("CANCELLED");
  });
  it.each([
    ["9", "10", PAYMENT.payment_time], ["9007199254740992", "9007199254740993", PAYMENT.payment_time],
    ["99999999999999999999", "100000000000000000000", "invalid"], ["88", "89", "invalid"]
  ])("breaks equal-time ties by unsigned decimal id %s < %s (%s)", async (smaller, larger, time) => {
    const order = await create();
    state.payments = [{ ...PAYMENT, payment_status: "CANCELLED", payment_time: time, cf_payment_id: larger },
      { ...PAYMENT, payment_status: "FAILED", payment_time: time, cf_payment_id: smaller }];
    expect(await (await call("/v1/shop/status", order)).json()).toEqual(expectedStatus("unpaid", { attempt: "cancelled" }));
    expect((await get(order.order))!.last_attempt).toBe("CANCELLED");
  });
  it.each([{}, null, "not an array"])("treats non-array Get Payments %j as failure while polls remain 200 pending", async body => {
    const order = await create(); const provider = fetcher.getMockImplementation()! as typeof fetch;
    fetcher.mockImplementation(async (input, init) => {
      const response = await provider(input, init);
      if (!String(input).endsWith("/payments")) return response;
      await response.body?.cancel(); return Response.json(body);
    });
    await expect(reconcileOrder(env, order.order, NOW, { attempts: true })).rejects.toThrow();
    const response = await call("/v1/shop/status", order, { now: NOW + 5 });
    expect(response.status).toBe(200); expect(await response.json()).toEqual(expectedStatus());
    expect((await get(order.order))!.last_attempt).toBeNull();
    expect(await count("keys")).toBe(0);
  });
  it("charges both Get Order and Get Payments against the call budget", async () => {
    const order = await create(); state.payments = [{ ...PAYMENT, payment_status: "FAILED" }];
    const budget = { remaining: 2 };
    await reconcileOrder(env, order.order, NOW, { attempts: true, budget }); expect(budget.remaining).toBe(0);
    expect((await get(order.order))!.last_attempt).toBe("FAILED");
    state.payments = [{ ...PAYMENT, payment_status: "CANCELLED" }]; calls.length = 0;
    await expect(reconcileOrder(env, order.order, NOW + 5, { attempts: true, budget: { remaining: 1 } })).rejects.toThrow();
    expect(calls).toHaveLength(1); expect(calls[0]!.url.endsWith("/payments")).toBe(false);
    expect((await get(order.order))!.last_attempt).toBe("FAILED");
  });
  it("shares Get Payments' D1 minute limit between owner Reconcile and customer polls", async () => {
    const order = await create(); state.payments = [];
    for (let i = 0; i < 30; i++) expect((await adminCall(`/${order.order}/reconcile`, {}, "POST")).status).toBe(200);
    const response = await call("/v1/shop/status", order, { now: NOW + 5 });
    expect(response.status).toBe(200); expect(await response.json()).toEqual(expectedStatus());
    expect(calls.filter(call => call.url.endsWith("/payments"))).toHaveLength(30);
    const counter = await env.DB.prepare("SELECT count FROM rate_limits WHERE route='cashfree-sandbox-payments'").first<any>();
    expect(counter.count).toBe(31);
    expect((await adminCall(`/${order.order}/reconcile`, {}, "POST")).status).toBe(502);
    await call("/v1/shop/status", order, { now: NOW + 60 });
    expect(calls.filter(call => call.url.endsWith("/payments"))).toHaveLength(31);
  });
  it.each(["failed", "expired", "refunded"])("preserves the exact %s body despite a stored failed attempt", async status => {
    const order = await create();
    await env.DB.prepare("UPDATE orders SET status=?2,last_attempt='FAILED' WHERE id=?1").bind(order.order, status).run();
    expect(await (await call("/v1/shop/status", order)).json()).toEqual(expectedStatus(status));
    expect(calls).toHaveLength(1);
  });
});

describe("signed webhook and reconciliation", () => {
  it.each(["mismatch", "create_failed"])("deduplicates %s once per order through the unique index", async kind => {
    const first = await create(); const second = await create();
    await Promise.all([eventStatement(env, first.order, kind, { status: 400 }, NOW).run(),
      eventStatement(env, first.order, kind, { status: 422 }, NOW + 1).run()]);
    await eventStatement(env, second.order, kind, { status: 400 }, NOW).run();
    expect(await count("order_events", `WHERE kind='${kind}'`)).toBe(2);
    await expect(env.DB.prepare(`INSERT INTO order_events(order_id,kind,detail,created_at)
      VALUES(?1,?2,'{}',?3)`).bind(first.order, kind, NOW + 2).run()).rejects.toThrow(/UNIQUE/);
  });
  it("uses real raw-body HMAC, ignores webhook amounts and fulfils from the APIs", async () => {
    const order = await create(); state.status = "PAID";
    const response = await webhook(JSON.stringify(payload(order.order), null, 2));
    expect(response.status).toBe(200); expect(response.headers.has("Access-Control-Allow-Origin")).toBe(false);
    expect((await get(order.order))!.status).toBe("paid");
    const events = await env.DB.prepare("SELECT detail FROM order_events").all<any>();
    expect(JSON.stringify(events.results)).not.toContain("payment_method");
    expect(await count("order_events", "WHERE kind='PAYMENT_SUCCESS_WEBHOOK'")).toBe(1);
  });
  it.each(["wrong-secret", "altered", "reserialized", "stale", "future", "missing-signature", "missing-timestamp"])(
    "rejects %s without touching D1", async kind => {
      const db = { prepare: vi.fn(() => { throw new Error("must not touch DB"); }) };
      const safeEnv = { ...env, DB: db } as unknown as Env;
      const raw = JSON.stringify(payload("CRT" + "0".repeat(20)), null, 2);
      const stamp = String((NOW + (kind === "stale" ? -301 : kind === "future" ? 301 : 0)) * 1000);
      let response: Response;
      if (kind.startsWith("missing")) response = await call("/v1/shop/cashfree", {}, { env: safeEnv, raw,
        headers: kind === "missing-signature" ? { "x-webhook-timestamp": stamp } : { "x-webhook-signature": await signature(raw, stamp) } });
      else response = await webhook(raw, { env: safeEnv, timestamp: stamp,
        secret: kind === "wrong-secret" ? "wrong" : undefined,
        sent: kind === "altered" ? raw.replace("USD", "INR") : kind === "reserialized" ? JSON.stringify(JSON.parse(raw)) : raw });
      expect(response.status).toBe(401); expect(db.prepare).not.toHaveBeenCalled(); expect(fetcher).not.toHaveBeenCalled();
    });
  it.each([-300, 300])("allows signed timestamp skew of %i seconds", async skew => {
    expect((await webhook(payload("CRT" + "0".repeat(20)), { timestamp: String((NOW + skew) * 1000) })).status).toBe(200);
  });
  it("caps the raw body at 64 KiB before D1", async () => {
    const response = await webhook("x".repeat(65537)); expect(response.status).toBe(413);
    expect(await count("order_events")).toBe(0);
  });
  it("acknowledges unknown order ids and unknown types without rows or provider calls", async () => {
    const order = await create(); calls.length = 0;
    expect((await webhook(payload("CRT" + "0".repeat(20)))).status).toBe(200);
    expect((await webhook(payload(order.order, "UNKNOWN_WEBHOOK"))).status).toBe(200);
    expect(await count("order_events")).toBe(0); expect(calls).toHaveLength(0);
  });
  it("never fulfils PAYMENT_CHARGES_WEBHOOK even with SUCCESS and a PAID API order", async () => {
    const order = await create(); state.status = "PAID";
    expect((await webhook(payload(order.order, "PAYMENT_CHARGES_WEBHOOK"))).status).toBe(200);
    expect(await count("keys")).toBe(0); expect(calls).toHaveLength(1);
  });
  it.each([["PAYMENT_FAILED_WEBHOOK", "FAILED", "failed"], ["PAYMENT_USER_DROPPED_WEBHOOK", "USER_DROPPED", "cancelled"]])(
    "stores the verified attempt after signed %s and returns unpaid", async (type, status, attempt) => {
      const order = await create(); state.payments = [{ ...PAYMENT, payment_status: status }];
      expect((await webhook(payload(order.order, type))).status).toBe(200);
      expect((await get(order.order))!).toMatchObject({ status: "created", last_attempt: status });
      expect(calls.filter(call => call.url.endsWith("/payments"))).toHaveLength(1);
      expect(await (await call("/v1/shop/status", order)).json()).toEqual(expectedStatus("unpaid", { attempt }));
      expect(calls.filter(call => call.url.endsWith("/payments"))).toHaveLength(1);
      expect(await count("keys")).toBe(0);
  });
  it.each(["order-amount", "order-currency", "payment-amount", "payment-currency", "no-success", "extra-precision"])(
    "records %s mismatch without issuing a key", async kind => {
      const order = await create(); state.status = "PAID";
      if (kind === "order-amount") state.amount = 1;
      if (kind === "order-currency") state.currency = "USD";
      if (kind === "payment-amount") state.payments[0].payment_amount = 1;
      if (kind === "payment-currency") state.payments[0].payment_currency = "USD";
      if (kind === "no-success") state.payments[0].payment_status = "FAILED";
      if (kind === "extra-precision") state.payments[0].payment_amount = 38000.001;
      expect((await webhook(payload(order.order))).status).toBe(200);
      expect(await count("keys")).toBe(0); expect((await get(order.order))!.status).toBe("created");
      expect(await count("order_events", "WHERE kind='mismatch'")).toBe(1);
      const result = await (await adminCall("?status=created")).json<any>(); expect(result.orders[0].needs_review).toBe(1);
    });
  it("compares decimal amounts in integer minor units", () => {
    expect(minorUnits(499)).toBe(49900); expect(minorUnits("38000.00")).toBe(3800000);
    expect(minorUnits("1.10")).toBe(110); expect(minorUnits(38000.001)).toBeNull();
  });
  it("picks a matching successful attempt from multiple payments", async () => {
    const order = await create(); state.status = "PAID";
    state.payments = [{ ...PAYMENT, payment_status: "FAILED" }, { ...PAYMENT, payment_currency: "USD" }, PAYMENT];
    await reconcileOrder(env, order.order, NOW); expect((await get(order.order))!.cf_payment_id).toBe(PAYMENT.cf_payment_id);
  });
  it("fulfils USD with the documented international-payment object", async () => {
    const order = await create(INTERNATIONAL); state.status = "PAID"; state.amount = 499; state.currency = "USD";
    state.payments = [{ ...PAYMENT, payment_amount: 499, payment_currency: "USD", payment_group: "credit_card",
      international_payment: { international: true } }];
    await reconcileOrder(env, order.order, NOW);
    expect((await get(order.order))!).toMatchObject({ status: "paid", international_payment: 1, payment_method: "credit_card" });
  });
  it.each(["duplicate-webhooks", "concurrent-webhooks", "poll-versus-webhook", "two-reconciles"])(
    "%s yields exactly one paid key, fulfil audit and e-mail", async kind => {
      const order = await create(); state.status = "PAID";
      if (kind !== "duplicate-webhooks") state.gate = barrier();
      if (kind === "two-reconciles") {
        await Promise.all([reconcileOrder(env, order.order, NOW), reconcileOrder(env, order.order, NOW)]);
        await Promise.all([sendOrderEmail(env, order.order, NOW), sendOrderEmail(env, order.order, NOW)]);
      } else if (kind === "poll-versus-webhook") {
        await Promise.all([call("/v1/shop/status", order), webhook(payload(order.order))]);
      } else if (kind === "concurrent-webhooks") await Promise.all([webhook(payload(order.order)), webhook(payload(order.order))]);
      else { await webhook(payload(order.order)); await webhook(payload(order.order)); }
      expect(await count("keys")).toBe(1); expect(await count("audit", "WHERE action='order.fulfil'")).toBe(1);
      expect(await count("order_events", "WHERE kind='fulfil'")).toBe(1);
      expect(calls.filter(call => call.url.includes("resend"))).toHaveLength(1);
      expect(await count("order_events", "WHERE kind='PAYMENT_SUCCESS_WEBHOOK'")).toBe(kind === "two-reconciles" ? 0 : 1);
    });
  it("rolls the key and paid state back when the fulfil audit fails", async () => {
    const order = await create(); state.status = "PAID";
    await env.DB.prepare(`CREATE TRIGGER fail_shop_audit BEFORE INSERT ON audit
      WHEN NEW.action='order.fulfil' BEGIN SELECT RAISE(ABORT,'test failure'); END`).run();
    try {
      await expect(reconcileOrder(env, order.order, NOW)).rejects.toThrow();
      expect(await count("keys")).toBe(0); expect((await get(order.order))!.key_id).toBeNull();
      expect((await get(order.order))!.status).toBe("created");
    } finally { await env.DB.prepare("DROP TRIGGER fail_shop_audit").run(); }
  });
  it.each([["EXPIRED", "expired"], ["TERMINATED", "failed"], ["TERMINATION_REQUESTED", "created"]])(
    "maps %s to %s", async (upstream, expected) => {
      const order = await create(); state.status = upstream; await reconcileOrder(env, order.order, NOW);
      expect((await get(order.order))!.status).toBe(expected); expect(await count("keys")).toBe(0);
    });
  it("does not regress paid state after unordered failed/expired notifications", async () => {
    const order = await paid(); state.status = "EXPIRED";
    await webhook(payload(order.order, "PAYMENT_FAILED_WEBHOOK")); expect((await get(order.order))!.status).toBe("paid");
  });
  it("returns 502 on webhook reconciliation failure so Cashfree retries, then recovers", async () => {
    const order = await create(); state.failPath = order.order;
    expect((await webhook(payload(order.order))).status).toBe(502);
    state.failPath = ""; state.status = "PAID";
    expect((await webhook(payload(order.order))).status).toBe(200);
    expect(await count("order_events", "WHERE kind='PAYMENT_SUCCESS_WEBHOOK'")).toBe(1);
    expect((await get(order.order))!.status).toBe("paid");
  });
});

describe("refund verification", () => {
  it.each(["REFUND_STATUS_WEBHOOK", "AUTO_REFUND_STATUS_WEBHOOK"])("verifies %s through Get Refunds and revokes", async type => {
    const order = await paid(); state.refunds = [REFUND];
    const response = await webhook({ type, data: { [type.startsWith("AUTO") ? "auto_refund" : "refund"]:
      { order_id: order.order, cf_payment_id: PAYMENT.cf_payment_id, cf_refund_id: REFUND.cf_refund_id } } });
    expect(response.status).toBe(200); expect((await get(order.order))!).toMatchObject({ status: "refunded", refunded_at: NOW });
    expect((await env.DB.prepare("SELECT status FROM keys").first<any>()).status).toBe("revoked");
    expect(await count("audit", "WHERE action='order.refund'")).toBe(1);
    const status = await (await call("/v1/shop/status", order)).json<any>();
    expect(status.status).toBe("refunded"); expect(status.key).toBeUndefined();
    await webhook({ type, data: { refund: { order_id: order.order } } });
    expect(await count("audit", "WHERE action='order.refund'")).toBe(1);
  });
  it("retains a partially refunded key and adds successful partials to revoke at the full amount", async () => {
    const order = await paid(); state.refunds = [{ ...REFUND, refund_amount: 19000 }];
    await reconcileOrder(env, order.order, NOW);
    expect((await get(order.order))!.status).toBe("paid");
    expect((await env.DB.prepare("SELECT status FROM keys").first<any>()).status).toBe("active");
    expect(await count("order_events", "WHERE kind='partial_refund'")).toBe(1);
    state.refunds.push({ ...REFUND, cf_refund_id: "second", refund_amount: 19000 });
    await reconcileOrder(env, order.order, NOW); expect((await get(order.order))!.status).toBe("refunded");
  });
  it("records each partial refunded total once across cron, webhook and owner reconciliation", async () => {
    const order = await paid(); await sendOrderEmail(env, order.order, NOW);
    state.refunds = [{ ...REFUND, refund_amount: 10000 }];
    await shopCron(env, NOW + 86401);
    const rows = await count("order_events");
    await shopCron(env, NOW + 86402); await shopCron(env, NOW + 86403);
    expect(await count("order_events")).toBe(rows);
    expect((await adminCall(`/${order.order}/reconcile`, {}, "POST")).status).toBe(200);
    expect(await count("order_events")).toBe(rows);
    await webhook({ type: "REFUND_STATUS_WEBHOOK", data: { refund: { order_id: order.order } } });
    expect(await count("order_events", "WHERE kind='partial_refund'")).toBe(1);
    state.refunds.push({ ...REFUND, cf_refund_id: "second", refund_amount: 5000 });
    await shopCron(env, NOW + 2 * 86400 + 2); await shopCron(env, NOW + 2 * 86400 + 3);
    const events = (await env.DB.prepare(`SELECT cf_payment_id,detail FROM order_events
      WHERE order_id=?1 AND kind='partial_refund' ORDER BY id`).bind(order.order).all<any>()).results;
    expect(events).toEqual([{ cf_payment_id: "1000000", detail: JSON.stringify({ amountMinor: 1000000 }) },
      { cf_payment_id: "1500000", detail: JSON.stringify({ amountMinor: 1500000 }) }]);
    await expect(env.DB.prepare(`INSERT INTO order_events(order_id,kind,cf_payment_id,created_at)
      VALUES(?1,'partial_refund','1500000',?2)`).bind(order.order, NOW).run()).rejects.toThrow(/UNIQUE/);
    expect((await get(order.order))!.status).toBe("paid");
  });
  it.each(["PENDING", "PENDING_APPROVAL", "CANCELLED", "ONHOLD", "REJECTED"])("does not revoke on refund %s", async status => {
    const order = await paid(); state.refunds = [{ ...REFUND, refund_status: status }];
    await reconcileOrder(env, order.order, NOW); expect((await get(order.order))!.status).toBe("paid");
  });
  it("does not count duplicate refunds, other currencies or auto-refunds of extra payment attempts", async () => {
    const order = await paid(); state.refunds = [{ ...REFUND, refund_amount: 19000 }, { ...REFUND, refund_amount: 19000 },
      { ...REFUND, cf_refund_id: "other", refund_currency: "USD" },
      { ...REFUND, cf_refund_id: "extra", cf_payment_id: "extra-payment" }];
    await reconcileOrder(env, order.order, NOW); expect((await get(order.order))!.status).toBe("paid");
  });
});

describe("licence e-mail", () => {
  it("sends friendly text/escaped HTML with the claimed attempt idempotency key", async () => {
    const order = await paid();
    await sendOrderEmail(env, order.order, NOW); await sendOrderEmail(env, order.order, NOW + 100000);
    const mail = calls.filter(call => call.url.includes("resend")); expect(mail).toHaveLength(1);
    expect(mail[0]!.headers.get("Idempotency-Key")).toBe(`${order.order}-1`);
    expect(mail[0]!.headers.get("Authorization")).toBe("Bearer re_FAKE_TEST_ONLY");
    expect(mail[0]!.body).toMatchObject({ from: env.MAIL_FROM, to: [INPUT.email], reply_to: env.MAIL_REPLY_TO,
      subject: "Your CRATOR licence key", text: expect.stringContaining("Have a licence key?") });
    for (const fragment of ["Licensed to TEST School", order.order, "INR 38000.00", "https://crator.eleway.in/download/",
      "One PC for life", "1 year of updates", "48-hour refund", "PC to be online", env.MAIL_SUPPORT_URL!]) {
      expect(mail[0]!.body.text).toContain(fragment);
    }
    const row = (await get(order.order))!; expect(row).toMatchObject({ email_status: "sent", email_attempts: 1, email_sent_at: NOW });
    const html = licenceEmail({ ...row, customer_school: '<img src=x onerror="bad"> & \'school\'' }, "key", env).html;
    expect(html).toContain("&lt;img src=x onerror=&quot;bad&quot;&gt; &amp; &#39;school&#39;");
    expect(html).not.toContain("<img"); expect(html).not.toContain("<script");
  });
  it("retries failures with backoff, counts attempts and stops after five", async () => {
    const order = await paid(); state.mailStatus = 500;
    await sendOrderEmail(env, order.order, NOW); await sendOrderEmail(env, order.order, NOW + 899);
    expect((await get(order.order))!).toMatchObject({ email_status: "failed", email_attempts: 1, email_error: "mail_http_500" });
    let time = NOW;
    for (let attempt = 1; attempt < 6; attempt++) { time += 900 * 2 ** (attempt - 1); await sendOrderEmail(env, order.order, time); }
    expect(calls.filter(call => call.url.includes("resend"))).toHaveLength(5);
    expect(calls.filter(call => call.url.includes("resend")).map(call => call.headers.get("Idempotency-Key")))
      .toEqual([1, 2, 3, 4, 5].map(attempt => `${order.order}-${attempt}`));
    expect((await get(order.order))!.email_attempts).toBe(5);
  });
  it("recovers a cached failed e-mail with a new attempt key without making a second licence", async () => {
    const provider = fetcher.getMockImplementation()! as typeof fetch;
    const cached = new Map<string, number>();
    fetcher.mockImplementation(async (input, init) => {
      const response = await provider(input, init);
      if (String(input) !== "https://api.resend.com/emails") return response;
      const key = new Headers(init?.headers).get("Idempotency-Key")!;
      if (!cached.has(key)) { cached.set(key, response.status); return response; }
      await response.body?.cancel();
      return Response.json({ id: "cached-fake-email" }, { status: cached.get(key)! });
    });
    const order = await paid(); state.mailStatus = 429; await sendOrderEmail(env, order.order, NOW);
    state.mailStatus = 200; await sendOrderEmail(env, order.order, NOW + 900);
    expect((await get(order.order))!).toMatchObject({ email_status: "sent", email_attempts: 2, email_error: null });
    expect(calls.filter(call => call.url.includes("resend")).map(call => call.headers.get("Idempotency-Key")))
      .toEqual([`${order.order}-1`, `${order.order}-2`]);
    expect(await count("keys")).toBe(1);
  });
  it("sets email off without RESEND_API_KEY while retaining the paid key", async () => {
    const noMail = { ...env, RESEND_API_KEY: undefined };
    const order = await create(INPUT, noMail); state.status = "PAID";
    await reconcileOrder(noMail, order.order, NOW); await sendOrderEmail(noMail, order.order, NOW);
    expect((await get(order.order))!).toMatchObject({ status: "paid", email_status: "off", email_attempts: 0 });
    expect(calls.filter(call => call.url.includes("resend"))).toHaveLength(0);
  });
  it("recovers an abandoned mail claim after its lease, and suppresses refunded mail", async () => {
    const order = await paid();
    await env.DB.prepare("UPDATE orders SET email_claim='abandoned',email_claimed_at=?2 WHERE id=?1").bind(order.order, NOW).run();
    await sendOrderEmail(env, order.order, NOW + 599); expect((await get(order.order))!.email_attempts).toBe(0);
    await sendOrderEmail(env, order.order, NOW + 600); expect((await get(order.order))!.email_status).toBe("sent");
    state.refunds = [REFUND]; await reconcileOrder(env, order.order, NOW + 601);
    await sendOrderEmail(env, order.order, NOW + 602, true);
    expect(calls.filter(call => call.url.includes("resend"))).toHaveLength(1);
  });
});

async function cloneCreated(source: string, number: number, createdAt = NOW) {
  const original = (await get(source))!;
  const { id: _id, ...rest } = original;
  const row = { id: "CRT" + String(number).padStart(20, "0"), ...rest, created_at: createdAt, updated_at: createdAt };
  const names = Object.keys(row);
  await env.DB.prepare(`INSERT INTO orders(${names.join(",")}) VALUES(${names.map(() => "?").join(",")})`)
    .bind(...Object.values(row)).run();
  return row.id;
}

describe("shop safety net", () => {
  it.each([[3599, 900], [3600, 3600], [21599, 3600], [21600, 21600], [86400, 21600]])(
    "uses backoff at age %i with interval %i, including just before/at the boundary", async (age, interval) => {
      const order = await create();
      await env.DB.prepare("UPDATE orders SET created_at=?2,last_checked_at=?3 WHERE id=?1")
        .bind(order.order, NOW - age, NOW - interval + 1).run();
      calls.length = 0; await shopCron(env, NOW); expect(calls).toHaveLength(0);
      await env.DB.prepare("UPDATE orders SET last_checked_at=?2 WHERE id=?1").bind(order.order, NOW - interval).run();
      await shopCron(env, NOW); expect(calls).toHaveLength(1);
      expect((await get(order.order))!.last_checked_at).toBe(NOW);
    });
  it.each([3599, 3600, 21599, 21600])("treats NULL last_checked_at as due at age %i", async age => {
    const order = await create();
    await env.DB.prepare("UPDATE orders SET created_at=?2 WHERE id=?1").bind(order.order, NOW - age).run();
    calls.length = 0; await shopCron(env, NOW); expect(calls).toHaveLength(1);
  });
  it("processes due e-mails, then created orders, then refunds across successive runs", async () => {
    const first = await paid(); const second = await paid(); state.status = "ACTIVE";
    const pending = await create();
    await env.DB.prepare("UPDATE orders SET last_checked_at=?1 WHERE status='paid'").bind(NOW - 86401).run();
    calls.length = 0; await shopCron(env, NOW);
    expect(calls.map(call => call.url)).toEqual(["https://api.resend.com/emails", "https://api.resend.com/emails"]);
    expect((await get(pending.order))!.last_checked_at).toBeNull();
    calls.length = 0; await shopCron(env, NOW + 900);
    expect(calls).toHaveLength(2);
    expect(calls[0]!.url).toBe(`https://sandbox.cashfree.com/pg/orders/${pending.order}`);
    expect(calls[1]!.url).toMatch(/\/refunds$/);
    calls.length = 0; await shopCron(env, NOW + 901);
    expect(calls).toHaveLength(1); expect(calls[0]!.url).toMatch(/\/refunds$/);
    expect((await get(first.order))!.email_status).toBe("sent");
    expect((await get(second.order))!.email_status).toBe("sent");
  });
  it("reserves two calls for created orders when a due e-mail leaves one call", async () => {
    await paid(); state.status = "ACTIVE"; const pending = await create();
    calls.length = 0; await shopCron(env, NOW);
    expect(calls.map(call => call.url)).toEqual(["https://api.resend.com/emails"]);
    expect((await get(pending.order))!.last_checked_at).toBeNull();
    calls.length = 0; await shopCron(env, NOW + 900);
    expect(calls.map(call => call.url)).toEqual([`https://sandbox.cashfree.com/pg/orders/${pending.order}`]);
  });
  it.each([[86399, 0], [86400, 0], [86401, 1]])("checks refunds only after 24 hours: elapsed %i", async (elapsed, expected) => {
    await paid(); await env.DB.prepare("UPDATE orders SET email_status='off'").run();
    calls.length = 0; await shopCron(env, NOW + elapsed);
    expect(calls).toHaveLength(expected);
    expect(calls.every(call => call.url.endsWith("/refunds"))).toBe(true);
    if (expected) {
      calls.length = 0; await shopCron(env, NOW + elapsed + 900); expect(calls).toHaveLength(0);
    }
  });
  it.each([[10 * 86400, 1], [10 * 86400 + 1, 0]])("limits refund selection to ten days: elapsed %i", async (elapsed, expected) => {
    await paid(); await env.DB.prepare("UPDATE orders SET email_status='off'").run();
    calls.length = 0; await shopCron(env, NOW + elapsed); expect(calls).toHaveLength(expected);
  });
  it("makes zero external calls when there are no due e-mails, orders or refunds", async () => {
    await shopCron(env, NOW); expect(calls).toHaveLength(0);
    const order = await paid(); await sendOrderEmail(env, order.order, NOW); state.status = "ACTIVE";
    const pending = await create();
    await env.DB.prepare("UPDATE orders SET last_checked_at=?2 WHERE id=?1").bind(pending.order, NOW).run();
    calls.length = 0; await shopCron(env, NOW + 899); expect(calls).toHaveLength(0);
  });
  it("does not let an active e-mail claim hide another due e-mail", async () => {
    const claimed = await paid(); const due = await paid();
    await env.DB.prepare("UPDATE orders SET email_claim='active',email_claimed_at=?2 WHERE id=?1")
      .bind(claimed.order, NOW).run();
    calls.length = 0; await shopCron(env, NOW);
    expect(calls).toHaveLength(1); expect((await get(due.order))!.email_status).toBe("sent");
    expect((await get(claimed.order))!.email_attempts).toBe(0);
  });
  it("never asks Get Payments for ACTIVE orders, retaining attempt state and the cron budget", async () => {
    const order = await create(); state.payments = [{ ...PAYMENT, payment_status: "USER_DROPPED" }];
    await env.DB.prepare("UPDATE orders SET last_attempt='FAILED' WHERE id=?1").bind(order.order).run();
    for (let i = 0; i < 25; i++) await cloneCreated(order.order, i);
    calls.length = 0; await shopCron(env, NOW);
    expect(calls).toHaveLength(1); expect(calls.every(call => call.method === "GET" && !call.url.endsWith("/payments"))).toBe(true);
    expect((await get(order.order))!.last_attempt).toBe("FAILED");
  });
  it("skips recorded mismatches on repeated cron runs while owner reconcile can resolve them", async () => {
    const order = await create(); state.status = "PAID"; state.amount = 1;
    await shopCron(env, NOW);
    expect(await count("order_events", "WHERE kind='mismatch'")).toBe(1);
    const rows = await count("order_events"); calls.length = 0;
    await shopCron(env, NOW + 900); await shopCron(env, NOW + 1800);
    expect(calls).toHaveLength(0); expect(await count("order_events")).toBe(rows);
    expect((await get(order.order))!.status).toBe("created");
    expect((await adminCall(`/${order.order}/reconcile`, {}, "POST")).status).toBe(200);
    expect(await count("order_events", "WHERE kind='mismatch'")).toBe(1);
    expect((await get(order.order))!.status).toBe("created");
    state.amount = 38000;
    const resolved = await adminCall(`/${order.order}/reconcile`, {}, "POST");
    expect(resolved.status).toBe(200);
    expect((await resolved.json<any>()).order).toMatchObject({ status: "paid", email_status: "sent" });
    expect(await count("keys")).toBe(1);
    expect(await count("order_events", "WHERE kind='mismatch'")).toBe(1);
  });
  it("checks the youngest due created order and expires it only after checking", async () => {
    const order = await create();
    for (let i = 0; i < 28; i++) await cloneCreated(order.order, i, NOW - 4 * 86400 + i);
    await env.DB.prepare("UPDATE orders SET created_at=?2 WHERE id=?1").bind(order.order, NOW - 4 * 86400 + 100).run();
    await shopCron(env, NOW);
    const gets = calls.filter(call => call.method === "GET"); expect(gets).toHaveLength(1);
    expect(gets[0]!.url).toContain(order.order);
    expect(await count("orders", "WHERE status='expired'")).toBe(1);
    expect(await count("orders", "WHERE status='created'")).toBe(28);
  });
  it("fulfils a closed-tab purchase in two calls and mails it on the next cron", async () => {
    const order = await create(); state.status = "PAID";
    calls.length = 0; await shopCron(env, NOW);
    expect(calls).toHaveLength(2);
    expect((await get(order.order))!).toMatchObject({ status: "paid", email_status: "pending" });
    calls.length = 0; await shopCron(env, NOW + 900);
    expect(calls.map(call => call.url)).toEqual(["https://api.resend.com/emails"]);
    expect((await get(order.order))!.email_status).toBe("sent");
  });
  it("checks recent due purchases before an old unresolved backlog", async () => {
    const order = await create(); for (let i = 0; i < 25; i++) await cloneCreated(order.order, i, NOW - 4 * 86400);
    await shopCron(env, NOW);
    expect(calls.filter(call => call.method === "GET")[0]!.url).toBe(`https://sandbox.cashfree.com/pg/orders/${order.order}`);
  });
  it("leaves old orders created after upstream failure or amount mismatch", async () => {
    const order = await create(); await env.DB.prepare("UPDATE orders SET created_at=?2 WHERE id=?1").bind(order.order, NOW - 4 * 86400).run();
    state.failPath = order.order; await shopCron(env, NOW); expect((await get(order.order))!.status).toBe("created");
    state.failPath = ""; state.status = "PAID"; state.amount = 1;
    await shopCron(env, NOW + 60); expect((await get(order.order))!.status).toBe("created");
  });
  it("fails an ambiguous Create Order orphan after 30 minutes when Get Order says 404", async () => {
    state.createStatus = 500; expect((await call("/v1/shop/orders", INPUT)).status).toBe(502);
    const order = await env.DB.prepare("SELECT * FROM orders").first<any>();
    expect(order.cf_order_id).toBeNull();
    state.failPath = order.id; state.failStatus = 404;
    await shopCron(env, NOW); expect((await get(order.id))!.status).toBe("created");
    await shopCron(env, NOW + 31 * 60); expect((await get(order.id))!.status).toBe("failed");
    const events = await count("order_events");
    await shopCron(env, NOW + 4 * 86400); expect(await count("order_events")).toBe(events);
    expect(await count("order_events", "WHERE kind='create_failed'")).toBe(1);
    expect(await count("keys")).toBe(0);
  });
  it.each(["cron", "status", "owner"])("retires Get Order 404 after 30 minutes in %s with one create_failed event", async path => {
    const order = await create(); state.failPath = order.order; state.failStatus = 404;
    const reconcile = async (now: number) => {
      if (path === "cron") { await shopCron(env, now); return; }
      const response = path === "status" ? await call("/v1/shop/status", order, { now })
        : await call(`/admin/api/orders/${order.order}/reconcile`, {}, { now, host: "admin.test",
          headers: { "X-Dev-Admin": "owner@test.invalid" } });
      expect(response.status).toBe(path === "owner" && now <= NOW + 30 * 60 ? 502 : 200);
      if (path === "status") expect(await response.json()).toEqual(expectedStatus(now > NOW + 30 * 60 ? "failed" : "pending"));
    };
    for (const age of [29, 30]) {
      await reconcile(NOW + age * 60); expect((await get(order.order))!.status).toBe("created");
      expect(await count("order_events", "WHERE kind='create_failed'")).toBe(0);
    }
    await reconcile(NOW + 31 * 60);
    expect((await get(order.order))!).toMatchObject({ status: "failed", key_id: null, last_checked_at: NOW + 31 * 60,
      updated_at: NOW + 31 * 60 });
    const events = await env.DB.prepare("SELECT kind,detail FROM order_events WHERE kind='create_failed'").all<any>();
    expect(events.results).toEqual([{ kind: "create_failed", detail: '{"status":404}' }]);
    const total = await count("order_events"); calls.length = 0;
    await shopCron(env, NOW + 46 * 60); await shopCron(env, NOW + 4 * 86400);
    expect(await count("order_events")).toBe(total); expect(calls).toHaveLength(0); expect(await count("keys")).toBe(0);
  });
  it.each(["key", "refund"])("never fails or expires a 404 order protected by a %s", async protection => {
    const order = protection === "key" ? await paid() : await create();
    await env.DB.prepare("UPDATE orders SET status='created',refunded_at=?2 WHERE id=?1")
      .bind(order.order, protection === "refund" ? NOW : null).run();
    const before = (await get(order.order))!; state.failPath = order.order; state.failStatus = 404;
    await expect(reconcileOrder(env, order.order, NOW + 31 * 60)).rejects.toThrow();
    await shopCron(env, NOW + 4 * 86400);
    expect(await get(order.order)).toEqual(before);
    expect(await count("order_events", "WHERE kind='create_failed'")).toBe(0);
  });
  it("rolls back the 404 failed state if the create_failed event cannot be recorded", async () => {
    const order = await create(); state.failPath = order.order; state.failStatus = 404;
    await env.DB.prepare(`CREATE TRIGGER fail_create_event BEFORE INSERT ON order_events
      WHEN NEW.kind='create_failed' BEGIN SELECT RAISE(ABORT,'test failure'); END`).run();
    try {
      await expect(reconcileOrder(env, order.order, NOW + 31 * 60)).rejects.toThrow();
      expect((await get(order.order))!.status).toBe("created");
      expect(await count("order_events", "WHERE kind='create_failed'")).toBe(0);
    } finally { await env.DB.prepare("DROP TRIGGER fail_create_event").run(); }
  });
  it("recovers the Cashfree order reference after an ambiguous Create Order failure", async () => {
    state.createStatus = 500; await call("/v1/shop/orders", INPUT);
    const order = await env.DB.prepare("SELECT * FROM orders").first<any>();
    expect(order.cf_order_id).toBeNull(); state.status = "PAID";
    await shopCron(env, NOW);
    expect((await get(order.id))!).toMatchObject({ cf_order_id: "2149460581", status: "paid", email_status: "pending" });
  });
  it("retries due e-mail and only checks refunds within ten days", async () => {
    const order = await paid(); state.mailStatus = 500; await sendOrderEmail(env, order.order, NOW);
    state.mailStatus = 200; await shopCron(env, NOW + 900);
    expect((await get(order.order))!.email_status).toBe("sent");
    calls.length = 0;
    await shopCron(env, NOW + 11 * 86400); expect(calls.filter(call => call.url.endsWith("/refunds"))).toHaveLength(0);
  });
  it("checks at most two due paid refunds per run", async () => {
    const order = await create();
    for (let i = 0; i < 27; i++) await cloneCreated(order.order, i);
    await env.DB.prepare("UPDATE orders SET status='paid',paid_at=?1,email_status='off'").bind(NOW).run();
    // A real paid row always has a key. Reuse separate synthetic keys to exercise the refund selection bound.
    for (const row of (await env.DB.prepare("SELECT id FROM orders").all<any>()).results) {
      const response = await call("/admin/api/keys", { type: "paid" }, { host: "admin.test", headers: { "X-Dev-Admin": "owner@test.invalid" } });
      const key = (await response.json<any>()).keys[0];
      await env.DB.prepare("UPDATE orders SET key_id=?2,cf_payment_id=?3 WHERE id=?1").bind(row.id, key.id, PAYMENT.cf_payment_id).run();
    }
    calls.length = 0; await shopCron(env, NOW);
    expect(calls).toHaveLength(2); expect(calls.every(call => call.url.endsWith("/refunds"))).toBe(true);
  });
  it("caps total provider work and respects sandbox account rate limits across runs", async () => {
    const order = await create(); for (let i = 0; i < 25; i++) await cloneCreated(order.order, i);
    state.status = "PAID";
    await shopCron({ ...env, RESEND_API_KEY: undefined }, NOW);
    const provider = calls.filter(call => call.method === "GET"); expect(provider).toHaveLength(2);
    expect(calls.filter(call => call.url.endsWith("/payments")).length).toBeLessThanOrEqual(30);
    await shopCron({ ...env, RESEND_API_KEY: undefined }, NOW);
    expect(calls.filter(call => call.url.endsWith("/payments")).length).toBeLessThanOrEqual(30);
  });
  it("shares the cron's two-call budget between Cashfree and Resend", async () => {
    const order = await create(); for (let i = 0; i < 25; i++) await cloneCreated(order.order, i);
    state.status = "PAID"; calls.length = 0;
    await shopCron(env, NOW);
    expect(calls).toHaveLength(2);
    calls.length = 0;
    await shopCron(env, NOW + 900);
    expect(calls.length).toBeLessThanOrEqual(2);
  });
  it("keeps the daily cleanup unchanged and routes the new cron separately", async () => {
    const order = await create();
    await env.DB.prepare("INSERT INTO rate_limits(route,subject_hash,window_start,count,expires_at) VALUES('old',?1,0,1,0)")
      .bind("0".repeat(64)).run();
    await worker.scheduled({ cron: "17 2 * * *" } as ScheduledController, env, createExecutionContext());
    expect(await count("rate_limits", "WHERE route='old'")).toBe(0); expect(calls).toHaveLength(1);
    await worker.scheduled({ cron: "*/15 * * * *" } as ScheduledController, env, createExecutionContext());
    expect((await get(order.order))!.last_checked_at).not.toBeNull();
  });
  it("makes no shop calls while closed or missing provider credentials", async () => {
    await create(); calls.length = 0;
    await shopCron({ ...env, SHOP_OPEN: "false" }, NOW);
    await shopCron({ ...env, CASHFREE_SECRET_KEY: undefined }, NOW);
    expect(calls).toHaveLength(0);
  });
});

describe("shop administration", () => {
  it("owner Reconcile stores attempts exposed in the Orders list and detail", async () => {
    const order = await create(); state.payments = [{ ...PAYMENT, payment_status: "CANCELLED" }];
    const reconciled = await (await adminCall(`/${order.order}/reconcile`, {}, "POST")).json<any>();
    expect(reconciled.order).toMatchObject({ status: "created", last_attempt: "CANCELLED" });
    expect((await (await adminCall("")).json<any>()).orders[0].last_attempt).toBe("CANCELLED");
    expect((await (await adminCall(`/${order.order}`)).json<any>()).order.last_attempt).toBe("CANCELLED");
    expect(await count("keys")).toBe(0);
  });
  it.each([["GET", ""], ["GET", "/export.csv"], ["GET", "/CRT00000000000000000000"],
    ["POST", "/CRT00000000000000000000/reconcile"], ["POST", "/CRT00000000000000000000/email"]])(
    "requires owner authentication for %s %s", async (method, suffix) => {
      expect((await call("/admin/api/orders" + suffix, {}, { host: "admin.test", method })).status).toBe(401);
      expect((await call("/admin/api/orders" + suffix, {}, { method, headers: { "X-Dev-Admin": "owner@test.invalid" } })).status).toBe(403);
      expect(() => enforceAdminRoute({ actor: "sheet", readOnly: true }, new Request("https://admin.test/admin/api/orders" + suffix,
        { method }))).toThrow();
    });
  it("lists and filters newest first with paging, mismatch flags and no tokens/keys", async () => {
    const order = await create(); const newer = await cloneCreated(order.order, 1, NOW + 1);
    await env.DB.prepare("UPDATE orders SET customer_school='Second School',email_status='failed' WHERE id=?1").bind(newer).run();
    const first = await (await adminCall("?limit=1")).json<any>();
    expect(first).toMatchObject({ limit: 1, offset: 0, next: 1 }); expect(first.orders[0].id).toBe(newer);
    expect(first.orders[0].token_hash).toBeUndefined(); expect(first.orders[0].email_claim).toBeUndefined();
    expect((await (await adminCall("?limit=1&offset=1")).json<any>()).orders[0].id).toBe(order.order);
    for (const q of ["Second", INPUT.name, INPUT.email, newer]) {
      const response = await (await adminCall("?q=" + encodeURIComponent(q) + "&status=created&emailStatus=failed")).json<any>();
      expect(response.orders.map((value: any) => value.id)).toEqual([newer]);
    }
    expect(await count("audit", "WHERE action='order.list'")).toBe(6);
  });
  it.each(["limit=0", "limit=1001", "limit=1.5", "offset=-1", "offset=NaN", "status=bad", "emailStatus=bad"])(
    "rejects invalid list and export filter %s", async query => {
      expect((await adminCall("?" + query)).status).toBe(400);
      expect((await adminCall("/export.csv?" + query)).status).toBe(400);
    });
  it("exports BOM, invoice fields, ISO dates, safe formula cells and pagination", async () => {
    const order = await create({ ...B2B, school: '=HYPERLINK("bad")', legalName: "+Formula",
      address1: "line1", address2: "line2" });
    await cloneCreated(order.order, 1, NOW + 1);
    await env.DB.prepare("UPDATE orders SET last_attempt='USER_DROPPED'").run();
    const response = await adminCall("/export.csv?limit=1");
    const raw = new Uint8Array(await response.arrayBuffer()); expect([...raw.slice(0, 3)]).toEqual([239, 187, 191]);
    const csv = new TextDecoder().decode(raw);
    expect(response.headers.get("X-Next-Offset")).toBe("1");
    for (const column of ["id", "paid_at", "customer_gstin", "customer_legal_name", "customer_trade_name",
      "customer_address1", "customer_address2", "customer_city", "customer_postal_code", "state",
      "country", "amount", "cf_payment_id", "payment_method", "international_payment", "last_attempt", "key_id", "refunded_at"]) expect(csv).toContain('"' + column + '"');
    const [header, row] = csv.split("\r\n").map(line => line.split(","));
    expect(header).toEqual(["id", "mode", "created_at", "accepted_at", "paid_at", "updated_at", "customer_school",
      "customer_name", "customer_email", "customer_phone", "region", "state", "country", "customer_gstin",
      "customer_legal_name", "customer_trade_name", "customer_address1", "customer_address2", "customer_city",
      "customer_postal_code", "currency", "amount", "cf_order_id", "cf_payment_id", "payment_method",
      "international_payment", "status", "last_attempt", "key_id", "refunded_at", "terms_version", "privacy_version",
      "refund_version", "email_status", "email_sent_at"].map(column => '"' + column + '"'));
    expect(row![header!.indexOf('"last_attempt"')]).toBe('"USER_DROPPED"');
    expect(csv).toContain("'=HYPERLINK"); expect(csv).toContain("'+Formula"); expect(csv).toContain("'+919876543210");
    expect(csv).toContain('"line1","line2"'); expect(csv).toContain(new Date((NOW + 1) * 1000).toISOString());
    expect(csv).not.toContain(order.token); expect(csv).not.toContain("token_hash");
    expect(await count("audit", "WHERE action='order.export'")).toBe(1);
  });
  it("shows bounded event history and resends within 24 hours with a new attempt key and action audits", async () => {
    const order = await create(); state.status = "PAID";
    const reconciled = await (await adminCall(`/${order.order}/reconcile`, {}, "POST")).json<any>();
    expect(reconciled.order).toMatchObject({ status: "paid", email_status: "sent" }); expect(reconciled.events.length).toBeGreaterThan(0);
    expect((await adminCall(`/${order.order}/email`, {}, "POST")).status).toBe(200);
    expect(calls.filter(call => call.url.includes("resend"))).toHaveLength(2);
    expect(calls.filter(call => call.url.includes("resend")).map(call => call.headers.get("Idempotency-Key")))
      .toEqual([`${order.order}-1`, `${order.order}-2`]);
    expect((await get(order.order))!.email_attempts).toBe(2);
    expect((await adminCall(`/${order.order}`)).status).toBe(200);
    for (const action of ["order.reconcile", "order.email", "order.view"]) expect(await count("audit", `WHERE action='${action}'`)).toBe(1);
    expect(ordersUi).toContain("Reconcile payment / refund"); expect(ordersUi).toContain("Resend e-mail"); expect(ordersUi).toContain("#key/");
  });
  it("keeps the purchase linked to an owner replacement so refunds cancel the current key", async () => {
    const order = await paid(); const oldKeyId = (await get(order.order))!.key_id!;
    const response = await call(`/admin/api/keys/${oldKeyId}/replace`, {}, { host: "admin.test",
      headers: { "X-Dev-Admin": "owner@test.invalid" } });
    expect(response.status).toBe(200); const replacement = await response.json<any>();
    expect((await get(order.order))!.key_id).toBe(replacement.id);
    expect((await (await call("/v1/shop/status", order)).json<any>()).key).toBe(replacement.key);
    state.refunds = [REFUND]; await reconcileOrder(env, order.order, NOW);
    expect(await count("keys", "WHERE status='active'")).toBe(0);
  });
  it("caps admin action bodies and keeps order reads available when shop is closed", async () => {
    const order = await create();
    expect((await adminCall(`/${order.order}/email`, { extra: "a".repeat(17000) }, "POST")).status).toBe(413);
    expect((await call("/admin/api/orders", {}, { host: "admin.test", method: "GET", env: { ...env, SHOP_OPEN: "false" },
      headers: { "X-Dev-Admin": "owner@test.invalid" } })).status).toBe(200);
  });
});

describe("single shop migration", () => {
  it("applies 0007 without changing keys or demo billing and checks attempt values", async () => {
    expect(env.TEST_MIGRATIONS.map(migration => migration.name)).toEqual([
      "0001_init.sql", "0002_seat_installs.sql", "0003_moves_reset.sql", "0004_acceptances.sql",
      "0005_self_serve_demo.sql", "0006_demo_contact.sql", "0007_shop_orders.sql"
    ]);
    const migrationEnv = { ...env, DB: env.SHOP_MIGRATION_DB };
    await applyD1Migrations(migrationEnv.DB, env.TEST_MIGRATIONS.slice(0, 6));
    const contact = { name: "TEST Legacy", email: "legacy@example.test", phone: "+91 98765 43210",
      gstin: "07ABCDE1234F1Z5", billingName: "n".repeat(80), billingAddress: "a".repeat(300) };
    const response = await call("/v1/demo/start", { ...demoBody(), contact }, { env: migrationEnv });
    expect(response.status).toBe(200);
    const existingKey = (await migrationEnv.DB.prepare("SELECT id FROM keys").first<{ id: string }>())!.id;
    const before = await migrationEnv.DB.prepare("SELECT * FROM keys WHERE id=?1").bind(existingKey).first();
    expect(before).toMatchObject({ customer_billing_name: contact.billingName,
      customer_billing_address: contact.billingAddress, customer_gstin: contact.gstin });
    const keyColumns = (await migrationEnv.DB.prepare("PRAGMA table_info(keys)").all()).results;
    const keySchema = () => migrationEnv.DB.prepare(
      "SELECT type,name,sql FROM sqlite_master WHERE tbl_name='keys' ORDER BY type,name").all();
    const schemaBefore = (await keySchema()).results;
    const tableNames = async () => (await migrationEnv.DB.prepare(
      "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").all<{ name: string }>()).results.map(row => row.name);
    const tablesBefore = await tableNames();
    const checkBillingLimits = async () => {
      for (const [field, limit] of [["customer_billing_name", 80], ["customer_billing_address", 300]] as const) {
        await expect(migrationEnv.DB.prepare(`UPDATE keys SET ${field}=?2 WHERE id=?1`)
          .bind(existingKey, "x".repeat(limit + 1)).run()).rejects.toThrow(/CHECK/);
      }
    };
    await checkBillingLimits();
    await applyD1Migrations(migrationEnv.DB, env.TEST_MIGRATIONS);
    expect(await migrationEnv.DB.prepare("SELECT * FROM keys WHERE id=?1").bind(existingKey).first()).toEqual(before);
    expect((await migrationEnv.DB.prepare("PRAGMA table_info(keys)").all()).results).toEqual(keyColumns);
    expect((await keySchema()).results).toEqual(schemaBefore);
    expect(await tableNames()).toEqual([...tablesBefore, "orders", "order_events", "invoice_counters", "invoices"].sort());
    await checkBillingLimits();
    const updatedContact = { ...contact, billingName: "TEST Updated", billingAddress: "2 TEST Road\nTest City" };
    expect((await call("/v1/demo/start", { ...demoBody(), contact: updatedContact }, { env: migrationEnv })).status).toBe(200);
    expect(await migrationEnv.DB.prepare("SELECT * FROM keys WHERE id=?1").bind(existingKey).first())
      .toMatchObject({ customer_billing_name: updatedContact.billingName,
        customer_billing_address: updatedContact.billingAddress, customer_gstin: contact.gstin });
    const order = await create(INPUT, migrationEnv);
    expect((await findOrder(migrationEnv, order.order))!.last_attempt).toBeNull();
    const columns = (await migrationEnv.DB.prepare("PRAGMA table_info(orders)").all<any>()).results.map(column => column.name);
    for (const field of ["customer_legal_name", "customer_trade_name", "customer_address1", "customer_address2",
      "customer_city", "customer_postal_code", "last_attempt"]) expect(columns).toContain(field);
    for (const field of ["customer_billing_name", "customer_billing_address"]) expect(columns).not.toContain(field);
    for (const attempt of ["NOT_ATTEMPTED", "PENDING", "FAILED", "USER_DROPPED", "VOID", "CANCELLED", null]) {
      await migrationEnv.DB.prepare("UPDATE orders SET last_attempt=?2 WHERE id=?1").bind(order.order, attempt).run();
      expect((await findOrder(migrationEnv, order.order))!.last_attempt).toBe(attempt);
    }
    await expect(migrationEnv.DB.prepare("UPDATE orders SET last_attempt='SUCCESS' WHERE id=?1").bind(order.order).run())
      .rejects.toThrow(/CHECK/);
    await expect(migrationEnv.DB.prepare("UPDATE orders SET last_attempt='UNKNOWN' WHERE id=?1").bind(order.order).run())
      .rejects.toThrow(/CHECK/);
  });
  it.each([
    { ...B2B, state: "Unknown State" }, { ...B2B, gstin: "07AALCD5390G1ZE" },
    { ...B2B, gstin: syntheticGstin("29") }, { ...B2B, gstin: "A7AALCD5390G1ZF" }
  ])("leaves state mapping and GSTIN business rules to validation for %j", async input => {
    const order = await create(B2B);
    await env.DB.prepare("UPDATE orders SET state=?2,customer_gstin=?3 WHERE id=?1")
      .bind(order.order, input.state, input.gstin).run();
    expect(await get(order.order)).toMatchObject({ state: input.state, customer_gstin: input.gstin });
    expect(() => parseShopOrder(input)).toThrow();
  });
  it.each([
    ["customer_legal_name", ""], ["customer_legal_name", "x"], ["customer_legal_name", "x".repeat(101)],
    ["customer_trade_name", "x".repeat(101)], ["customer_address1", ""],
    ["customer_address1", "xx"], ["customer_address1", "x".repeat(101)],
    ["customer_address2", "x".repeat(101)], ["customer_address2", "test\nline"], ["customer_address2", "test\u0000line"],
    ["customer_city", ""], ["customer_city", "x"], ["customer_city", "x".repeat(61)],
    ["customer_postal_code", ""], ["customer_postal_code", "012345"],
    ["customer_postal_code", "12345"], ["customer_postal_code", "1234567"], ["customer_address1", " test"],
    ["customer_gstin", "07AALCD5390G1Z"], ["customer_gstin", "07AALCD5390G1ZFF"],
    ["customer_gstin", "07aalcd5390g1zf"], ["customer_gstin", "07AALCD5390G1Z!"], ["customer_gstin", "07AALCD\u0000G1ZF"]
  ])("enforces stored B2B constraints on %s", async (field, value) => {
    const order = await create(B2B);
    await expect(env.DB.prepare(`UPDATE orders SET ${field}=?2 WHERE id=?1`).bind(order.order, value).run())
      .rejects.toThrow(/CHECK/);
  });
  it("keeps B2C address and trade-name invariants in SQL and the price threshold in validation", async () => {
    const order = await create();
    for (const assignment of ["customer_address1='123 Test Road'", "customer_address2='Test Floor'",
      "customer_city='Test City'", "customer_postal_code='110001'", "customer_trade_name='Test Trade'"]) {
      await expect(env.DB.prepare(`UPDATE orders SET ${assignment} WHERE id=?1`).bind(order.order).run()).rejects.toThrow(/CHECK/);
    }
    for (const amount of [5_899_999, 5_900_000, 5_900_001]) {
      await env.DB.prepare("UPDATE orders SET amount_minor=?2 WHERE id=?1").bind(order.order, amount).run();
      expect((await get(order.order))!.amount_minor).toBe(amount);
      if (amount >= 5_900_000) expect(() => parseShopOrder(INPUT, amount)).toThrow();
      else expect(() => parseShopOrder(INPUT, amount)).not.toThrow();
    }
  });
  it.each(["customer_address1=''", "customer_city=''", "customer_gstin='" + syntheticGstin() + "'",
    "customer_trade_name='Test Trade'", "customer_postal_code='A'", "customer_postal_code='A_B'",
    "customer_postal_code='-AB'", "customer_postal_code='A123456789012'"])("enforces export SQL constraint %s", async assignment => {
    const order = await create(INTERNATIONAL);
    await expect(env.DB.prepare(`UPDATE orders SET ${assignment} WHERE id=?1`).bind(order.order).run()).rejects.toThrow(/CHECK/);
  });
});
