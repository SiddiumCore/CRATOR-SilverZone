import { ApiError } from "./http";
import { invoiceTextWidth } from "./invoice-fonts";
import { gstinChecksumOk, INDIA_STATES, invoicePrintable } from "./shop-validation";
import type { OrderRow } from "./shop";
import type { Env } from "./types";

export interface InvoiceRow {
  number: string;
  order_id: string;
  fy: string;
  issued_at: number;
  kind: "B2B" | "B2C" | "EXPORT";
  currency: "INR" | "USD";
  total_minor: number;
  taxable_minor: number;
  cgst_minor: number;
  sgst_minor: number;
  igst_minor: number;
  rate_bp: number;
  place_of_supply: string;
  sac: string;
  lut_arn: string;
  seller_json: string;
  buyer_json: string;
  created_at: number;
}

export interface Seller {
  legalName: string; tradeName: string; address: string; gstin: string; stateCode: string; email: string;
}
export interface Buyer {
  name: string; tradeName: string; address1: string; address2: string; city: string; postalCode: string;
  gstin: string; stateCode: string; country: string; countryName: string; paidAt: number;
}

export const EXPORT_ENDORSEMENT = "SUPPLY MEANT FOR EXPORT/SUPPLY TO SEZ UNIT OR SEZ DEVELOPER FOR AUTHORISED "
  + "OPERATIONS UNDER BOND OR LETTER OF UNDERTAKING WITHOUT PAYMENT OF INTEGRATED TAX";

export function sellerConfig(env: Env): Seller {
  const fields = [env.SELLER_LEGAL_NAME, env.SELLER_TRADE_NAME, env.SELLER_ADDRESS,
    env.SELLER_GSTIN, env.SELLER_STATE_CODE, env.SELLER_EMAIL];
  if (fields.some(value => !value?.trim() || value !== value.trim() || value.length > 300 || !invoicePrintable(value))
    || !gstinChecksumOk(env.SELLER_GSTIN!) || env.SELLER_GSTIN!.slice(0, 2) !== env.SELLER_STATE_CODE
    || !Object.values(INDIA_STATES).includes(env.SELLER_STATE_CODE!)
    || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(env.SELLER_EMAIL!)
    || !/^\d{4,8}$/.test(env.INVOICE_SAC ?? "") || !/^[A-Z]{1,4}$/.test(env.INVOICE_PREFIX ?? "")
    || (env.INVOICE_LUT_ARN && (!invoicePrintable(env.INVOICE_LUT_ARN) || env.INVOICE_LUT_ARN.length > 100
      || env.INVOICE_LUT_ARN !== env.INVOICE_LUT_ARN.trim()))) {
    throw new ApiError("unavailable", 503);
  }
  return { legalName: env.SELLER_LEGAL_NAME!, tradeName: env.SELLER_TRADE_NAME!, address: env.SELLER_ADDRESS!,
    gstin: env.SELLER_GSTIN!, stateCode: env.SELLER_STATE_CODE!, email: env.SELLER_EMAIL! };
}

export function financialYear(paidAt: number): string {
  const date = new Date((paidAt + 19800) * 1000);
  const start = date.getUTCFullYear() - (date.getUTCMonth() < 3 ? 1 : 0);
  return `${String(start % 100).padStart(2, "0")}-${String((start + 1) % 100).padStart(2, "0")}`;
}

export function invoiceTax(total: number, sameState: boolean, exporting = false) {
  if (!Number.isSafeInteger(total) || total <= 0) throw new Error("Invalid invoice total");
  const taxable = exporting ? total : Number((BigInt(total) * 100n + 59n) / 118n);
  const tax = total - taxable;
  const cgst = sameState ? Math.floor(tax / 2) : 0;
  return { total_minor: total, taxable_minor: taxable, cgst_minor: cgst,
    sgst_minor: sameState ? tax - cgst : 0, igst_minor: sameState ? 0 : tax, rate_bp: exporting ? 0 : 1800 };
}

export const findInvoice = (env: Env, order: string): Promise<InvoiceRow | null> =>
  env.DB.prepare("SELECT * FROM invoices WHERE order_id=?1").bind(order).first<InvoiceRow>();

