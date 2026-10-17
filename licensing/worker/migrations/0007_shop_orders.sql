-- Shop state is separate from keys: shop licences retain origin='admin'.
CREATE TABLE orders (
  id TEXT PRIMARY KEY CHECK (length(id)=23 AND id GLOB 'CRT*' AND id NOT GLOB '*[^0-9A-Z]*'),
  token_hash TEXT NOT NULL CHECK (length(token_hash)=64),
  mode TEXT NOT NULL CHECK (mode IN ('sandbox','production')),
  status TEXT NOT NULL CHECK (status IN ('created','paid','failed','expired','refunded')),
  currency TEXT NOT NULL CHECK (currency IN ('INR','USD')),
  amount_minor INTEGER NOT NULL CHECK (amount_minor>0),
  cf_order_id TEXT,
  cf_payment_id TEXT,
  payment_method TEXT,
  international_payment INTEGER CHECK (international_payment IN (0,1)),
  customer_school TEXT NOT NULL,
  customer_name TEXT NOT NULL,
  customer_email TEXT NOT NULL,
  customer_phone TEXT NOT NULL,
  region TEXT NOT NULL CHECK (region IN ('india','international')),
  state TEXT NOT NULL DEFAULT '',
  country TEXT NOT NULL DEFAULT '',
  customer_gstin TEXT NOT NULL DEFAULT '',
  customer_billing_name TEXT NOT NULL DEFAULT '',
  customer_billing_address TEXT NOT NULL DEFAULT '',
  terms_version TEXT NOT NULL,
  privacy_version TEXT NOT NULL,
  refund_version TEXT NOT NULL,
  accepted_at INTEGER NOT NULL,
  key_id TEXT UNIQUE REFERENCES keys(id),
  email_status TEXT NOT NULL CHECK (email_status IN ('pending','sent','failed','off')),
  email_attempts INTEGER NOT NULL DEFAULT 0,
  email_sent_at INTEGER,
  email_error TEXT,
  email_last_attempt_at INTEGER,
  email_claim TEXT,
  email_claimed_at INTEGER,
  paid_at INTEGER,
  refunded_at INTEGER,
  last_checked_at INTEGER,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL,
  CHECK ((region='india' AND currency='INR' AND state<>'' AND country='')
    OR (region='international' AND currency='USD' AND state='' AND length(country)=2 AND country<>'IN'))
);
CREATE INDEX orders_status_created_idx ON orders(status,created_at);
CREATE INDEX orders_email_status_idx ON orders(email_status,email_last_attempt_at);
CREATE INDEX orders_key_id_idx ON orders(key_id);
CREATE INDEX orders_paid_idx ON orders(status,last_checked_at,paid_at);

CREATE TABLE order_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id TEXT NOT NULL REFERENCES orders(id),
  kind TEXT NOT NULL,
  cf_payment_id TEXT NOT NULL DEFAULT '',
  detail TEXT NOT NULL DEFAULT '{}',
  created_at INTEGER NOT NULL
);
CREATE INDEX order_events_order_idx ON order_events(order_id,id);
-- Checks and e-mail attempts retain history; deliveries and review events are deduplicated.
CREATE UNIQUE INDEX order_events_delivery_idx ON order_events(order_id,kind,cf_payment_id)
  WHERE kind LIKE '%WEBHOOK' OR kind IN ('fulfil','refund','mismatch','create_failed','partial_refund');
