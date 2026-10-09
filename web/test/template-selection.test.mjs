import {test} from 'node:test';
import assert from 'node:assert/strict';
import {buildSync} from 'esbuild';
import {fileURLToPath} from 'node:url';

const output = buildSync({
  entryPoints: [fileURLToPath(new URL('../src/lib/templateSelection.ts', import.meta.url))],
  bundle: true,
  write: false,
  format: 'cjs',
  platform: 'node',
}).outputFiles[0].text;
const module = {exports: {}};
new Function('module', 'exports', output)(module, module.exports);
const {availableTemplateId, DEFAULT_TEMPLATE_ID} = module.exports;
const templates = [{id: 'designer-jee-pattern'}, {id: DEFAULT_TEMPLATE_ID}, {id: 'my-calibrated-copy'}];

test('a made-up stale saved ID falls back to the default regardless of library order', () => {
  assert.equal(DEFAULT_TEMPLATE_ID, 'olympiad-50');
  assert.equal(availableTemplateId('deleted-template_TEST', templates), DEFAULT_TEMPLATE_ID);
});

test('an existing calibrated user template remains selected', () => {
  assert.equal(availableTemplateId('my-calibrated-copy', templates), 'my-calibrated-copy');
});

test('a library without the default falls back to its first available template', () => {
  assert.equal(availableTemplateId('deleted-template_TEST', [{id: 'my-exam'}]), 'my-exam');
});

test('an empty library retains the selection until templates are available', () => {
  assert.equal(availableTemplateId('deleted-template_TEST', []), 'deleted-template_TEST');
});