function buyerSnapshot(order: OrderRow, kind: InvoiceRow["kind"]): Buyer {
  const countryName = kind === "EXPORT"
    ? new Intl.DisplayNames(["en"], { type: "region" }).of(order.country)!.replace(/[\u2018\u2019]/g, "'") : "India";
  const buyer = { name: kind === "B2C" ? order.customer_school
    : order.customer_legal_name || order.customer_school, tradeName: order.customer_trade_name,
    address1: order.customer_address1, address2: order.customer_address2, city: order.customer_city,
    postalCode: order.customer_postal_code, gstin: order.customer_gstin,
    stateCode: kind === "B2B" ? order.customer_gstin.slice(0, 2) : INDIA_STATES[order.state] ?? "",
    country: order.country, countryName, paidAt: order.paid_at! };
  if (Object.entries(buyer).some(([field, value]) => !(kind === "B2C" && field === "name")
    && typeof value === "string" && !invoicePrintable(value))) {
    throw new ApiError("invoice_fields_invalid", 409);
  }
  return buyer;
}

export async function issueInvoice(env: Env, order: OrderRow, now: number, actor = "shop"): Promise<InvoiceRow | null> {
  if (env.INVOICES_ON !== "true") return null;
  const existing = await findInvoice(env, order.id);
  if (existing) return existing;
  if (order.status !== "paid" || !order.key_id || order.paid_at === null) return null;
  if (order.region === "international" && !env.INVOICE_LUT_ARN?.trim()) return null;
  const seller = sellerConfig(env);
  const kind = order.region === "international" ? "EXPORT" : order.customer_gstin ? "B2B" : "B2C";
  const buyer = buyerSnapshot(order, kind);
  const fy = financialYear(order.paid_at);
  const tax = invoiceTax(order.amount_minor, buyer.stateCode === seller.stateCode, kind === "EXPORT");
  // An INSERT failure (including the 16-character CHECK) rolls the counter back with the whole D1 batch.
  await env.DB.batch([
    env.DB.prepare("INSERT OR IGNORE INTO invoice_counters(fy,last) VALUES(?1,0)").bind(fy),
    env.DB.prepare(`UPDATE invoice_counters SET last=last+1 WHERE fy=?1
      AND NOT EXISTS(SELECT 1 FROM invoices WHERE order_id=?2)
      AND EXISTS(SELECT 1 FROM orders WHERE id=?2 AND status='paid' AND key_id IS NOT NULL)`)
      .bind(fy, order.id),
    env.DB.prepare(`INSERT INTO invoices(number,order_id,fy,issued_at,kind,currency,total_minor,taxable_minor,
      cgst_minor,sgst_minor,igst_minor,rate_bp,place_of_supply,sac,lut_arn,seller_json,buyer_json,created_at)
      SELECT ?1||'/'||fy||'/'||printf('%04d',last),?2,fy,?3,?4,?5,?6,?7,?8,?9,?10,?11,?12,?13,?14,?15,?16,?3
      FROM invoice_counters WHERE fy=?17 AND changes()=1`)
      .bind(env.INVOICE_PREFIX!, order.id, now, kind, order.currency, tax.total_minor, tax.taxable_minor,
        tax.cgst_minor, tax.sgst_minor, tax.igst_minor, tax.rate_bp,
        kind === "EXPORT" ? order.country : buyer.stateCode, env.INVOICE_SAC!,
        kind === "EXPORT" ? env.INVOICE_LUT_ARN! : "", JSON.stringify(seller), JSON.stringify(buyer), fy),
    env.DB.prepare(`INSERT INTO audit(actor,action,target_id,at,changes_json)
      SELECT ?1,'invoice.issue',?2,?3,json_object('number',number) FROM invoices
      WHERE order_id=?2 AND changes()=1`).bind(actor, order.id, now)
  ]);
  return findInvoice(env, order.id);
}

export function invoiceMoney(minor: number, currency: string): string {
  const value = BigInt(minor);
  const whole = String(value / 100n);
  const grouped = currency === "INR" && whole.length > 3
    ? whole.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + whole.slice(-3) : whole;
  return `${currency} ${grouped}.${String(value % 100n).padStart(2, "0")}`;
}

export const istDate = (at: number): string => new Date((at + 19800) * 1000).toISOString().slice(0, 10) + " IST";
export const stateLabel = (code: string): string =>
  `${Object.entries(INDIA_STATES).find(([, value]) => value === code)?.[0] ?? code} (${code})`;
