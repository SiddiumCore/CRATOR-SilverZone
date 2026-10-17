import { parseContact } from "./contact";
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

export function parseShopOrder(value: unknown) {
  const source = object(value);
  const fields = ["school", "name", "email", "phone", "region", "state", "country", "gstin",
    "billingName", "billingAddress", "accept"];
  if (Object.keys(source).some(field => !fields.includes(field))) bad("additionalProperties");
  const school = string(source, "school", 80, { min: 2 });
  if (school !== school.trim() || /[\u0000-\u001f\u007f-\u009f\ud800-\udfff]/u.test(school)) bad("school");
  const contactSource = Object.fromEntries(["name", "email", "phone", "gstin", "billingName", "billingAddress"]
    .filter(field => source[field] !== undefined).map(field => [field, source[field]]));
  if (typeof contactSource.phone === "string") contactSource.phone = contactSource.phone.replace(/[ .()-]/g, "");
  const contact = parseContact(contactSource);
  const region = string(source, "region", 13);
  if (region !== "india" && region !== "international") bad("region");
  const state = string(source, "state", 80, { optional: true });
  const country = string(source, "country", 2, { optional: true });
  if (region === "india") {
    if (!Object.hasOwn(INDIA_STATES, state)) bad("state");
    if (source.country !== undefined) bad("country");
    if (!/^(?:\+91|0)?[6-9][0-9]{9}$/.test(contact.phone)) bad("phone");
    contact.phone = "+91" + contact.phone.slice(-10);
    if (contact.gstin && contact.gstin.slice(0, 2) !== INDIA_STATES[state]) bad("gstin");
  } else {
    if (source.state !== undefined) bad("state");
    if (!/^[A-Z]{2}$/.test(country) || country === "IN") bad("country");
    if (!/^\+[1-9][0-9]{7,14}$/.test(contact.phone) || contact.phone.startsWith("+91")) bad("phone");
    if (contact.gstin) bad("gstin");
  }
  const accept = object(source.accept, "accept");
  if (Object.keys(accept).some(field => !["terms", "privacy", "refund"].includes(field))) bad("accept");
  const versions = ["terms", "privacy", "refund"].map(field => {
    const version = string(accept, field, 32, { min: 1 });
    if (version !== version.trim() || /[\u0000-\u001f\u007f-\u009f\ud800-\udfff]/u.test(version)) bad(`accept.${field}`);
    return version;
  });
  return { school, ...contact, region, state, country,
    terms: versions[0]!, privacy: versions[1]!, refund: versions[2]! };
}
