CREATE TABLE acceptances (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  key_id TEXT NOT NULL REFERENCES keys(id),
  pc_id TEXT NOT NULL REFERENCES pcs(id),
  install TEXT NOT NULL,
  terms_version TEXT NOT NULL,
  privacy_version TEXT NOT NULL,
  accepted_at INTEGER NOT NULL,
  received_at INTEGER NOT NULL,
  institution TEXT NOT NULL CHECK(length(institution) BETWEEN 1 AND 120)
);
CREATE INDEX acceptances_key ON acceptances(key_id, id DESC);
CREATE INDEX acceptances_seat ON acceptances(key_id, pc_id, install, id DESC);
