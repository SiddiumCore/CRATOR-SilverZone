import { EMAIL } from "./contact";
import { bad, object, string } from "./validation";

// GST codes: https://docs.ewaybillgst.gov.in/apidocs/state-code.html (includes 97, Other Territory).
// Current names: https://www.india.gov.in/directory/web-directory/state-uts .
export const INDIA_STATES: Readonly<Record<string, string>> = {
  "Andhra Pradesh": "37", "Arunachal Pradesh": "12", "Assam": "18", "Bihar": "10",
  "Chhattisgarh": "22", "Goa": "30", "Gujarat": "24", "Haryana": "06", "Himachal Pradesh": "02",
  "Jharkhand": "20", "Karnataka": "29", "Kerala": "32", "Madhya Pradesh": "23", "Maharashtra": "27",
  "Manipur": "14", "Meghalaya": "17", "Mizoram": "15", "Nagaland": "13", "Odisha": "21",
  "Punjab": "03", "Rajasthan": "08", "Sikkim": "11", "Tamil Nadu": "33", "Telangana": "36",
  "Tripura": "16", "Uttar Pradesh": "09", "Uttarakhand": "05", "West Bengal": "19",
  "Andaman and Nicobar Islands": "35", "Chandigarh": "04",
  "Dadra and Nagar Haveli and Daman and Diu": "26", "Delhi": "07", "Jammu and Kashmir": "01",
  "Ladakh": "38", "Lakshadweep": "31", "Puducherry": "34", "Other Territory": "97"
};

const CONTROL = /[\u0000-\u001f\u007f-\u009f\ud800-\udfff]/u;
const GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";

export const invoicePrintable = (value: string): boolean => /^[\u0020-\u007e\u00a0-\u00ff]*$/u.test(value);

export function gstinChecksumOk(gstin: string): boolean {
  if (!/^[0-9]{2}[0-9A-Z]{13}$/.test(gstin)) return false;
  let sum = 0;
  for (let i = 0; i < 14; i++) {
    const product = GST_CHARS.indexOf(gstin[i]!) * (i % 2 ? 2 : 1);
    sum += Math.floor(product / 36) + product % 36;
  }
  return GST_CHARS[(36 - sum % 36) % 36] === gstin[14];
}

function text(source: Record<string, unknown>, field: string, min: number, max: number, optional = false): string {
  const value = source[field];
  if (value === undefined && optional) return "";
  if (typeof value !== "string" || value !== value.trim() || CONTROL.test(value)
    || [...value].length < min || [...value].length > max) bad(field);
  return value as string;
}

export function parseShopOrder(value: unknown, inrPricePaise = 3_800_000) {
  const source = object(value);
  const fields = ["school", "name", "email", "phone", "region", "state", "country", "gstin",
    "legalName", "tradeName", "address1", "address2", "city", "pin", "postalCode", "accept"];
  if (Object.keys(source).some(field => !fields.includes(field))) bad("additionalProperties");
  const school = text(source, "school", 2, 80);
  const name = text(source, "name", 2, 80);
  const email = text(source, "email", 1, 254);
  if (!EMAIL.test(email)) bad("email");
  let phone = text(source, "phone", 1, 80).replace(/[ .()-]/g, "");
  if (phone.length > 40) bad("phone");
  const region = string(source, "region", 13);
  if (region !== "india" && region !== "international") bad("region");
  const state = text(source, "state", 1, 80, true);
  const country = text(source, "country", 2, 2, true);
  const gstin = text(source, "gstin", 15, 15, true);
  const legalName = text(source, "legalName", 2, 100, true);
  const tradeName = text(source, "tradeName", 0, 100, true);
  const address1 = text(source, "address1", 3, 100, true);
  const address2 = text(source, "address2", 0, 100, true);
  const city = text(source, "city", 2, 60, true);
  const pin = text(source, "pin", 6, 6, true);
  const postalCode = text(source, "postalCode", 2, 12, true);
  for (const field of ["legalName", "tradeName", "address1", "address2", "city", "postalCode"]) {
    if (typeof source[field] === "string" && !invoicePrintable(source[field] as string)) bad(field);
  }
  if (region === "international" && !legalName && !invoicePrintable(school)) bad("legalName");
  if (region === "india") {
    if (!Object.hasOwn(INDIA_STATES, state)) bad("state");
    if (source.country !== undefined) bad("country");
    if (!/^(?:\+91|0)?[6-9][0-9]{9}$/.test(phone)) bad("phone");
    phone = "+91" + phone.slice(-10);
    if (source.postalCode !== undefined) bad("postalCode");
    if (gstin && (!gstinChecksumOk(gstin) || gstin.slice(0, 2) !== INDIA_STATES[state])) bad("gstin");
    if (gstin && !legalName) bad("legalName");
    if (!gstin && source.tradeName !== undefined) bad("tradeName");
    // Round the GST-inclusive INR price to taxable paise without floating-point boundary drift.
    const taxable = (BigInt(inrPricePaise) * 100n + 59n) / 118n;
    const hasAddress = ["address1", "address2", "city", "pin"].some(field => source[field] !== undefined);
    if (gstin || taxable >= 5_000_000n || hasAddress) {
      if (!address1) bad("address1");
      if (!city) bad("city");
      if (!/^[1-9][0-9]{5}$/.test(pin)) bad("pin");
    }
  } else {
    if (source.state !== undefined) bad("state");
    if (!/^[A-Z]{2}$/.test(country) || country === "IN") bad("country");
    if (!/^\+[1-9][0-9]{7,14}$/.test(phone) || phone.startsWith("+91")) bad("phone");
    for (const field of ["gstin", "tradeName", "pin"]) if (source[field] !== undefined) bad(field);
    if (!address1) bad("address1");
    if (!city) bad("city");
    if (postalCode && !/^[A-Za-z0-9][A-Za-z0-9 -]{1,11}$/.test(postalCode)) bad("postalCode");
  }
  const accept = object(source.accept, "accept");
  if (Object.keys(accept).some(field => !["terms", "privacy", "refund"].includes(field))) bad("accept");
  const versions = ["terms", "privacy", "refund"].map(field => {
    return text(accept, field, 1, 32);
  });
  return { school, name, email, phone, region, state, country, gstin, legalName, tradeName,
    address1, address2, city, pin, postalCode,
    terms: versions[0]!, privacy: versions[1]!, refund: versions[2]! };
}
