"""Prepare an isolated Wrangler config using existing, explicitly TEST fixtures."""
import base64
import json
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
runtime = ROOT / "website/.test-runtime"
runtime.mkdir(parents=True, exist_ok=True)
config = (ROOT / "licensing/worker/wrangler.toml").read_text(encoding="utf-8")
config = config.replace('main = "src/index.ts"', f'main = "{(ROOT / "licensing/worker/src/index.ts").as_posix()}"')
config = config.replace('migrations_dir = "migrations"', f'migrations_dir = "{(ROOT / "licensing/worker/migrations").as_posix()}"')
(runtime / "wrangler.toml").write_text(config, encoding="utf-8")
keys = json.loads((ROOT / "tests/fixtures/licensing/keys_TEST_licence.json").read_text(encoding="utf-8"))
signing = {"test-2026a": keys["test-2026a"]["private_pkcs8_b64"]}
(runtime / ".dev.vars.dev").write_text(
    f"SIGNING_KEYS='{json.dumps(signing)}'\nKEY_PEPPER={secrets.token_hex(32)}\n"
    f"KEY_ENC_KEY={base64.b64encode(secrets.token_bytes(32)).decode()}\n", encoding="utf-8")
site = json.loads((ROOT / "website/config.json").read_text(encoding="utf-8"))
site["API_BASE"] = "http://localhost:18790"
(runtime / "config.json").write_text(json.dumps(site, indent=2), encoding="utf-8")
print("Isolated development config ready. Existing TEST signing key only; no worker source/config changed.")
