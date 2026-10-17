import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import worker from "../src/index";
import { findOrder, reconcileOrder, sendOrderEmail, shopCron } from "../src/shop";
import { EXPORT_ENDORSEMENT, financialYear, findInvoice, invoiceAmountWords, invoiceMoney, invoicePdf, invoiceTax,
  istDate, issueInvoice, type InvoiceRow } from "../src/invoices";
import { invoiceTextWidth } from "../src/invoice-fonts";
import type { Env } from "../src/types";
import { clearDatabase, NOW } from "./helpers";
import { syntheticGstin } from "./shop-fixtures";
import invoiceSource from "../src/invoices.ts?raw";
import invoiceUi from "../admin-ui/invoices.js?raw";
import orderUi from "../admin-ui/orders.js?raw";

const INPUT = { school: "TEST School", name: "TEST Buyer", email: "buyer@school.test", phone: "9876543210",
  region: "india", state: "Delhi", accept: { terms: "2026-10-x", privacy: "2026-10-x", refund: "2026-10-x" } };
const ADDRESS = { address1: "123 TEST Road", address2: "TEST Floor", city: "TEST City", pin: "110001" };
const B2B = { ...INPUT, ...ADDRESS, gstin: syntheticGstin(), legalName: "TEST Legal", tradeName: "TEST Trade" };
const EXPORT = { ...INPUT, region: "international", state: undefined, country: "US", phone: "+14155550123",
  address1: "123 TEST Road", city: "TEST City", postalCode: "AB12 3CD" };
const enabled = (extra: Partial<Env> = {}): Env => ({ ...env, INVOICES_ON: "true", INVOICE_SAC: "997331",
  INVOICE_PREFIX: "CRT", INVOICE_LUT_ARN: "TEST-LUT-ARN", SELLER_LEGAL_NAME: "TEST Seller Ltd",
  SELLER_TRADE_NAME: "TEST Trade", SELLER_ADDRESS: "1 TEST Road, Delhi 110001", SELLER_STATE_CODE: "07",
  SELLER_GSTIN: syntheticGstin(), SELLER_EMAIL: "seller@school.test", ...extra });
let calls: Array<{ url: string; body: any }>;
let orders: Map<string, { order_amount: number; order_currency: string }>;
let refund: boolean;
let gate: (() => Promise<void>) | undefined;

beforeEach(async () => {
  await clearDatabase(); calls = []; orders = new Map(); refund = false; gate = undefined;
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ url, body });
    if (url === "https://api.resend.com/emails") return Response.json({ id: "TEST-mail" });
    expect(url).toMatch(/^https:\/\/sandbox\.cashfree\.com\/pg\/orders/);
    if (init?.method === "POST") {
      orders.set(body.order_id, body);
      return Response.json({ order_id: body.order_id, cf_order_id: "TEST-cf", payment_session_id: "TEST-session" });
    }
    const id = url.split("/orders/")[1]!.split("/")[0]!;
    const value = orders.get(id)!;
    if (url.endsWith("/payments")) {
      if (gate) await gate();
      return Response.json([{ cf_payment_id: "TEST-payment", payment_status: "SUCCESS",
        payment_amount: value.order_amount, payment_currency: value.order_currency }]);
    }
    if (url.endsWith("/refunds")) return Response.json(refund ? [{ cf_payment_id: "TEST-payment",
      cf_refund_id: "TEST-refund", refund_amount: value.order_amount, refund_currency: value.order_currency,
      refund_status: "SUCCESS" }] : []);
    return Response.json({ order_id: id, order_status: "PAID", ...value });
  }));
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

