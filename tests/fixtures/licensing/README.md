# TEST keys only

The keys in this directory are deterministic test fixtures for the CRATOR licence contract. They are
public repository material and must never be used in production, for a real licence, or as a starting
point for production keys. Production signing keys are generated offline by the owner during phase 8.


`keys_TEST_release.json` contains the publicly known TEST-only release current/backup
pairs (`test-rel-a`, `test-rel-b`). Source tests opt in with CRATOR_RELEASE_TEST_KEYS=1;
frozen builds ignore it. These fixtures must never be used to sign a production release.
Owner-tool tests encrypt these TEST keys with a TEST passphrase through an injected seam.
