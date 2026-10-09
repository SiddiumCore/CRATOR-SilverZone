import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync, readdirSync} from 'node:fs';

// Run after `npm run build`: the release build maps every shipped UI file through this record.
test('bundle-origins.json records the exact bytes of every shipped script and stylesheet', () => {
  const dist = new URL('../dist/', import.meta.url);
  const {files} = JSON.parse(readFileSync(new URL('bundle-origins.json', dist), 'utf8'));
  const shipped = readdirSync(new URL('assets/', dist))
    .filter(name => /\.(js|css)$/.test(name))
    .map(name => `assets/${name}`);
  assert.deepEqual(Object.keys(files).sort(), shipped.sort());
  for (const [name, entry] of Object.entries(files)) {
    const bytes = readFileSync(new URL(name, dist));
    assert.equal(createHash('sha256').update(bytes).digest('hex'), entry.sha256, name);
  }
});