async function call(path: string, body: unknown = {}, config = enabled(), admin = false, method = "POST",
  headers: Record<string, string> = {}) {
  return worker.fetch(new Request(`https://${admin ? "admin.test" : "api.test"}${path}`, { method,
    headers: { "Content-Type": "application/json", "X-Test-Now": String(NOW), "CF-Connecting-IP": "192.0.2.50",
      ...(admin ? { "X-Dev-Admin": "owner@test.invalid" } : { Origin: "https://site.test" }), ...headers },
    body: ["GET", "OPTIONS"].includes(method) ? undefined : JSON.stringify(body) }), config);
}
async function create(input: unknown = INPUT, config = enabled()) {
  const response = await call("/v1/shop/orders", input, config);
  expect(response.status).toBe(200);
  return response.json<{ order: string; token: string }>();
}
async function paid(input: unknown = INPUT, config = enabled(), now = NOW) {
  const order = await create(input, config);
  await reconcileOrder(config, order.order, now);
  return order;
}
const invoice = async (id: string) => (await findInvoice(env, id))!;
const mails = () => calls.filter(call => call.url === "https://api.resend.com/emails");
const pdfText = (bytes: Uint8Array) => Array.from(bytes, byte => String.fromCharCode(byte)).join("");
function textRuns(pdf: string) {
  return [...pdf.matchAll(/BT \/(F[12]) ([\d.]+) Tf 1 0 0 1 ([\d.]+) ([\d.]+) Tm \(((?:\\.|[^\\)])*)\) Tj/g)]
    .map(match => ({ bold: match[1] === "F2", size: Number(match[2]), x: Number(match[3]), y: Number(match[4]),
      text: match[5]!.replace(/\\([\\()])/g, "$1").replace(/\x96/g, "\u2013") }));
}
function checkPdf(bytes: Uint8Array) {
  const pdf = pdfText(bytes);
  expect(pdf.startsWith("%PDF-1.4\n")).toBe(true);
  expect(pdf.endsWith("%%EOF\n")).toBe(true);
  const xref = Number(pdf.match(/startxref\n(\d+)\n/)![1]);
  expect(pdf.slice(xref, xref + 4)).toBe("xref");
  const entries = pdf.slice(xref).split("\n");
  expect(entries.slice(0, 3)).toEqual(["xref", "0 7", "0000000000 65535 f "]);
  for (let index = 1; index <= 6; index++) {
    const offset = Number(entries[index + 2]!.slice(0, 10));
    expect(pdf.slice(offset, offset + 7)).toBe(`${index} 0 obj`);
  }
  const content = pdf.match(/\/Length (\d+) >>\nstream\n([\s\S]*?)endstream/)!
  expect(content[2]!.length).toBe(Number(content[1]));
  expect(pdf).toContain("/MediaBox [0 0 595 842]");
  expect(pdf).toContain("/BaseFont /Helvetica /Encoding /WinAnsiEncoding");
  expect(pdf).toContain("/BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding");
  expect(pdf).toContain("/Count 1");
  expect(bytes.length).toBeLessThan(16_000);
  const runs = textRuns(pdf);
  expect(runs.length).toBeGreaterThan(0);
  for (const run of runs) {
    expect(run.text.trim()).not.toBe("");
    expect(run.x).toBeGreaterThanOrEqual(36);
    expect(run.x + invoiceTextWidth(run.text.replace(/\u2013/g, "\x96"), run.size, run.bold)).toBeLessThanOrEqual(559.01);
    expect(run.y - run.size * 0.225).toBeGreaterThan(20);
    expect(run.y + run.size * 0.931).toBeLessThanOrEqual(806);
  }
  return runs.map(run => run.text);
}