export const invoiceFilename = (invoice: InvoiceRow): string => invoice.number.replace(/\//g, "-") + ".pdf";

export function invoiceAmountWords(minor: number, currency: string): string {
  if (!Number.isSafeInteger(minor) || minor < 0) throw new Error("Invalid invoice total");
  const units = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
    "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"];
  const tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"];
  const scales: Array<[number, string]> = currency === "INR"
    ? [[10000000, "Crore"], [100000, "Lakh"], [1000, "Thousand"], [100, "Hundred"]]
    : [[1e12, "Trillion"], [1e9, "Billion"], [1e6, "Million"], [1000, "Thousand"], [100, "Hundred"]];
  const words = (value: number): string => {
    for (const [scale, label] of scales) {
      if (value >= scale) return `${words(Math.floor(value / scale))} ${label}`
        + (value % scale ? ` ${words(value % scale)}` : "");
    }
    if (value < 20) return units[value]!;
    return tens[Math.floor(value / 10)]! + (value % 10 ? `-${units[value % 10]}` : "");
  };
  const fraction = minor % 100;
  return `${currency === "INR" ? "Indian Rupees" : "US Dollars"} ${words(Math.floor(minor / 100))}`
    + (fraction ? ` and ${words(fraction)} ${currency === "INR" ? "Paise" : fraction === 1 ? "Cent" : "Cents"}` : "")
    + " Only";
}

