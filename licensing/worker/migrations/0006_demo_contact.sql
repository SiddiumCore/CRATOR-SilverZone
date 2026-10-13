-- The free demo asks for the person's name, e-mail and mobile number (kept in the existing customer_* columns)
-- and, optionally, GST and billing details for an invoice later (owner's decision, 13 October 2026).
ALTER TABLE keys ADD COLUMN customer_gstin TEXT NOT NULL DEFAULT '' CHECK (length(customer_gstin) <= 15);
ALTER TABLE keys ADD COLUMN customer_billing_name TEXT NOT NULL DEFAULT '' CHECK (length(customer_billing_name) <= 80);
ALTER TABLE keys ADD COLUMN customer_billing_address TEXT NOT NULL DEFAULT ''
  CHECK (length(customer_billing_address) <= 300);