describe("invoice numbering and snapshots", () => {
  it("uses the IST April boundary and resets each FY even when issuance is later", async () => {
    const march = Date.parse("2026-03-31T23:59:00+05:30") / 1000;
    const april = Date.parse("2026-04-01T00:00:00+05:30") / 1000;
    expect(financialYear(march)).toBe("25-26"); expect(financialYear(april)).toBe("26-27");
    const off = enabled({ INVOICES_ON: "false" });
    const a = await paid(INPUT, off, march); const b = await paid(INPUT, off, april);
    await issueInvoice(enabled(), (await findOrder(env, a.order))!, NOW);
    await issueInvoice(enabled(), (await findOrder(env, b.order))!, NOW);
    expect((await invoice(a.order)).number).toBe("CRT/25-26/0001");
    expect((await invoice(b.order)).number).toBe("CRT/26-27/0001");
    expect((await invoice(a.order)).issued_at).toBe(NOW);
  });
  it("two concurrent fulfilments create one key and invoice with no counter gap", async () => {
    const order = await create();
    let arrivals = 0; let release!: () => void;
    const ready = new Promise<void>(resolve => { release = resolve; });
    gate = async () => { if (++arrivals === 2) release(); await ready; };
    await Promise.all([reconcileOrder(enabled(), order.order, NOW), reconcileOrder(enabled(), order.order, NOW)]);
    gate = undefined;
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM keys").first<any>()).n).toBe(1);
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM invoices").first<any>()).n).toBe(1);
    expect((await invoice(order.order)).number).toBe("CRT/26-27/0001");
    const next = await paid(); expect((await invoice(next.order)).number).toBe("CRT/26-27/0002");
    expect((await env.DB.prepare("SELECT last FROM invoice_counters").first<any>()).last).toBe(2);
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM audit WHERE action='invoice.issue'").first<any>()).n).toBe(2);
  });
  it("numbers distinct simultaneous orders consecutively", async () => {
    const a = await create(); const b = await create();
    await Promise.all([reconcileOrder(enabled(), a.order, NOW), reconcileOrder(enabled(), b.order, NOW)]);
    expect([(await invoice(a.order)).number, (await invoice(b.order)).number].sort())
      .toEqual(["CRT/26-27/0001", "CRT/26-27/0002"]);
  });
  it("grows past four digits, enforces 16 characters and rolls failed numbering back", async () => {
    await env.DB.prepare("INSERT INTO invoice_counters VALUES('26-27',9999)").run();
    const a = await paid(INPUT, enabled({ INVOICE_PREFIX: "CRTX" }));
    expect((await invoice(a.order)).number).toBe("CRTX/26-27/10000");
    await env.DB.prepare("UPDATE invoice_counters SET last=99999").run();
    const b = await paid(INPUT, enabled({ INVOICES_ON: "false" }));
    await expect(issueInvoice(enabled({ INVOICE_PREFIX: "CRTX" }), (await findOrder(env, b.order))!, NOW))
      .rejects.toThrow(/CHECK/);
    expect(await findInvoice(env, b.order)).toBeNull();
    expect((await env.DB.prepare("SELECT last FROM invoice_counters").first<any>()).last).toBe(99999);
    await issueInvoice(enabled(), (await findOrder(env, b.order))!, NOW);
    expect((await invoice(b.order)).number).toBe("CRT/26-27/100000");
  });
  it("never changes invoice bytes after seller settings or buyer order details change", async () => {
    const order = await paid(B2B); const original = await invoice(order.order);
    const bytes = invoicePdf(original);
    await env.DB.prepare("UPDATE orders SET customer_legal_name='CHANGED' WHERE id=?1").bind(order.order).run();
    expect(await issueInvoice(enabled({ SELLER_LEGAL_NAME: "CHANGED", INVOICE_PREFIX: "NEW", INVOICE_SAC: "998434" }),
      (await findOrder(env, order.order))!, NOW + 86400)).toEqual(original);
    expect(invoicePdf(await invoice(order.order))).toEqual(bytes);
  });
  it("switch off creates neither invoices nor counters", async () => {
    const order = await paid(INPUT, enabled({ INVOICES_ON: "false" }));
    expect(await findInvoice(env, order.order)).toBeNull();
    expect((await env.DB.prepare("SELECT COUNT(*) AS n FROM invoice_counters").first<any>()).n).toBe(0);
  });
});

