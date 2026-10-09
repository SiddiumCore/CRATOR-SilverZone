import { BASE, getJson, sendJson } from "./http";

export type UsageSetting = { enabled: boolean; required: boolean };
export const getUsage = () => getJson<UsageSetting>("/api/usage");
export const setUsage = (enabled: boolean) => sendJson<UsageSetting>("/api/usage", { enabled });
export const heartbeat = () => sendJson("/api/usage/heartbeat", {});
export const guideOpened = (chapter: string) => sendJson("/api/usage/guide", { chapter });
export const uiCrashed = () => sendJson("/api/usage/crash", {});
export async function usagePreview() {
  const response = await fetch(`${BASE}/api/usage/preview`, { cache: "no-store" });
  if (!response.ok) throw new Error("The pending statistics could not be opened. Try again.");
  return response.text();
}
