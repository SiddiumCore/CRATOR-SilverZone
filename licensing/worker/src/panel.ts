import { authenticateAdmin, enforceAdminRoute } from "./auth";
import { ApiError } from "./http";
import type { Env } from "./types";

export function panelHeaders(response: Response): Response {
  const headers = new Headers(response.headers);
  const policy = [
    "default-src 'self'", "script-src 'self'", "style-src 'self'", "img-src 'self'",
    "font-src 'self'", "connect-src 'self'", "object-src 'none'", "base-uri 'none'",
    "form-action 'self'", "frame-ancestors 'none'"
  ];
  headers.set("Content-Security-Policy", policy.join("; "));
  headers.set("X-Content-Type-Options", "nosniff");
  headers.set("Referrer-Policy", "no-referrer");
  headers.set("Cache-Control", "no-store");
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
}

export async function servePanel(request: Request, env: Env, now: number): Promise<Response> {
  const principal = await authenticateAdmin(request, env, now);
  enforceAdminRoute(principal, request);
  if (request.method !== "GET" && request.method !== "HEAD") throw new ApiError("not_found", 404);
  const url = new URL(request.url);
  if (url.pathname === "/" || url.pathname === "/admin" || url.pathname === "/admin/") url.pathname = "/index.html";
  const response = await env.ASSETS.fetch(new Request(url, request));
  if (request.method === "GET" && response.ok && response.headers.get("Content-Type")?.includes("text/html")) {
    return new HTMLRewriter().on("#owner-name", {
      element(element) { element.setInnerContent(principal.actor); }
    }).transform(response);
  }
  return response;
}
