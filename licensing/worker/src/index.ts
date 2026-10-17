import { authenticateAdmin, enforceAdminRoute } from "./auth";
import { handleAdmin } from "./admin";
import { cleanup } from "./db";
import { ApiError, errorResponse, nowSeconds, readJson, requireSiteOrigin, sitePreflight, withSiteCors } from "./http";
import { object } from "./validation";
import { activate, deactivate, startDemo, offlineActivate, renew, seal, telemetry, ticket } from "./public";
import type { Env } from "./types";
import { panelHeaders, servePanel } from "./panel";
import { cashfreeWebhook, createOrder, orderInvoice, orderStatus, requireShop, shopCron } from "./shop";
import { handleShopAdmin } from "./shop-admin";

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

async function route(request: Request, env: Env, ctx?: ExecutionContext): Promise<Response> {
  requireSecrets(env);
  const url = new URL(request.url);
  const path = url.pathname;
  const shopWebsiteRoute = ["/v1/shop/orders", "/v1/shop/status", "/v1/shop/invoice"].includes(path);
  const shopCorsEnv = { ...env, SITE_ORIGIN: env.SHOP_SITE_ORIGIN ?? "" };
  if (shopWebsiteRoute || path === "/v1/shop/cashfree") {
    requireShop(env);
    if (shopWebsiteRoute && request.method === "OPTIONS") return sitePreflight(request, shopCorsEnv);
    if (request.method !== "POST") throw new ApiError("not_found", 404);
    const now = nowSeconds(request, env);
    if (path === "/v1/shop/cashfree") return cashfreeWebhook(request, env, now, ctx);
    requireSiteOrigin(request, shopCorsEnv);
    requireJsonContentType(request);
    const response = path === "/v1/shop/orders" ? await createOrder(request, env, now)
      : path === "/v1/shop/invoice" ? await orderInvoice(request, env, now) : await orderStatus(request, env, now, ctx);
    return withSiteCors(response, request, shopCorsEnv);
  }
  const websiteRoute = path === "/v1/offline/activate";
  if (request.method === "OPTIONS" && websiteRoute) return sitePreflight(request, env);
  const now = nowSeconds(request, env);

  if (path.startsWith("/admin/api/")) {
    const principal = await authenticateAdmin(request, env, now);
    enforceAdminRoute(principal, request);
    requireJsonContentType(request);
    if (["/admin/api/orders", "/admin/api/invoices"].includes(path)
      || path.startsWith("/admin/api/orders/") || path.startsWith("/admin/api/invoices/")) {
      if (["POST", "PUT", "PATCH"].includes(request.method)) {
        object(await readJson(request));
      }
      return handleShopAdmin(request, env, principal, now);
    }
    return handleAdmin(request, env, principal, now);
  }
  if (url.hostname.toLowerCase() === env.ADMIN_HOST.toLowerCase() && !path.startsWith("/v1/")) {
    return servePanel(request, env, now);
  }
  const publicRoutes = ["/v1/activate", "/v1/renew", "/v1/deactivate", "/v1/demo/ticket", "/v1/demo/seal",
    "/v1/telemetry", "/v1/offline/activate", "/v1/demo/start"];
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
  if (path === "/v1/demo/start") return startDemo(request, env, now);
  throw new ApiError("not_found", 404);
}

export default {
  async fetch(request: Request, env: Env, ctx?: ExecutionContext): Promise<Response> {
    try {
      const response = await route(request, env, ctx);
      return new URL(request.url).hostname.toLowerCase() === env.ADMIN_HOST.toLowerCase() ? panelHeaders(response) : response;
    } catch (error) {
      let response = errorResponse(error);
      if (new URL(request.url).hostname.toLowerCase() === env.ADMIN_HOST.toLowerCase()) response = panelHeaders(response);
      const path = new URL(request.url).pathname;
      if (["/v1/shop/orders", "/v1/shop/status", "/v1/shop/invoice"].includes(path)) {
        return withSiteCors(response, request, { ...env, SITE_ORIGIN: env.SHOP_SITE_ORIGIN ?? "" });
      }
      return path === "/v1/offline/activate"
        ? withSiteCors(response, request, env)
        : response;
    }
  },

  async scheduled(controller: ScheduledController, env: Env, _ctx: ExecutionContext): Promise<void> {
    const now = Math.floor(Date.now() / 1000);
    if (controller.cron === "*/15 * * * *") await shopCron(env, now);
    else await cleanup(env, now);
  }
} satisfies ExportedHandler<Env>;

export { route };
