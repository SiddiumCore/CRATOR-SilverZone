ALTER TABLE keys ADD COLUMN origin TEXT NOT NULL DEFAULT 'admin' CHECK (origin IN ('admin','app'));
CREATE INDEX keys_origin_created_idx ON keys(origin, created_at);
DROP TABLE demo_requests;
