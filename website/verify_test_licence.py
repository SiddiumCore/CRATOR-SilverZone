"""Verify a local dev envelope using only the public TEST fixture."""
import base64
import json
import sys
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

decode = lambda value: base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))
envelope = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
assert envelope['kid'] == 'test-2026a'
fixture = json.loads((Path(__file__).resolve().parents[1]/'tests/fixtures/licensing/keys_TEST_licence.json').read_text())
key = Ed25519PublicKey.from_public_bytes(base64.b64decode(fixture['test-2026a']['public_raw_b64']))
payload = decode(envelope['payload'])
sig = decode(envelope['sig'])
key.verify(sig,payload)
data = json.loads(payload)
assert data['t'] == 'lease' and data['v'] == 1 and data['aud'] == 'crator'
assert data['type'] == 'paid' and data['offline'] is True and data['install'] == sys.argv[2]
assert data['expires']-data['issued'] == 365*86400
try:
    key.verify(sig,bytes([payload[0]^1])+payload[1:])
except InvalidSignature:
    pass
else:
    raise AssertionError('Tampered signature accepted')
print('offline: paid TEST licence downloaded; Python Ed25519 verification passed; one-year expiry and install verified; tampering rejected')
