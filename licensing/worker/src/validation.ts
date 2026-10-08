import { ApiError } from "./http";
import type { AppInfo, Fingerprint, OsInfo, VmInfo } from "./types";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const HASH = /^[0-9a-f]{32}$/;
const VERSION = /^[0-9]+\.[0-9]+\.[0-9]+$/;

export type JsonObject = Record<string, unknown>;

export function object(value: unknown, field = "body"): JsonObject {
  if (value === null || typeof value !== "object" || Array.isArray(value)) bad(field);
  return value as JsonObject;
}

export function string(
  source: JsonObject,
  field: string,
  max: number,
  options: { min?: number; pattern?: RegExp; optional?: boolean } = {}
): string {
  const value = source[field];
  if (value === undefined && options.optional) return "";
  if (typeof value !== "string" || value.length < (options.min ?? 0) || value.length > max || (options.pattern && !options.pattern.test(value))) bad(field);
  return value as string;
}

export function integer(source: JsonObject, field: string, min: number, max: number, optional = false): number | null {
  const value = source[field];
  if ((value === undefined || value === null) && optional) return null;
  if (!Number.isInteger(value) || (value as number) < min || (value as number) > max) bad(field);
  return value as number;
}

export function boolean(source: JsonObject, field: string, optional = false): boolean {
  const value = source[field];
  if (value === undefined && optional) return false;
  if (typeof value !== "boolean") bad(field);
  return value as boolean;
}

export function uuid(source: JsonObject, field: string): string {
  return string(source, field, 36, { min: 36, pattern: UUID }).toLowerCase();
}

export function fingerprint(source: JsonObject): Fingerprint {
  const fp = object(source.fp, "fp");
  const result: Fingerprint = {
    uuid: string(fp, "uuid", 32, { pattern: /^(?:|[0-9a-f]{32})$/ }),
    disk: string(fp, "disk", 32, { pattern: /^(?:|[0-9a-f]{32})$/ }),
    guid: string(fp, "guid", 32, { pattern: /^(?:|[0-9a-f]{32})$/ }),
    board: string(fp, "board", 32, { pattern: /^(?:|[0-9a-f]{32})$/ })
  };
  if (!Object.values(result).some((part) => part !== "")) bad("fp");
  return result;
}

export function vmInfo(source: JsonObject): VmInfo {
  const vm = object(source.vm, "vm");
  return { is: boolean(vm, "is"), vendor: string(vm, "vendor", 40) };
}

export function appInfo(source: JsonObject): AppInfo {
  const app = object(source.app, "app");
  const platform = string(app, "platform", 9);
  if (platform !== "win-x64" && platform !== "mac-arm64") bad("app.platform");
  return {
    version: string(app, "version", 40, { pattern: VERSION }),
    build: string(app, "build", 40),
    platform
  } as AppInfo;
}

export function osInfo(source: JsonObject): OsInfo {
  const os = object(source.os, "os");
  const name = string(os, "name", 7);
  if (name !== "windows" && name !== "macos") bad("os.name");
  return { name, version: string(os, "version", 40), build: string(os, "build", 40) } as OsInfo;
}

export function fingerprintValue(value: unknown, field = "fp"): Fingerprint {
  const wrapper: JsonObject = { fp: value };
  return fingerprint(wrapper);
}

export function isUuid(value: string): boolean {
  return UUID.test(value);
}

export function isHash(value: string): boolean {
  return HASH.test(value);
}

export function bad(field: string): never {
  throw new ApiError("bad_request", 400, { field });
}
