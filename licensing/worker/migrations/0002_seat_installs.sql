-- Retain installation eligibility after a reinstall or deactivation. No key text or IP.
CREATE TABLE seat_installs (
  install TEXT NOT NULL,
  key_id TEXT NOT NULL REFERENCES keys(id),
  pc_id TEXT NOT NULL REFERENCES pcs(id),
  first_seen INTEGER NOT NULL,
  last_seen INTEGER NOT NULL,
  PRIMARY KEY (install, key_id, pc_id)
);

INSERT INTO seat_installs(install,key_id,pc_id,first_seen,last_seen)
  SELECT install,key_id,pc_id,activated_at,last_seen FROM seats;

CREATE TRIGGER seats_remember_insert AFTER INSERT ON seats
BEGIN
  INSERT INTO seat_installs(install,key_id,pc_id,first_seen,last_seen)
    VALUES(NEW.install,NEW.key_id,NEW.pc_id,NEW.activated_at,NEW.last_seen)
    ON CONFLICT(install,key_id,pc_id) DO UPDATE SET last_seen=excluded.last_seen;
END;

CREATE TRIGGER seats_remember_update AFTER UPDATE ON seats
BEGIN
  INSERT INTO seat_installs(install,key_id,pc_id,first_seen,last_seen)
    VALUES(NEW.install,NEW.key_id,NEW.pc_id,NEW.activated_at,NEW.last_seen)
    ON CONFLICT(install,key_id,pc_id) DO UPDATE SET last_seen=excluded.last_seen;
END;
