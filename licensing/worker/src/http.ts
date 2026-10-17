import type { Env } from "./types";

export const ERROR_MESSAGES: Record<string, string> = {
  bad_request: "The request is not valid.",
  key_format: "Check the licence key and try again.",
  key_not_found: "This licence key was not found.",
  key_paused: "This licence is paused. Please contact CRATOR support.",
  key_revoked: "This licence has been cancelled. Please contact CRATOR support.",
  key_expired: "This licence has expired. Please contact CRATOR support.",
  release_first: "This licence is active on another PC. On that PC, open Settings → Licence → Move this licence to another PC, then activate here. If that PC no longer works, contact us.",
  no_seats: "All PCs for this licence are already in use.",
  no_moves_left: "No licence moves are left for this year.",
  not_activated: "CRATOR is not activated on this PC.",
  not_allowed: "This action is not allowed for this licence.",
  demo_used_on_pc: "This PC has already used its free demo. Buy CRATOR or contact us if you need more time.",
  demo_busy: "Free demos are busy right now. Please try again later, or contact us.",
  demo_ended: "This CRATOR demo has ended.",
  no_scans_left: "This demo does not have enough scans left.",
  count_too_large: "The requested batch is too large.",
  ticket_not_found: "This demo batch ticket was not found.",
  ticket_mismatch: "This demo batch ticket does not match this PC or run.",
  seal_mismatch: "This demo batch was already completed with different details.",
  rate_limited: "Too many requests. Please wait and try again.",
  payload_too_large: "The request is too large.",
  server_error: "The licence server could not complete the request. Please try again.",
  unavailable: "This service is temporarily unavailable.",
  shop_closed: "The shop is temporarily closed.",
  payment_unavailable: "The payment service could not complete the request. Please try again.",
  order_not_found: "This order was not found.",
  invoice_not_found: "No invoice is available for this order yet.",
  invoice_fields_invalid: "The billing details need review before an invoice can be issued.",
  invoice_unavailable: "Enable invoicing and confirm the seller details and LUT before issuing this invoice.",
  unauthorized: "Sign in to continue.",
  forbidden: "You do not have permission for this action.",
  not_found: "The requested item was not found."
};

export class ApiError extends Error {
  constructor(
    public readonly code: string,
    public readonly status: number,
    public readonly extra: Record<string, unknown> = {},
    message?: string
  ) {
    super(message ?? ERROR_MESSAGES[code] ?? ERROR_MESSAGES.server_error);
  }
}

export function json(data: unknown, status = 200, headers?: HeadersInit): Response {
  const out = new Headers(headers);
  out.set("Content-Type", "application/json; charset=utf-8");
  out.set("Cache-Control", "no-store");
  return new Response(JSON.stringify(data), { status, headers: out });
}

// SQL already encoded this JSON; avoid parsing and serializing aggregate documents again.
export function jsonText(body: string): Response {
  return new Response(body, { headers: {
    "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"
  } });
}

export function errorResponse(error: unknown): Response {
  if (error instanceof ApiError) {
    return json({ error: error.code, message: error.message, ...error.extra }, error.status);
  }
  // Database/fetch exceptions can include request values. Keep logs free of secrets.
  console.error("Unhandled licence worker error");
  return json({ error: "server_error", message: ERROR_MESSAGES.server_error }, 500);
}

const jsonBodies = new WeakMap<Request, { value: unknown; length: number }>();

export async function readJson(request: Request, limit = 16 * 1024): Promise<unknown> {
  const cached = jsonBodies.get(request);
  if (cached) {
    if (cached.length > limit) throw new ApiError("payload_too_large", 413);
    return cached.value;
  }
  const declared = request.headers.get("Content-Length");
  if (declared !== null && Number(declared) > limit) {
    throw new ApiError("payload_too_large", 413);
  }
  const reader = request.body?.getReader();
  if (!reader) throw new ApiError("bad_request", 400);
  const chunks: Uint8Array[] = [];
  let length = 0;
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      length += chunk.value.byteLength;
      if (length > limit) {
        await reader.cancel();
        throw new ApiError("payload_too_large", 413);
      }
      chunks.push(chunk.value);
    }
  } finally {
    reader.releaseLock();
  }
  const bytes = new Uint8Array(length);
  let offset = 0;
  for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
  if (bytes.byteLength === 0) throw new ApiError("bad_request", 400);
  try {
    const value: unknown = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
    jsonBodies.set(request, { value, length });
    return value;
  } catch {
    throw new ApiError("bad_request", 400, { field: "body" });
  }
}

export function nowSeconds(request: Request, env: Env): number {
  if (env.ENVIRONMENT === "test" || env.ENVIRONMENT === "dev") {
    const raw = request.headers.get("X-Test-Now");
    if (raw && /^[0-9]{1,12}$/.test(raw)) return Number(raw);
  }
  return Math.floor(Date.now() / 1000);
}

export function requireSiteOrigin(request: Request, env: Env): void {
  const origin = request.headers.get("Origin");
  if (origin !== null && origin !== env.SITE_ORIGIN) throw new ApiError("not_allowed", 403);
}

export function withSiteCors(response: Response, request: Request, env: Env): Response {
  if (request.headers.get("Origin") !== env.SITE_ORIGIN) return response;
  const headers = new Headers(response.headers);
  headers.set("Access-Control-Allow-Origin", env.SITE_ORIGIN);
  headers.set("Access-Control-Allow-Methods", "POST, OPTIONS");
  headers.set("Access-Control-Allow-Headers", "Content-Type");
  headers.set("Vary", "Origin");
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
}

export function sitePreflight(request: Request, env: Env): Response {
  requireSiteOrigin(request, env);
  return withSiteCors(json({ ok: true }), request, env);
}
