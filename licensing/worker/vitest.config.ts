import { cloudflareTest, readD1Migrations } from "@cloudflare/vitest-pool-workers";
import { defineConfig } from "vitest/config";

const migrations = await readD1Migrations("./migrations");

export default defineConfig({
  plugins: [
    cloudflareTest({
      wrangler: { configPath: "./wrangler.toml", environment: "test" },
      miniflare: {
        d1Databases: { SHOP_MIGRATION_DB: "shop-migration-test" },
        bindings: {
          SIGNING_KEYS: JSON.stringify({
            "test-2026a": "MC4CAQAwBQYDK2VwBCIEIA7Ve9OlLEJvipIPIIiMP6xjHjVAmKHQak3486mntExL",
            "test-2026b": "MC4CAQAwBQYDK2VwBCIEICmKaj+vn9pHCkEMxZD+3S8m9VlLZLU9Xl5pJ9yse8LC"
          }),
          KEY_PEPPER: "test-pepper-not-for-production",
          KEY_ENC_KEY: "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
          // Clearly fake provider credentials; all provider requests are intercepted by tests.
          CASHFREE_APP_ID: "TEST_FAKE_APP_ID",
          CASHFREE_SECRET_KEY: "TEST_FAKE_SECRET_KEY",
          RESEND_API_KEY: "re_FAKE_TEST_ONLY",
          TEST_MIGRATIONS: migrations
        }
      }
    })
  ],
  test: {
    setupFiles: ["./test/setup.ts"],
    testTimeout: 60_000,
    hookTimeout: 60_000,
    sequence: { concurrent: false }
  }
});