describe("invoice tax and PDF", () => {
  it.each([[118, true, 100, 9, 9, 0], [118, false, 100, 0, 0, 18],
    [10, true, 8, 1, 1, 0], [4, true, 3, 0, 1, 0], [4, false, 3, 0, 0, 1],
    [59, true, 50, 4, 5, 0], [3800000, true, 3220339, 289830, 289831, 0]])(
    "integer half-up total %i, Delhi=%s", (total, same, taxable, cgst, sgst, igst) => {
      expect(invoiceTax(total, same)).toEqual({ total_minor: total, taxable_minor: taxable,
        cgst_minor: cgst, sgst_minor: sgst, igst_minor: igst, rate_bp: 1800 });
    });
  it.each([[INPUT, "B2C", 289830, 289831, 0], [B2B, "B2B", 289830, 289831, 0],
    [{ ...INPUT, state: "Maharashtra" }, "B2C", 0, 0, 579661],
    [{ ...B2B, state: "Maharashtra", gstin: syntheticGstin("27") }, "B2B", 0, 0, 579661]])(
    "renders exact domestic tax for %o", async (input, kind, cgst, sgst, igst) => {
      const order = await paid(input); const row = await invoice(order.order);
      expect(row).toMatchObject({ kind, taxable_minor: 3220339, cgst_minor: cgst, sgst_minor: sgst, igst_minor: igst });
      const lines = checkPdf(invoicePdf(row)); const text = lines.join(" ");
      for (const value of ["TAX INVOICE", "ORIGINAL FOR RECIPIENT", "TEST Seller Ltd", "Trading as TEST Trade",
        `GSTIN: ${syntheticGstin()}`, "State: Delhi (07)", "1 TEST Road, Delhi 110001", "seller@school.test",
        "Invoice no.: " + row.number, "Invoice date: " + istDate(row.issued_at), "Place of supply:",
        input.state === "Delhi" ? "Delhi (07)" : "Maharashtra (27)", "Reverse charge: No", "SAC 997331", "Qty 1",
        "CRATOR OMR software licence \u2013 one PC, lifetime, with 1 year of updates",
        "Taxable value INR 32,203.39", "Total INR 38,000.00", order.order,
        "Payment date: " + istDate(JSON.parse(row.buyer_json).paidAt), "Indian Rupees Thirty-Eight Thousand Only",
        "This is a computer-generated invoice.", "Questions: seller@school.test"]) expect(text).toContain(value);
      expect(text).toContain(cgst ? "CGST 9% INR 2,898.30" : "IGST 18% INR 5,796.61");
      if (cgst) expect(text).toContain("SGST 9% INR 2,898.31");
      if (kind === "B2B") for (const value of ["TEST Legal", "TEST Trade", "123 TEST Road", "TEST Floor",
        "TEST City \u2013 110001", `GSTIN: ${"gstin" in input ? input.gstin : ""}`])
        expect(text).toContain(value);
      else expect(text).toContain("TEST School");
    });
  it("prints INR Indian grouping and USD as exact minor units", () => {
    expect(invoiceMoney(10000000, "INR")).toBe("INR 1,00,000.00");
    expect(invoiceMoney(123456789, "INR")).toBe("INR 12,34,567.89");
    expect(invoiceMoney(Number.MAX_SAFE_INTEGER, "USD")).toBe("USD 90071992547409.91");
  });
  it("renders zero-rated export with verbatim endorsement, country, address and LUT", async () => {
    const order = await paid(EXPORT); const row = await invoice(order.order);
    expect(row).toMatchObject({ kind: "EXPORT", currency: "USD", taxable_minor: 49900, total_minor: 49900,
      cgst_minor: 0, sgst_minor: 0, igst_minor: 0, rate_bp: 0, place_of_supply: "US", lut_arn: "TEST-LUT-ARN" });
    const text = checkPdf(invoicePdf(row)).join(" ");
    for (const value of ["TAX INVOICE \u2013 EXPORT OF SERVICES", "ORIGINAL FOR RECIPIENT", "TEST Seller Ltd",
      "Trading as TEST Trade", "1 TEST Road, Delhi 110001", `GSTIN: ${syntheticGstin()}`, "State: Delhi (07)",
      "E-mail: seller@school.test", "Invoice no.: " + row.number, "Invoice date: " + istDate(row.issued_at),
      "Place of supply: Outside India - United States", "Reverse charge: No", order.order,
      "Payment date: " + istDate(JSON.parse(row.buyer_json).paidAt), "BILL TO TEST School",
      "123 TEST Road", "TEST City AB12 3CD United States", "SAC 997331", "Qty 1",
      "CRATOR OMR software licence \u2013 one PC, lifetime, with 1 year of updates", "Taxable value USD 499.00",
      "IGST: Nil (zero-rated, LUT) USD 0.00", "Total USD 499.00", "US Dollars Four Hundred Ninety-Nine Only",
      EXPORT_ENDORSEMENT, "LUT ARN: TEST-LUT-ARN", "This is a computer-generated invoice.",
      "Questions: seller@school.test"])
      expect(text).toContain(value);
  });
  it("leaves export without LUT flagged invoice needed and does not consume a number", async () => {
    const config = enabled({ INVOICE_LUT_ARN: "" }); const order = await paid(EXPORT, config);
    expect(await findInvoice(env, order.order)).toBeNull();
    const response = await call("/admin/api/orders/" + order.order, {}, config, true, "GET");
    expect((await response.json<any>()).order).toMatchObject({ invoice_needed: true, can_issue_invoice: false });
    expect((await call(`/admin/api/orders/${order.order}/invoice`, {}, config, true)).status).toBe(409);
    const next = await paid(); expect((await invoice(next.order)).number).toBe("CRT/26-27/0001");
    expect((await call(`/admin/api/orders/${order.order}/invoice`, {}, enabled(), true)).status).toBe(200);
    expect((await invoice(order.order)).number).toBe("CRT/26-27/0002");
  });
  it("escapes strings, emits Latin-1 bytes and omits Unicode B2C school names", async () => {
    const order = await paid({ ...B2B, legalName: "Café (TEST) \\ école" });
    const bytes = invoicePdf(await invoice(order.order)); const raw = pdfText(bytes);
    expect(raw).toContain("Café \\(TEST\\) \\\\ école"); expect(bytes).toContain(233);
    expect(checkPdf(bytes).join(" ")).toContain("Café (TEST) \\ école");
    const b2c = await paid({ ...INPUT, school: "TEST 学校" });
    expect(JSON.parse((await invoice(b2c.order)).buyer_json).name).toBe("TEST 学校");
    const pdf = checkPdf(invoicePdf(await invoice(b2c.order))).join(" ");
    expect(pdf).not.toContain("学校");
  });
  it("throws when maximum invoice fields cannot fit one page at legible sizes", async () => {
    const config = enabled({ SELLER_LEGAL_NAME: "W".repeat(300), SELLER_TRADE_NAME: "@".repeat(300),
      SELLER_ADDRESS: "A".repeat(300) });
    const order = await paid({ ...B2B, legalName: "L".repeat(100), tradeName: "T".repeat(100),
      address1: "A".repeat(100), address2: "B".repeat(100), city: "C".repeat(60) }, config);
    const row = await invoice(order.order);
    expect(() => invoicePdf(row)).toThrow("Invoice exceeds one page");
  });
  it.each([
    [3800000, "INR", "INR 38,000.00", "Indian Rupees Thirty-Eight Thousand Only"],
    [10000050, "INR", "INR 1,00,000.50", "Indian Rupees One Lakh and Fifty Paise Only"],
    [1234567899, "INR", "INR 1,23,45,678.99",
      "Indian Rupees One Crore Twenty-Three Lakh Forty-Five Thousand Six Hundred Seventy-Eight and Ninety-Nine Paise Only"],
    [49900, "USD", "USD 499.00", "US Dollars Four Hundred Ninety-Nine Only"],
    [1, "USD", "USD 0.01", "US Dollars Zero and One Cent Only"],
    [139, "INR", "INR 1.39", "Indian Rupees One and Thirty-Nine Paise Only"],
    [239, "USD", "USD 2.39", "US Dollars Two and Thirty-Nine Cents Only"]
  ])("prints exact currency and amount in words for %i %s", async (minor, currency, amount, words) => {
    const total = Number(minor), exporting = currency === "USD";
    const order = await paid(exporting ? EXPORT : B2B);
    const row = { ...await invoice(order.order), ...invoiceTax(total, !exporting, exporting) };
    expect(invoiceMoney(total, String(currency))).toBe(amount);
    expect(invoiceAmountWords(total, String(currency))).toBe(words);
    const text = checkPdf(invoicePdf(row)).join(" ");
    expect(text).toContain("Total " + amount);
    expect(text).toContain("Amount in words: " + words);
  });
  it.each([B2B, { ...B2B, state: "Maharashtra", gstin: syntheticGstin("27") }, EXPORT])(
    "aligns monetary values to cell and totals right edges within 0.5 pt for %o", async input => {
      const order = await paid(input); const row = await invoice(order.order);
      // Include crore-sized amounts to exercise the table's measured column allocation.
      if (row.currency === "INR") Object.assign(row, invoiceTax(1234567899, row.place_of_supply === "07"));
      const raw = pdfText(invoicePdf(row)); checkPdf(invoicePdf(row));
      const runs = textRuns(raw);
      const amounts = runs.filter(run => /^(?:INR|USD) [\d,.]+$/.test(run.text));
      // Independently calculated AFM widths for digits, punctuation and the currency letters.
      const advances: Record<string, number> = { I: 278, N: 722, R: 722, U: 722, S: 667, D: 722,
        " ": 278, ",": 278, ".": 278 };
      const edge = (run: typeof amounts[number]) => run.x + [...run.text].reduce((sum, char) =>
        sum + (/\d/.test(char) ? 556 : advances[char]!), 0) * run.size / 1000;
      const table = runs.filter(run => run.size === 8 && /^(?:(?:INR|USD) [\d,.]+|\d+)$/.test(run.text));
      expect(table).toHaveLength(input.region === "international" || input.state !== "Delhi" ? 5 : 6);
      expect(new Set(table.map(run => run.y)).size).toBe(1);
      const boundaries = [...raw.matchAll(/0\.8 G 0\.35 w ([\d.]+) [\d.]+ m/g)]
        .map(match => Number(match[1])).concat(559).slice(-table.length);
      for (const [index, run] of table.entries()) expect(Math.abs(edge(run) - (boundaries[index]! - 6))).toBeLessThan(0.5);
      const totals = amounts.filter(run => run.size !== 8);
      expect(totals).toHaveLength(table.length - 2);
      for (const run of totals) expect(Math.abs(edge(run) - 553)).toBeLessThan(0.5);
      expect(totals.at(-1)).toMatchObject({ bold: true, size: 12 });
      expect(raw).toMatch(/0\.94 g [\d.]+ [\d.]+ [\d.]+ [\d.]+ re f/);
    });
  it.each([INPUT, { ...INPUT, school: "TEST 学校" }, EXPORT])(
    "omits absent bill-to fields without leaving blank gaps for %o", async input => {
      const order = await paid(input); const raw = pdfText(invoicePdf(await invoice(order.order)));
      const runs = textRuns(raw);
      const bill = runs.slice(runs.findIndex(run => run.text === "BILL TO") + 1,
        runs.findIndex(run => run.text === "Description"));
      expect(bill.map(run => run.text)).toEqual(input.region === "international"
        ? ["TEST School", "123 TEST Road", "TEST City AB12 3CD", "United States"]
        : input.school === "TEST School" ? ["TEST School", "State: Delhi (07)"] : ["State: Delhi (07)"]);
      for (let index = 1; index < bill.length; index++) {
        expect(bill[index - 1]!.y - bill[index]!.y).toBeLessThanOrEqual(13);
      }
      checkPdf(invoicePdf(await invoice(order.order)));
    });
  it("wraps long accented legal names, addresses and unbroken tokens inside their columns", async () => {
    const legal = "TEST Éducation Internationale ".repeat(5).trim();
    const address = "123 TEST Allée, District Central, ".repeat(6).trim();
    const buyerName = "TEST International Education Trust ".repeat(3).slice(0, 100).trim();
    const config = enabled({ SELLER_LEGAL_NAME: legal, SELLER_ADDRESS: address });
    const order = await paid({ ...B2B, legalName: buyerName, address1: "W".repeat(100),
      address2: "Café école ".repeat(9).trim() }, config);
    const raw = pdfText(invoicePdf(await invoice(order.order))); checkPdf(invoicePdf(await invoice(order.order)));
    const runs = textRuns(raw);
    const seller = runs.slice(2, runs.findIndex(run => run.text === "Invoice no.:"));
    const bill = runs.slice(runs.findIndex(run => run.text === "BILL TO") + 1,
      runs.findIndex(run => run.text === "Description"));
    for (const [section, end] of [[seller, 286], [bill, 366]] as const) {
      for (const run of section) expect(run.x + invoiceTextWidth(run.text.replace(/\u2013/g, "\x96"),
        run.size, run.bold)).toBeLessThanOrEqual(end + 0.01);
    }
    expect(seller.filter(run => run.bold).length).toBeGreaterThan(1);
    expect(seller.map(run => run.text).join(" ")).toContain(legal);
    expect(seller.map(run => run.text).join(" ")).toContain(address);
    expect(bill.map(run => run.text).join(" ")).toContain(buyerName);
    expect(bill.map(run => run.text).join("")).toContain("W".repeat(100));
    expect(bill.filter(run => run.text.includes("W")).length).toBeGreaterThan(1);
  });
  it("measures the full WinAnsi range with Adobe AFM advances for both fonts", () => {
    const encoded = String.fromCharCode(...Array.from({ length: 224 }, (_, index) => index + 32));
    expect(invoiceTextWidth("Wim @ Café (École)", 10)).toBeCloseTo(91.27, 6);
    expect(invoiceTextWidth("Wim @ Café (École)", 10, true)).toBeCloseTo(94.21, 6);
    expect(invoiceTextWidth(encoded, 10)).toBeCloseTo(1208.23, 6);
    expect(invoiceTextWidth(encoded, 10, true)).toBeCloseTo(1251.09, 6);
  });
  it("keeps the renderer dependency-free and uses no PDF library", () => {
    expect(invoiceSource).not.toMatch(/from ["'][^./]/);
    expect(invoiceSource).not.toMatch(/(?:pdf-lib|pdfkit|puppeteer|canvas|fetch\()/i);
  });
});

describe("invoice delivery and owner tools", () => {
  it("status advertises invoice and download uses identical token, origin and no-store PDF", async () => {
    const order = await paid(); const row = await invoice(order.order);
    const status = await call("/v1/shop/status", order);
    expect((await status.json<any>()).invoice).toEqual({ number: row.number });
    const response = await call("/v1/shop/invoice", order);
    expect(response.status).toBe(200); expect(response.headers.get("Content-Type")).toBe("application/pdf");
    expect(response.headers.get("Cache-Control")).toBe("no-store");
    expect(response.headers.get("Content-Disposition")).toBe('attachment; filename="CRT-26-27-0001.pdf"');
    expect(response.headers.get("Access-Control-Allow-Origin")).toBe("https://site.test");
    expect(new Uint8Array(await response.arrayBuffer())).toEqual(invoicePdf(row));
    expect((await call("/v1/shop/invoice", { ...order, token: "wrong" })).status).toBe(404);
    expect((await call("/v1/shop/invoice", order, enabled({ CASHFREE_MODE: "production" }))).status).toBe(404);
    expect((await call("/v1/shop/invoice", order, enabled(), false, "POST", { Origin: "https://wrong.test" })).status).toBe(403);
    expect((await call("/v1/shop/invoice", {}, enabled(), false, "OPTIONS", {
      "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type" })).status).toBe(200);
  });
  it("404 without an invoice and shares both status rate limits", async () => {
    const config = enabled({ INVOICES_ON: "false" }); const order = await paid(INPUT, config);
    expect((await call("/v1/shop/invoice", order, config)).status).toBe(404);
    expect((await (await call("/v1/shop/status", order, config)).json<any>()).invoice).toBeUndefined();
    await env.DB.prepare("UPDATE rate_limits SET count=60 WHERE route='shop-status-order'").run();
    expect((await call("/v1/shop/invoice", order)).status).toBe(429);
    expect((await call("/v1/shop/status", order)).status).toBe(429);
    await env.DB.prepare("DELETE FROM rate_limits WHERE route='shop-status-order'").run();
    await env.DB.prepare("UPDATE rate_limits SET count=120 WHERE route='shop-status-ip'").run();
    expect((await call("/v1/shop/invoice", order)).status).toBe(429);
  });
  it("attaches the same base64 PDF with text and HTML wording", async () => {
    const order = await paid(); await sendOrderEmail(enabled(), order.order, NOW);
    const mail = mails()[0]!.body; const row = await invoice(order.order);
    expect(mail.text).toContain(`Your tax invoice ${row.number} is attached as a PDF.`);
    expect(mail.html).toContain(`Your tax invoice ${row.number} is attached as a PDF.`);
    expect(mail.attachments).toEqual([{ filename: "CRT-26-27-0001.pdf", content: btoa(pdfText(invoicePdf(row))) }]);
  });
  it("does not resend sent mail when an invoice appears later", async () => {
    const config = enabled({ INVOICES_ON: "false" }); const order = await paid(INPUT, config);
    await sendOrderEmail(config, order.order, NOW); expect(mails()[0]!.body.attachments).toBeUndefined();
    await issueInvoice(enabled(), (await findOrder(env, order.order))!, NOW);
    await sendOrderEmail(enabled(), order.order, NOW + 86400);
    expect(mails()).toHaveLength(1);
  });
  it("admin lists, downloads, exports amounts and audits issuance idempotently", async () => {
    const order = await paid(B2B, enabled({ INVOICES_ON: "false" }));
    expect((await call(`/admin/api/orders/${order.order}/invoice`, {}, enabled({ INVOICES_ON: "false" }), true)).status).toBe(409);
    expect((await call(`/admin/api/orders/${order.order}/invoice`, {}, enabled(), true)).status).toBe(200);
    expect((await call(`/admin/api/orders/${order.order}/invoice`, {}, enabled(), true)).status).toBe(200);
    expect((await env.DB.prepare("SELECT actor FROM audit WHERE action='invoice.issue'").all()).results)
      .toEqual([{ actor: "owner@test.invalid" }]);
    const list = await call("/admin/api/invoices?limit=1", {}, enabled(), true, "GET");
    expect((await list.json<any>()).invoices[0]).toMatchObject({ number: "CRT/26-27/0001", buyer: { name: "TEST Legal" } });
    const pdf = await call(`/admin/api/invoices/${order.order}/pdf`, {}, enabled(), true, "GET");
    checkPdf(new Uint8Array(await pdf.arrayBuffer()));
    const csv = await call("/admin/api/invoices/export.csv", {}, enabled(), true, "GET");
    const text = await csv.text();
    for (const value of ["gstin", "legal_name", "state_code", "place_of_supply", syntheticGstin(), "TEST Legal",
      '"07"', '"B2B"', '"32203.39"', '"2898.30"', '"2898.31"', '"38000.00"']) expect(text).toContain(value);
    expect(text.trim().split("\r\n")).toHaveLength(2);
    const orderList = await call("/admin/api/orders", {}, enabled(), true, "GET");
    expect((await orderList.json<any>()).orders[0]).toMatchObject({ invoice_number: "CRT/26-27/0001", invoice_needed: 0 });
    expect(invoiceUi).toContain("Export CSV"); expect(orderUi).toContain("Issue missing invoice");
  });
  it("admin pagination covers each invoice and CSV neutralises spreadsheet formulas", async () => {
    await paid({ ...B2B, legalName: "=TEST()" }); await paid(EXPORT);
    const first = await call("/admin/api/invoices/export.csv?limit=1", {}, enabled(), true, "GET");
    expect(first.headers.get("X-Next-Offset")).toBe("1");
    const second = await call("/admin/api/invoices/export.csv?limit=1&offset=1", {}, enabled(), true, "GET");
    expect(second.headers.has("X-Next-Offset")).toBe(false);
    expect((await first.text()) + (await second.text())).toContain("'=TEST()");
    expect((await call("/admin/api/invoices?limit=bad", {}, enabled(), true, "GET")).status).toBe(400);
  });
  it("refund preserves the invoice and flags a credit note in list and detail", async () => {
    const order = await paid(); const before = await invoice(order.order); refund = true;
    await reconcileOrder(enabled(), order.order, NOW + 10);
    expect(await invoice(order.order)).toEqual(before);
    const detail = await call(`/admin/api/orders/${order.order}`, {}, enabled(), true, "GET");
    expect((await detail.json<any>()).order).toMatchObject({ status: "refunded", credit_note_needed: true });
    const list = await call("/admin/api/orders", {}, enabled(), true, "GET");
    expect((await list.json<any>()).orders[0].credit_note_needed).toBe(1);
    expect((await call(`/admin/api/orders/${order.order}/invoice`, {}, enabled(), true)).status).toBe(200);
  });
  it("invoice admin routes require owner authentication", async () => {
    for (const path of ["/admin/api/invoices", "/admin/api/invoices/export.csv"]) {
      expect((await call(path, {}, enabled(), true, "GET", { "X-Dev-Admin": "" })).status).toBe(401);
    }
    const order = await paid();
    expect((await call(`/admin/api/orders/${order.order}/invoice`, {}, enabled(), true, "POST", { "X-Dev-Admin": "" })).status).toBe(401);
    expect((await call(`/admin/api/invoices/${order.order}/pdf`, {}, enabled(), true, "GET", { "X-Dev-Admin": "" })).status).toBe(401);
  });
  it("cron still makes at most two external calls with invoicing enabled", async () => {
    const order = await paid(); calls = [];
    await shopCron(enabled(), NOW + 86401);
    expect(calls).toHaveLength(2); expect(mails()).toHaveLength(1);
    expect(await invoice(order.order)).toBeTruthy();
  });
});

describe("printable invoice fields", () => {
  it.each(["legalName", "tradeName", "address1", "address2", "city", "postalCode"])(
    "rejects non-Latin-1 %s with friendly 400 field errors", async field => {
      const input = field === "postalCode" ? EXPORT : B2B;
      for (const value of ["TEST 学校", "TEST\u0100", "TEST\u20ac", "TEST\u009f", "TEST\u2019"]) {
        const response = await call("/v1/shop/orders", { ...input, [field]: value });
        expect(response.status).toBe(400);
        expect(await response.json<any>()).toMatchObject({ error: "bad_request", field });
      }
    });
  it("accepts printable Latin-1, and requires a printable export fallback name", async () => {
    expect((await call("/v1/shop/orders", { ...B2B, legalName: "École TEST", address1: "123 TEST Allée" })).status).toBe(200);
    const response = await call("/v1/shop/orders", { ...EXPORT, school: "学校 TEST" });
    expect(response.status).toBe(400); expect((await response.json<any>()).field).toBe("legalName");
    expect((await call("/v1/shop/orders", { ...EXPORT, school: "学校 TEST", legalName: "TEST Legal" })).status).toBe(200);
  });
});

describe("an invoice never blocks the licence", () => {
  it("issues and e-mails the key without an invoice when invoice settings are unusable", async () => {
    const broken = enabled({ INVOICE_SAC: "" });
    const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const order = await paid(INPUT, broken);
    const row = (await findOrder(env, order.order))!;
    expect(row).toMatchObject({ status: "paid" }); expect(row.key_id).toBeTruthy();
    expect(await findInvoice(env, order.order)).toBeNull();
    await reconcileOrder(broken, order.order, NOW + 10);
    await sendOrderEmail(broken, order.order, NOW + 20);
    expect(mails()).toHaveLength(1); expect(mails()[0]!.body.attachments).toBeUndefined();
    expect(mails()[0]!.body.text).not.toContain("tax invoice");
    expect((await findOrder(env, order.order))!.email_status).toBe("sent");
    expect(error).toHaveBeenCalledWith("Shop invoice issue failed");
    expect(error).toHaveBeenCalledWith("Shop invoice for e-mail failed");
    const status = await call("/v1/shop/status", order, broken);
    expect(await status.json<any>()).toMatchObject({ status: "paid", key: expect.stringMatching(/^CRTR-/) });
  });
  it("still sends the key when the invoice cannot be rendered, and keeps it for the owner", async () => {
    const order = await paid();
    await env.DB.prepare("UPDATE invoices SET buyer_json=json_set(buyer_json,'$.city','TEST \u0100') WHERE order_id=?1")
      .bind(order.order).run();
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    await sendOrderEmail(enabled(), order.order, NOW);
    expect(mails()).toHaveLength(1); expect(mails()[0]!.body.attachments).toBeUndefined();
    expect((await findOrder(env, order.order))!.email_status).toBe("sent");
  });
});