// A single uncompressed page and two built-in fonts: no font embedding, images, layout engine or dependencies.
export function invoicePdf(invoice: InvoiceRow): Uint8Array<ArrayBuffer> {
  const seller = JSON.parse(invoice.seller_json) as Seller;
  const buyer = JSON.parse(invoice.buyer_json) as Buyer;
  for (const [field, value] of [...Object.entries(seller), ...Object.entries(buyer)]) {
    if (typeof value === "string" && !(invoice.kind === "B2C" && field === "name") && !invoicePrintable(value)) {
      throw new Error("Non-printable invoice text");
    }
  }
  for (const value of [invoice.number, invoice.order_id, invoice.sac, invoice.lut_arn, invoice.place_of_supply]) {
    if (!invoicePrintable(value)) throw new Error("Non-printable invoice text");
  }
  const money = (value: number) => invoiceMoney(value, invoice.currency);
  // The dash is WinAnsi byte 150; buyer/seller inputs remain printable Latin-1.
  const dash = "\x96";
  const left = 36, right = 559, width = right - left, contentBottom = 756;
  let stream = "";
  const fit = (top: number, height: number) => {
    if (top < 36 || top + height > contentBottom) throw new Error("Invoice exceeds one page");
  };
  const wrap = (value: string, available: number, size: number, bold = false): string[] => {
    value = value.trim().replace(/ +/g, " ");
    if (!value) return [];
    const lines: string[] = [];
    let start = 0, lastSpace = -1, advance = 0;
    for (let index = 0; index < value.length; index++) {
      advance += invoiceTextWidth(value[index]!, size, bold);
      if (advance > available + 0.001) {
        const end = lastSpace >= start ? lastSpace : index;
        if (end === start || lines.length >= 65) throw new Error("Invoice exceeds one page");
        lines.push(value.slice(start, end));
        start = end + (value[end] === " " ? 1 : 0);
        index = start - 1; lastSpace = -1; advance = 0;
      } else if (value[index] === " ") lastSpace = index;
    }
    if (start < value.length) lines.push(value.slice(start));
    return lines;
  };
  const text = (value: string, x: number, top: number, available: number, size = 9, bold = false,
    alignRight = false, footer = false) => {
    if (!value.trim()) return;
    const measured = invoiceTextWidth(value, size, bold);
    if (measured > available + 0.001 || x < left || x + available > right + 0.001) {
      throw new Error("Invoice text exceeds its cell");
    }
    if (!footer) fit(top, size * 1.25);
    const position = alignRight ? x + available - measured : x;
    stream += `0.12 g BT /${bold ? "F2" : "F1"} ${size} Tf 1 0 0 1 ${position.toFixed(2)} `
      + `${(842 - top - size).toFixed(2)} Tm (${value.replace(/[\\()]/g, "\\$&")}) Tj ET\n`;
  };
  const block = (value: string, x: number, top: number, available: number, size = 9, bold = false) => {
    const lines = wrap(value, available, size, bold);
    for (const line of lines) { text(line, x, top, available, size, bold); top += size + 3; }
    return top;
  };
  const rule = (top: number, x = left, end = right) => {
    stream += `0.65 G 0.5 w ${x} ${(842 - top).toFixed(2)} m ${end} ${(842 - top).toFixed(2)} l S\n`;
  };
  const box = (x: number, top: number, w: number, h: number, fill = false) => {
    fit(top, h);
    stream += `${fill ? "0.94 g" : "0.65 G 0.5 w"} ${x} ${(842 - top - h).toFixed(2)} ${w} ${h} re `
      + `${fill ? "f" : "S"}\n`;
  };

  const exporting = invoice.kind === "EXPORT";
  const title = exporting ? `TAX INVOICE ${dash} EXPORT OF SERVICES` : "TAX INVOICE";
  text(title, left, 38, 408, exporting ? 15 : 21, true);
  text("ORIGINAL FOR RECIPIENT", 452, 39, 107, 7, false, true);
  rule(72);

  let sellerTop = block(seller.legalName, left, 88, 250, 10, true);
  for (const line of [`Trading as ${seller.tradeName}`, seller.address, `GSTIN: ${seller.gstin}`,
    `State: ${stateLabel(seller.stateCode)}`, `E-mail: ${seller.email}`]) {
    sellerTop = block(line, left, sellerTop, 250);
  }
  let detailsTop = 88;
  for (const [label, value] of [["Invoice no.", invoice.number], ["Invoice date", istDate(invoice.issued_at)],
    ["Place of supply", exporting ? `Outside India - ${buyer.countryName}` : stateLabel(invoice.place_of_supply)],
    ["Reverse charge", "No"], ["Order reference", invoice.order_id], ["Payment date", istDate(buyer.paidAt)]]) {
    const labelEnd = block(label + ":", 310, detailsTop, 78, 8, true);
    const valueEnd = block(value!, 398, detailsTop, 161, 8.5);
    detailsTop = Math.max(labelEnd, valueEnd) + 4;
  }
  let top = Math.max(sellerTop, detailsTop) + 18;
  rule(top - 7);
  top = block("BILL TO", left, top, width, 8, true) + 5;
  top = block(invoicePrintable(buyer.name) ? buyer.name : "", left, top, 330, 10, true);
  const recipient = invoice.kind === "B2C" ? [buyer.stateCode ? `State: ${stateLabel(buyer.stateCode)}` : ""]
    : [invoice.kind === "B2B" ? buyer.tradeName : "", buyer.address1, buyer.address2,
      [buyer.city, buyer.postalCode].filter(Boolean).join(exporting ? " " : ` ${dash} `),
      invoice.kind === "B2B" && buyer.gstin ? `GSTIN: ${buyer.gstin}` : "",
      exporting ? buyer.countryName : buyer.stateCode ? `State: ${stateLabel(buyer.stateCode)}` : ""];
  for (const line of recipient.filter(line => line.trim())) top = block(line, left, top, 330);
  top += 18;

  const taxes: Array<[string, number]> = exporting ? [["IGST: Nil (zero-rated, LUT)", invoice.igst_minor]]
    : invoice.place_of_supply === seller.stateCode ? [["CGST 9%", invoice.cgst_minor], ["SGST 9%", invoice.sgst_minor]]
      : [["IGST 18%", invoice.igst_minor]];
  const numericWidth = (label: string, value: string) => Math.max(invoiceTextWidth(label, 8, true),
    invoiceTextWidth(value, 8)) + 12;
  const columns = [
    { label: "SAC", value: invoice.sac, width: Math.max(42, numericWidth("SAC", invoice.sac)), numeric: true },
    { label: "Qty", value: "1", width: 29, numeric: true },
    { label: "Taxable value", value: money(invoice.taxable_minor),
      width: numericWidth("Taxable value", money(invoice.taxable_minor)), numeric: true },
    ...taxes.map(([label, value]) => ({ label, value: money(value),
      width: exporting ? 100 : numericWidth(label, money(value)), numeric: true })),
    { label: "Amount", value: money(invoice.total_minor), width: numericWidth("Amount", money(invoice.total_minor)),
      numeric: true }
  ];
  const descriptionWidth = width - columns.reduce((sum, column) => sum + column.width, 0);
  if (descriptionWidth < 100) throw new Error("Invoice text exceeds its cell");
  const table = [{ label: "Description", value: `CRATOR OMR software licence ${dash} one PC, lifetime, with 1 year of updates`,
    width: descriptionWidth, numeric: false }, ...columns];
  const headerLines = table.map(column => wrap(column.label, column.width - 12, 8, true));
  const headerHeight = Math.max(...headerLines.map(lines => lines.length)) * 11 + 14;
  const bodyLines = table.map(column => wrap(column.value, column.width - 12, 8));
  const bodyHeight = Math.max(...bodyLines.map(lines => lines.length)) * 11 + 18;
  box(left, top, width, headerHeight, true);
  rule(top);
  let x = left;
  for (const [index, column] of table.entries()) {
    for (const [line, value] of headerLines[index]!.entries()) {
      text(value, x + 6, top + 7 + line * 11, column.width - 12, 8, true, column.numeric);
    }
    for (const [line, value] of bodyLines[index]!.entries()) {
      text(value, x + 6, top + headerHeight + 9 + line * 11, column.width - 12, 8, false, column.numeric);
    }
    if (x > left) {
      stream += `0.8 G 0.35 w ${x.toFixed(2)} ${(842 - top).toFixed(2)} m ${x.toFixed(2)} `
        + `${(842 - top - headerHeight - bodyHeight).toFixed(2)} l S\n`;
    }
    x += column.width;
  }
  rule(top + headerHeight);
  top += headerHeight + bodyHeight;
  rule(top);
  top += 16;
  for (const [label, value] of [["Taxable value", invoice.taxable_minor], ...taxes] as Array<[string, number]>) {
    const end = block(label, 315, top, 125, 8.5);
    text(money(value), 443, top, 110, 9, false, true);
    top = Math.max(top + 17, end + 3);
  }
  rule(top, 309);
  top += 8;
  text("Total", 315, top, 67, 12, true);
  text(money(invoice.total_minor), 386, top, 167, 12, true, true);
  top += 34;
  top = block("Amount in words:", left, top, width, 8, true) + 3;
  top = block(invoiceAmountWords(invoice.total_minor, invoice.currency), left, top, width, 10);

  if (exporting) {
    top += 17;
    const endorsement = wrap(EXPORT_ENDORSEMENT, width - 20, 8);
    const lut = wrap(`LUT ARN: ${invoice.lut_arn}`, width - 20, 8, true);
    const height = (endorsement.length + lut.length) * 11 + 25;
    box(left, top, width, height);
    let inside = top + 10;
    for (const line of endorsement) { text(line, left + 10, inside, width - 20, 8); inside += 11; }
    inside += 5;
    for (const line of lut) { text(line, left + 10, inside, width - 20, 8, true); inside += 11; }
    top += height;
  }
  fit(top, 0);
  const questions = wrap(`Questions: ${seller.email}`, width, 8);
  if (questions.length > 2) throw new Error("Invoice exceeds one page");
  rule(770);
  text("This is a computer-generated invoice.", left, 780, width, 8, false, false, true);
  for (const [index, line] of questions.entries()) text(line, left, 792 + index * 11, width, 8, false, false, true);
  const objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    `<< /Length ${stream.length} >>\nstream\n${stream}endstream`];
  let pdf = "%PDF-1.4\n";
  const offsets = [0];
  for (const [index, body] of objects.entries()) {
    offsets.push(pdf.length); pdf += `${index + 1} 0 obj\n${body}\nendobj\n`;
  }
  const xref = pdf.length;
  pdf += `xref\n0 7\n0000000000 65535 f \n` + offsets.slice(1).map(offset =>
    `${String(offset).padStart(10, "0")} 00000 n \n`).join("")
    + `trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  // Every character is one WinAnsi/Latin-1 byte. TextEncoder would corrupt offsets for accented names.
  return Uint8Array.from(pdf, char => char.charCodeAt(0));
}

export function invoiceResponse(invoice: InvoiceRow): Response {
  return new Response(invoicePdf(invoice), { headers: { "Content-Type": "application/pdf",
    "Content-Disposition": `attachment; filename="${invoiceFilename(invoice)}"`, "Cache-Control": "no-store" } });
}
