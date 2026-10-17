import { describe, expect, it } from "vitest";
import { gstinChecksumOk, parseShopOrder } from "../src/shop-validation";
import { syntheticGstin } from "./shop-fixtures";

const B2C = { school: "TEST School", name: "TEST Buyer", email: "buyer@example.test", phone: "9876543210",
  region: "india", state: "Delhi", accept: { terms: "v1", privacy: "v1", refund: "v1" } };
const ADDRESS = { address1: "123 Test Road", city: "Test City", pin: "110001" };
const B2B = { ...B2C, ...ADDRESS, gstin: syntheticGstin(), legalName: "TEST Legal" };
const EXPORT = { ...B2C, state: undefined, region: "international", country: "US", phone: "+14155550123",
  address1: "123 Test Road", city: "Test City" };
const contexts: Array<[string, Record<string, unknown>]> = [["B2B", B2B], ["B2C", B2C], ["export", EXPORT]];

describe("GST invoice field contract", () => {
  it.each(["07AALCD5390G1ZF", "29AAICP2912R1ZR", "27AAPFU0939F1ZV"])("accepts supplied checksum %s", gstin => {
    expect(gstinChecksumOk(gstin)).toBe(true);
    const state = { "07": "Delhi", "29": "Karnataka", "27": "Maharashtra" }[gstin.slice(0, 2)]!;
    expect(parseShopOrder({ ...B2B, state, gstin }).gstin).toBe(gstin);
  });
  it.each(["07AALCD5390G1ZE", "07ABCDE1234F1Z5", "07aalcd5390g1zf", "A7AALCD5390G1ZF", "07AALCD5390G1Z",
    "07AALCD5390G1ZFF", "07AALCD5390G1Z!"])("rejects checksum/shape %s", gstin => {
    expect(gstinChecksumOk(gstin)).toBe(false);
    expect(() => parseShopOrder({ ...B2B, gstin })).toThrow();
  });
  it("accepts synthetic non-PAN registration shapes and rejects GST/state mismatch", () => {
    expect(parseShopOrder(B2B).gstin).toBe(syntheticGstin());
    expect(() => parseShopOrder({ ...B2B, gstin: syntheticGstin("29") })).toThrow();
  });
  it.each(contexts)("accepts minimal %s invoice", (_label, source) => {
    expect(parseShopOrder(source).address2).toBe("");
  });
  it.each(["legalName", "address1", "city", "pin"])("requires B2B %s", field => {
    expect(() => parseShopOrder({ ...B2B, [field]: undefined })).toThrow();
  });
  it.each(["tradeName", "address2"])("allows omitted B2B optional %s", field => {
    expect(() => parseShopOrder({ ...B2B, [field]: undefined })).not.toThrow();
  });
  it.each(["address1", "city"])("requires export %s", field => {
    expect(() => parseShopOrder({ ...EXPORT, [field]: undefined })).toThrow();
  });
  it.each(["legalName", "address2", "postalCode"])("allows omitted export %s", field => {
    expect(() => parseShopOrder({ ...EXPORT, [field]: undefined })).not.toThrow();
  });
  it.each([
    ["B2C", B2C, "tradeName", "Test Trade"], ["B2C", B2C, "tradeName", ""],
    ["B2C", B2C, "postalCode", "12345"], ["B2B", B2B, "postalCode", "12345"],
    ["B2B", B2B, "postalCode", ""], ["export", EXPORT, "gstin", syntheticGstin()],
    ["export", EXPORT, "gstin", ""], ["export", EXPORT, "tradeName", "Test Trade"],
    ["export", EXPORT, "tradeName", ""], ["export", EXPORT, "pin", "110001"], ["export", EXPORT, "pin", ""]
  ])("forbids %s %s field %s=%j", (_label, source, field, value) => {
    expect(() => parseShopOrder({ ...source, [field as string]: value })).toThrow();
  });
  it.each(contexts.flatMap(([label, source]) => [
    [label, source, "legalName", 2, 100], [label, { ...source, ...ADDRESS, ...(label === "export" ? { pin: undefined } : {}) },
      "address1", 3, 100],
    [label, { ...source, ...ADDRESS, ...(label === "export" ? { pin: undefined } : {}) }, "address2", 0, 100],
    [label, { ...source, ...ADDRESS, ...(label === "export" ? { pin: undefined } : {}) }, "city", 2, 60],
    ...(label === "B2B" ? [[label, source, "tradeName", 0, 100]] : [])
  ] as Array<[string, Record<string, unknown>, string, number, number]>))(
    "%s %s field %s accepts endpoints and rejects lengths outside %i..%i", (_label, source, field, min, max) => {
      for (const length of [min, max]) expect(() => parseShopOrder({ ...source, [field]: "x".repeat(length) })).not.toThrow();
      if (min) expect(() => parseShopOrder({ ...source, [field]: "x".repeat(min - 1) })).toThrow();
      expect(() => parseShopOrder({ ...source, [field]: "x".repeat(max + 1) })).toThrow();
      expect(() => parseShopOrder({ ...source, [field]: null })).toThrow();
    });
  it.each(["100000", "999999"])("accepts Indian PIN boundary %s", pin => {
    for (const source of [B2B, { ...B2C, ...ADDRESS }]) expect(parseShopOrder({ ...source, pin }).pin).toBe(pin);
  });
  it.each(["", "000000", "099999", "12345", "1234567", "12345A", "１２３４５６"])("rejects Indian PIN %j", pin => {
    for (const source of [B2B, { ...B2C, ...ADDRESS }]) expect(() => parseShopOrder({ ...source, pin })).toThrow();
  });
  it.each(["A1", "09", "AB12 3CD", "A-1", "A12345678901"])("accepts export postal code %s", postalCode => {
    expect(parseShopOrder({ ...EXPORT, postalCode }).postalCode).toBe(postalCode);
  });
  it.each(["", "A", "A123456789012", "-A", "A_B", "A/B", " A1", "A1 ", "A\n1"])("rejects export postal code %j", postalCode => {
    expect(() => parseShopOrder({ ...EXPORT, postalCode })).toThrow();
  });
  it.each([1, 2, 3, 4, 5, 6])("rejects partial B2C address combination %i", mask => {
    const partial = Object.fromEntries(Object.entries(ADDRESS).filter((_entry, i) => mask & (1 << i)));
    expect(() => parseShopOrder({ ...B2C, ...partial })).toThrow();
  });
  it("accepts absent or complete B2C address, and requires the group for address2 alone", () => {
    expect(() => parseShopOrder(B2C)).not.toThrow();
    expect(() => parseShopOrder({ ...B2C, ...ADDRESS, address2: "Test Floor", legalName: "TEST Legal" })).not.toThrow();
    expect(() => parseShopOrder({ ...B2C, address2: "Test Floor" })).toThrow();
  });
  it.each([[5_899_999, false], [5_900_000, true], [5_900_001, true]])(
    "rounds INR price %i to taxable paise and requires address=%s", (price, required) => {
      if (required) expect(() => parseShopOrder(B2C, price)).toThrow();
      else expect(() => parseShopOrder(B2C, price)).not.toThrow();
      expect(() => parseShopOrder({ ...B2C, ...ADDRESS }, price)).not.toThrow();
    });
  it.each(["school", "name", "email", "legalName", "tradeName", "address1", "address2", "city", "pin", "gstin"])(
    "rejects untrimmed, controls and invalid text types in %s", field => {
      for (const value of [" Test", "Test ", "Te\nst", "Te\tst", "Te\u0000st", "Te\u007fst", "Te\u009fst", "Te\ud800st", null, 5]) {
        expect(() => parseShopOrder({ ...B2B, [field]: value })).toThrow();
      }
    });
  it("counts Unicode characters rather than UTF-16 units", () => {
    const parsed = parseShopOrder({ ...B2B, school: "🧪".repeat(80), name: "🧪".repeat(80),
      legalName: "🧪".repeat(100), address1: "🧪".repeat(100), address2: "🧪".repeat(100), city: "🧪".repeat(60) });
    expect([...parsed.legalName]).toHaveLength(100);
    expect(() => parseShopOrder({ ...B2B, legalName: "🧪".repeat(101) })).toThrow();
  });
  it.each(["billingName", "billingAddress", "unknown"])("rejects removed/unknown field %s", field => {
    expect(() => parseShopOrder({ ...B2C, [field]: "Test" })).toThrow();
  });
});
