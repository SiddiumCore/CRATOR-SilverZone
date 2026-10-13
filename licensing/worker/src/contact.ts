import { bad, object, string } from "./validation";

// The free demo's contact form: name, e-mail and mobile number are required; GST and billing details are optional.
// CRATOR checks the same rules before sending (src/licensing/contact.py).
export interface DemoContact {
  name: string;
  email: string;
  phone: string;
  gstin: string;
  billingName: string;
  billingAddress: string;
}

const FIELDS = ["name", "email", "phone", "gstin", "billingName", "billingAddress"];
const CONTROL = /[\u0000-\u001f\u007f-\u009f\ud800-\udfff]/u;
export const EMAIL = /^[^\s@<>()",;:]+@[^\s@<>()",;:]+\.[^\s@<>()",;:]{2,}$/;
export const PHONE = /^\+?[0-9][0-9 ()-]*[0-9]$/;
export const GSTIN = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;

function text(source: Record<string, unknown>, field: string, max: number, required: boolean, lines = false): string {
  const value = string(source, field, max, { optional: !required, min: required ? 1 : 0 });
  const unsafe = lines ? /[\u0000-\u0009\u000b-\u001f\u007f-\u009f\ud800-\udfff]/u : CONTROL;
  if (value !== value.trim() || unsafe.test(value)) bad(`contact.${field}`);
  return value;
}

export function parseContact(value: unknown): DemoContact {
  if (value === undefined) bad("contact");
  const source = object(value, "contact");
  if (Object.keys(source).some((field) => !FIELDS.includes(field))) bad("contact.additionalProperties");
  const contact = {
    name: text(source, "name", 80, true),
    email: text(source, "email", 254, true),
    phone: text(source, "phone", 40, true),
    gstin: text(source, "gstin", 15, false),
    billingName: text(source, "billingName", 80, false),
    billingAddress: text(source, "billingAddress", 300, false, true)
  };
  if (contact.name.length < 2) bad("contact.name");
  if (!EMAIL.test(contact.email)) bad("contact.email");
  const digits = contact.phone.replace(/\D/g, "").length;
  if (!PHONE.test(contact.phone) || digits < 7 || digits > 15) bad("contact.phone");
  if (contact.gstin && !GSTIN.test(contact.gstin)) bad("contact.gstin");
  return contact;
}
