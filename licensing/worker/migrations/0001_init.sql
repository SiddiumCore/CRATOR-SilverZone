PRAGMA foreign_keys = ON;

CREATE TABLE keys (
  id TEXT PRIMARY KEY CHECK (id GLOB 'k_*' AND length(id) = 14),
  key_hash TEXT NOT NULL UNIQUE CHECK (length(key_hash) = 64),
  key_enc TEXT NOT NULL,
  type TEXT NOT NULL CHECK (type IN ('demo', 'paid')),
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'revoked')),
  seats INTEGER NOT NULL DEFAULT 1 CHECK (seats BETWEEN 1 AND 100000),
  moves_per_year INTEGER NOT NULL DEFAULT 0 CHECK (moves_per_year BETWEEN 0 AND 100000),
  updates_until INTEGER,
  valid_until INTEGER,
  allow_offline INTEGER NOT NULL DEFAULT 0 CHECK (allow_offline IN (0, 1)),
  allow_repeat_demo INTEGER NOT NULL DEFAULT 0 CHECK (allow_repeat_demo IN (0, 1)),
  customer_name TEXT NOT NULL DEFAULT '' CHECK (length(customer_name) <= 80),
  customer_school TEXT NOT NULL DEFAULT '' CHECK (length(customer_school) <= 80),
  customer_email TEXT NOT NULL DEFAULT '' CHECK (length(customer_email) <= 254),
  customer_phone TEXT NOT NULL DEFAULT '' CHECK (length(customer_phone) <= 40),
  notes TEXT NOT NULL DEFAULT '' CHECK (length(notes) <= 2000),
  demo_scans_total INTEGER CHECK (demo_scans_total IS NULL OR demo_scans_total >= 0),
  demo_scans_used INTEGER NOT NULL DEFAULT 0 CHECK (demo_scans_used >= 0),
  demo_days INTEGER CHECK (demo_days IS NULL OR demo_days BETWEEN 1 AND 3650),
  demo_started_at INTEGER,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL,
  CHECK ((type = 'demo' AND seats = 1 AND moves_per_year = 0 AND allow_offline = 0) OR type = 'paid'),
  CHECK (demo_scans_total IS NULL OR demo_scans_used <= demo_scans_total)
);

CREATE INDEX keys_type_status_idx ON keys(type, status);
CREATE INDEX keys_customer_name_idx ON keys(customer_name);
CREATE INDEX keys_customer_school_idx ON keys(customer_school);
CREATE INDEX keys_customer_email_idx ON keys(customer_email);

CREATE TABLE pcs (
  id TEXT PRIMARY KEY CHECK (id GLOB 'p_*' AND length(id) = 14),
  fp_uuid TEXT NOT NULL DEFAULT '' CHECK (fp_uuid = '' OR (length(fp_uuid) = 32 AND fp_uuid NOT GLOB '*[^0-9a-f]*')),
  fp_disk TEXT NOT NULL DEFAULT '' CHECK (fp_disk = '' OR (length(fp_disk) = 32 AND fp_disk NOT GLOB '*[^0-9a-f]*')),
  fp_guid TEXT NOT NULL DEFAULT '' CHECK (fp_guid = '' OR (length(fp_guid) = 32 AND fp_guid NOT GLOB '*[^0-9a-f]*')),
  fp_board TEXT NOT NULL DEFAULT '' CHECK (fp_board = '' OR (length(fp_board) = 32 AND fp_board NOT GLOB '*[^0-9a-f]*')),
  template_key TEXT NOT NULL,
  is_vm INTEGER NOT NULL DEFAULT 0 CHECK (is_vm IN (0, 1)),
  vm_vendor TEXT NOT NULL DEFAULT '' CHECK (length(vm_vendor) <= 40),
  demo_used INTEGER NOT NULL DEFAULT 0 CHECK (demo_used IN (0, 1)),
  allow_demo_again INTEGER NOT NULL DEFAULT 0 CHECK (allow_demo_again IN (0, 1)),
  first_seen INTEGER NOT NULL,
  last_seen INTEGER NOT NULL,
  last_app_version TEXT NOT NULL DEFAULT '' CHECK (length(last_app_version) <= 40),
  last_os_name TEXT NOT NULL DEFAULT '' CHECK (length(last_os_name) <= 40),
  last_os_version TEXT NOT NULL DEFAULT '' CHECK (length(last_os_version) <= 40),
  last_os_build TEXT NOT NULL DEFAULT '' CHECK (length(last_os_build) <= 40)
);

