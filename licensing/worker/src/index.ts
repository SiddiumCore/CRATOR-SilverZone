import { authenticateAdmin, enforceAdminRoute } from "./auth";
import { handleAdmin } from "./admin";
import { cleanup } from "./db";
import { ApiError, errorResponse, nowSeconds, requireSiteOrigin, sitePreflight, withSiteCors } from "./http";
import { activate, deactivate, demoRequest, offlineActivate, renew, seal, telemetry, ticket } from "./public";
import type { Env } from "./types";
import { panelHeaders, servePanel } from "./panel";

function requireJsonContentType(request: Request): void {
  if (!["POST", "PUT", "PATCH"].includes(request.method)) return;
  const type = request.headers.get("Content-Type")?.split(";", 1)[0]?.trim().toLowerCase();
  if (type !== "application/json") throw new ApiError("bad_request", 400, { field: "contentType" });
}

function requireSecrets(env: Env): void {
  if (!env.SIGNING_KEYS?.trim() || !env.KEY_PEPPER?.trim() || !env.KEY_ENC_KEY?.trim()) {
    throw new ApiError("unavailable", 503);
  }
}

async function route(request: Request, env: Env): Promise<Response> {
  requireSecrets(env);
  const url = new URL(request.url);
  const path = url.pathname;
  const websiteRoute = path === "/v1/offline/activate" || path === "/v1/demo-request";
  if (request.method === "OPTIONS" && websiteRoute) return sitePreflight(request, env);
  const now = nowSeconds(request, env);

  if (path.startsWith("/admin/api/")) {
    const principal = await authenticateAdmin(request, env, now);
    enforceAdminRoute(principal, request);
    requireJsonContentType(request);
    return handleAdmin(request, env, principal, now);
  }
  if (url.hostname.toLowerCase() === env.ADMIN_HOST.toLowerCase() && !path.startsWith("/v1/")) {
    return servePanel(request, env, now);
  }
  const publicRoutes = ["/v1/activate", "/v1/renew", "/v1/deactivate", "/v1/demo/ticket", "/v1/demo/seal",
    "/v1/telemetry", "/v1/offline/activate", "/v1/demo-request"];
  if (request.method !== "POST" || !publicRoutes.includes(path)) throw new ApiError("not_found", 404);
  requireJsonContentType(request);
  if (request.method === "POST" && path === "/v1/activate") return activate(request, env, now);
  if (request.method === "POST" && path === "/v1/renew") return renew(request, env, now);
  if (request.method === "POST" && path === "/v1/deactivate") return deactivate(request, env, now);
  if (request.method === "POST" && path === "/v1/demo/ticket") return ticket(request, env, now);
  if (request.method === "POST" && path === "/v1/demo/seal") return seal(request, env, now);
  if (request.method === "POST" && path === "/v1/telemetry") return telemetry(request, env, now);
  if (request.method === "POST" && path === "/v1/offline/activate") {
    requireSiteOrigin(request, env);
    return withSiteCors(await offlineActivate(request, env, now), request, env);
  }
  if (request.method === "POST" && path === "/v1/demo-request") {
    requireSiteOrigin(request, env);
    return withSiteCors(await demoRequest(request, env, now), request, env);
  }
  throw new ApiError("not_found", 404);
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    try {
      const response = await route(request, env);
      return new URL(request.url).hostname.toLowerCase() === env.ADMIN_HOST.toLowerCase() ? panelHeaders(response) : response;
    } catch (error) {
      let response = errorResponse(error);
      if (new URL(request.url).hostname.toLowerCase() === env.ADMIN_HOST.toLowerCase()) response = panelHeaders(response);
      const path = new URL(request.url).pathname;
      return path === "/v1/offline/activate" || path === "/v1/demo-request"
        ? withSiteCors(response, request, env)
        : response;
    }
  },

  async scheduled(_controller: ScheduledController, env: Env, _ctx: ExecutionContext): Promise<void> {
    await cleanup(env, Math.floor(Date.now() / 1000));
  }
} satisfies ExportedHandler<Env>;

export { route };
