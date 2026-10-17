-- Shop state is separate from keys: shop licences retain origin='admin'.
CREATE TABLE orders (
  id TEXT PRIMARY KEY CHECK (length(id)=23 AND id GLOB 'CRT*' AND id NOT GLOB '*[^0-9A-Z]*'),
  token_hash TEXT NOT NULL CHECK (length(token_hash)=64),
  mode TEXT NOT NULL CHECK (mode IN ('sandbox','production')),
  status TEXT NOT NULL CHECK (status IN ('created','paid','failed','expired','refunded')),
  last_attempt TEXT CHECK (last_attempt IS NULL OR last_attempt IN
    ('NOT_ATTEMPTED','PENDING','FAILED','USER_DROPPED','VOID','CANCELLED')),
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
  customer_gstin TEXT NOT NULL DEFAULT '' CHECK (instr(customer_gstin,char(0))=0),
  customer_legal_name TEXT NOT NULL DEFAULT '' CHECK (length(customer_legal_name) BETWEEN 0 AND 100
    AND customer_legal_name=trim(customer_legal_name) AND instr(customer_legal_name,char(0))=0
    AND customer_legal_name NOT GLOB ('*[^'||char(32)||'-'||char(126)||char(160)||'-'||char(255)||']*')),
  customer_trade_name TEXT NOT NULL DEFAULT '' CHECK (length(customer_trade_name) BETWEEN 0 AND 100
    AND customer_trade_name=trim(customer_trade_name) AND instr(customer_trade_name,char(0))=0
    AND customer_trade_name NOT GLOB ('*[^'||char(32)||'-'||char(126)||char(160)||'-'||char(255)||']*')),
  customer_address1 TEXT NOT NULL DEFAULT '' CHECK (length(customer_address1) BETWEEN 0 AND 100
    AND customer_address1=trim(customer_address1) AND instr(customer_address1,char(0))=0
    AND customer_address1 NOT GLOB ('*[^'||char(32)||'-'||char(126)||char(160)||'-'||char(255)||']*')),
  customer_address2 TEXT NOT NULL DEFAULT '' CHECK (length(customer_address2) BETWEEN 0 AND 100
    AND customer_address2=trim(customer_address2) AND instr(customer_address2,char(0))=0
    AND customer_address2 NOT GLOB ('*[^'||char(32)||'-'||char(126)||char(160)||'-'||char(255)||']*')),
  customer_city TEXT NOT NULL DEFAULT '' CHECK (length(customer_city) BETWEEN 0 AND 60
    AND customer_city=trim(customer_city) AND instr(customer_city,char(0))=0
    AND customer_city NOT GLOB ('*[^'||char(32)||'-'||char(126)||char(160)||'-'||char(255)||']*')),
  customer_postal_code TEXT NOT NULL DEFAULT '' CHECK (length(customer_postal_code) BETWEEN 0 AND 12
    AND customer_postal_code=trim(customer_postal_code) AND instr(customer_postal_code,char(0))=0
    AND customer_postal_code NOT GLOB ('*[^'||char(32)||'-'||char(126)||char(160)||'-'||char(255)||']*')),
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
    OR (region='international' AND currency='USD' AND state='' AND length(country)=2 AND country<>'IN'
      AND country NOT GLOB '*[^A-Z]*')),
  CHECK (customer_legal_name='' OR length(customer_legal_name)>=2),
  CHECK (customer_address1='' OR length(customer_address1)>=3),
  CHECK (customer_city='' OR length(customer_city)>=2),
  CHECK ((region='india' AND
    (customer_gstin='' OR (length(customer_gstin)=15 AND customer_gstin NOT GLOB '*[^0-9A-Z]*'
      AND length(customer_legal_name)>=2))
    AND (customer_gstin<>'' OR customer_trade_name='')
    AND ((customer_address1='' AND customer_address2='' AND customer_city='' AND customer_postal_code=''
      AND customer_gstin='')
      OR (length(customer_address1)>=3 AND length(customer_city)>=2 AND length(customer_postal_code)=6
        AND customer_postal_code GLOB '[1-9][0-9][0-9][0-9][0-9][0-9]')))
    OR (region='international' AND customer_gstin='' AND customer_trade_name=''
      AND length(customer_address1)>=3 AND length(customer_city)>=2
      AND (customer_postal_code='' OR (length(customer_postal_code) BETWEEN 2 AND 12
        AND substr(customer_postal_code,1,1) GLOB '[A-Za-z0-9]'
        AND customer_postal_code NOT GLOB '*[^A-Za-z0-9 -]*'))))
);
CREATE INDEX orders_status_created_idx ON orders(status,created_at);
CREATE INDEX orders_created_due_idx ON orders(mode,created_at DESC,id,last_checked_at) WHERE status='created';
CREATE INDEX orders_email_due_idx ON orders(mode,
  COALESCE(email_last_attempt_at+900*(1 << MAX(0,email_attempts-1)),0),created_at,id)
  WHERE status='paid' AND email_status IN ('pending','failed') AND email_attempts<5 AND key_id IS NOT NULL;
CREATE INDEX orders_key_id_idx ON orders(key_id);
CREATE INDEX orders_paid_due_idx ON orders(mode,last_checked_at,id,paid_at) WHERE status='paid' AND key_id IS NOT NULL;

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

CREATE TABLE invoice_counters (
  fy TEXT PRIMARY KEY,
  last INTEGER NOT NULL CHECK (last>=0)
);
CREATE TABLE invoices (
  number TEXT PRIMARY KEY CHECK (length(number)<=16),
  order_id TEXT NOT NULL UNIQUE REFERENCES orders(id),
  fy TEXT NOT NULL,
  issued_at INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('B2B','B2C','EXPORT')),
  currency TEXT NOT NULL CHECK (currency IN ('INR','USD')),
  total_minor INTEGER NOT NULL,
  taxable_minor INTEGER NOT NULL,
  cgst_minor INTEGER NOT NULL,
  sgst_minor INTEGER NOT NULL,
  igst_minor INTEGER NOT NULL,
  rate_bp INTEGER NOT NULL,
  place_of_supply TEXT NOT NULL,
  sac TEXT NOT NULL,
  lut_arn TEXT NOT NULL,
  seller_json TEXT NOT NULL,
  buyer_json TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE INDEX invoices_issued_idx ON invoices(issued_at DESC,number);
