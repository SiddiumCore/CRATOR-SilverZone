export interface Env {
  DB: D1Database;
  ENVIRONMENT: "production" | "dev" | "test";
  ACTIVE_KID: string;
  LEASE_VERIFY_KEYS: string;
  LEASE_DAYS: string;
  PAID_LEASE_DAYS: string;
  OFFLINE_DAYS: string;
  DEMO_SCANS: string;
  DEMO_VM_SCANS: string;
  DEMO_DAYS: string;
  DEMO_STARTS_PER_DAY: string;
  DEMO_MAX_TICKET: string;
  DEFAULT_MOVES: string;
  ADMIN_HOST: string;
  SITE_ORIGIN: string;
  ACCESS_TEAM_DOMAIN: string;
  ACCESS_AUD: string;
  ADMIN_EMAILS: string;
  EXPORT_CLIENT_IDS: string;
  SIGNING_KEYS: string;
  KEY_PEPPER: string;
  KEY_ENC_KEY: string;
  JWKS_FETCHER?: Fetcher;
  ASSETS: Fetcher;
  SHOP_OPEN?: string;
  CASHFREE_MODE?: "sandbox" | "production";
  CASHFREE_API_VERSION?: string;
  SHOP_SITE_ORIGIN?: string;
  SHOP_API_ORIGIN?: string;
  SHOP_PRICE_INR_PAISE?: string;
  SHOP_PRICE_USD_CENTS?: string;
  CASHFREE_APP_ID?: string;
  CASHFREE_SECRET_KEY?: string;
  RESEND_API_KEY?: string;
  MAIL_FROM?: string;
  MAIL_REPLY_TO?: string;
  MAIL_SUPPORT_URL?: string;
  INVOICES_ON?: string;
  SELLER_LEGAL_NAME?: string;
  SELLER_TRADE_NAME?: string;
  SELLER_ADDRESS?: string;
  SELLER_GSTIN?: string;
  SELLER_STATE_CODE?: string;
  SELLER_EMAIL?: string;
  INVOICE_SAC?: string;
  INVOICE_PREFIX?: string;
  INVOICE_LUT_ARN?: string;
}

export interface Fingerprint {
  uuid: string;
  disk: string;
  guid: string;
  board: string;
}

export interface VmInfo {
  is: boolean;
  vendor: string;
}

export interface AppInfo {
  version: string;
  build: string;
  platform: "win-x64" | "mac-arm64";
}

export interface OsInfo {
  name: "windows" | "macos";
  version: string;
  build: string;
}

export interface KeyRow {
  id: string;
  key_hash: string;
  key_enc: string;
  origin: "admin" | "app";
  type: "demo" | "paid";
  status: "active" | "paused" | "revoked";
  seats: number;
  moves_per_year: number;
  moves_reset_at: number | null;
  updates_until: number | null;
  valid_until: number | null;
  allow_offline: number;
  allow_repeat_demo: number;
  customer_name: string;
  customer_school: string;
  customer_email: string;
  customer_phone: string;
  customer_gstin: string;
  customer_billing_name: string;
  customer_billing_address: string;
  notes: string;
  demo_scans_total: number | null;
  demo_scans_used: number;
  demo_days: number | null;
  demo_started_at: number | null;
  created_at: number;
  updated_at: number;
}

export interface PcRow {
  id: string;
  fp_uuid: string;
  fp_disk: string;
  fp_guid: string;
  fp_board: string;
  template_key: string;
  is_vm: number;
  vm_vendor: string;
  demo_used: number;
  allow_demo_again: number;
  first_seen: number;
  last_seen: number;
  last_app_version: string;
  last_os_name: string;
  last_os_version: string;
  last_os_build: string;
}

export interface SeatRow {
  id: number;
  key_id: string;
  pc_id: string;
  install: string;
  active: number;
  activated_at: number;
  deactivated_at: number | null;
  last_seen: number;
}

export interface AdminPrincipal {
  actor: string;
  readOnly: boolean;
}