CREATE INDEX pcs_fp_uuid_idx ON pcs(fp_uuid) WHERE fp_uuid <> '';
CREATE INDEX pcs_fp_disk_idx ON pcs(fp_disk) WHERE fp_disk <> '';
CREATE INDEX pcs_fp_guid_idx ON pcs(fp_guid) WHERE fp_guid <> '';
CREATE INDEX pcs_fp_board_idx ON pcs(fp_board) WHERE fp_board <> '';
CREATE INDEX pcs_last_seen_idx ON pcs(last_seen);

CREATE TABLE seats (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key_id TEXT NOT NULL REFERENCES keys(id),
  pc_id TEXT NOT NULL REFERENCES pcs(id),
  install TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
  activated_at INTEGER NOT NULL,
  deactivated_at INTEGER,
  last_seen INTEGER NOT NULL,
  UNIQUE(key_id, pc_id)
);

CREATE INDEX seats_key_active_idx ON seats(key_id, active);
CREATE INDEX seats_pc_idx ON seats(pc_id);
CREATE INDEX seats_install_idx ON seats(install, active);

CREATE TABLE seat_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key_id TEXT NOT NULL REFERENCES keys(id),
  pc_id TEXT NOT NULL REFERENCES pcs(id),
  event TEXT NOT NULL CHECK (event IN ('activation', 'deactivation', 'move', 'admin_deactivation')),
  at INTEGER NOT NULL
);

CREATE INDEX seat_events_key_at_idx ON seat_events(key_id, at);
CREATE INDEX seat_events_at_idx ON seat_events(at);

CREATE TABLE tickets (
  id TEXT PRIMARY KEY CHECK (id GLOB 't_*' AND length(id) = 14),
  key_id TEXT NOT NULL REFERENCES keys(id),
  pc_id TEXT NOT NULL REFERENCES pcs(id),
  run_id TEXT NOT NULL,
  granted INTEGER NOT NULL CHECK (granted > 0),
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  sealed INTEGER NOT NULL DEFAULT 0 CHECK (sealed IN (0, 1)),
  used INTEGER CHECK (used IS NULL OR used >= 0),
  digest TEXT,
  sealed_at INTEGER,
  seal_envelope TEXT
);

CREATE INDEX tickets_key_idx ON tickets(key_id);
CREATE INDEX tickets_pc_idx ON tickets(pc_id);
CREATE INDEX tickets_created_idx ON tickets(created_at);

CREATE TABLE telemetry_daily (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  install TEXT NOT NULL,
  day TEXT NOT NULL CHECK (length(day) = 10),
  key_id TEXT REFERENCES keys(id),
  country TEXT NOT NULL DEFAULT '' CHECK (length(country) <= 8),
  region TEXT NOT NULL DEFAULT '' CHECK (length(region) <= 80),
  report_json TEXT NOT NULL,
  received_at INTEGER NOT NULL,
  UNIQUE(install, day)
);

CREATE INDEX telemetry_install_day_idx ON telemetry_daily(install, day);
CREATE INDEX telemetry_day_idx ON telemetry_daily(day);
CREATE INDEX telemetry_key_idx ON telemetry_daily(key_id);

CREATE TABLE demo_requests (
  id TEXT PRIMARY KEY CHECK (id GLOB 'd_*' AND length(id) = 14),
  name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
  school TEXT NOT NULL CHECK (length(school) <= 120),
  email TEXT NOT NULL CHECK (length(email) <= 254),
  phone TEXT NOT NULL CHECK (length(phone) <= 40),
  students INTEGER CHECK (students IS NULL OR students >= 0),
  message TEXT NOT NULL CHECK (length(message) <= 1000),
  status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'approved', 'declined')),
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL,
  approved_key_id TEXT REFERENCES keys(id)
);

CREATE INDEX demo_requests_status_created_idx ON demo_requests(status, created_at);

CREATE TABLE releases_policy (
  version TEXT PRIMARY KEY,
  state TEXT NOT NULL CHECK (state IN ('allowed', 'blocked')),
  updated_at INTEGER NOT NULL
);

CREATE TABLE audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  actor TEXT NOT NULL,
  action TEXT NOT NULL,
  target_id TEXT NOT NULL DEFAULT '',
  at INTEGER NOT NULL,
  changes_json TEXT NOT NULL
);

CREATE INDEX audit_at_idx ON audit(at);

CREATE TABLE rate_limits (
  route TEXT NOT NULL,
  subject_hash TEXT NOT NULL CHECK (length(subject_hash) = 64),
  window_start INTEGER NOT NULL,
  count INTEGER NOT NULL CHECK (count > 0),
  expires_at INTEGER NOT NULL,
  PRIMARY KEY(route, subject_hash, window_start)
);

CREATE INDEX rate_limits_expires_idx ON rate_limits(expires_at);
