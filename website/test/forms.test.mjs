import {test} from 'node:test';
import assert from 'node:assert/strict';
import {ERRORS, friendlyError, parseActivation, validEnvelope} from '../src/forms.mjs';
import {SHOP_ERRORS} from '../src/buy.mjs';
import {readFile} from 'node:fs/promises';

const body = {key:'CRTR-AAAAA-AAAAA-AAAAA-AAAAA', install:'123e4567-e89b-42d3-a456-426614174000',
  fp:{uuid:'1'.repeat(32), disk:'2'.repeat(32), guid:'', board:''}, nonce:'test_nonce_2026',
  app:{version:'1.2.3', build:'test', platform:'win-x64'}};
const encode = value => '#' + Buffer.from(JSON.stringify(value)).toString('base64url');
test('the documented fragment round-trips without selecting an API address', ()=>{
  assert.deepEqual(parseActivation(encode(body)),body);
});

test('optional versioned acceptance survives the offline phone link', ()=>{
  const terms = {version:'2026-10-2', privacyVersion:'2026-10-2', acceptedAt:1800000000, institution:'TEST School'};
  assert.deepEqual(parseActivation(encode({...body,terms})),{...body,terms});
  for (const invalid of [null, {...terms,institution:'x'.repeat(121)}, {...terms,institution:'School\nName'},
    {...terms,version:'2026-10-2\n'}, {...terms,acceptedAt:true}, {...terms,institution:'School\ud800'},
    {...terms,extra:'student'}]) assert.throws(()=>parseActivation(encode({...body,terms:invalid})));
});
test('the key normalisation in the public contract accepts lower case and spaces', ()=>{
  assert.equal(parseActivation(encode({...body,key:' crtr aaaaa aaaaa aaaaa aaaaa '})).key,body.key);
  assert.equal(parseActivation(encode({...body,key:'00000-00000-00000-0000o'})).key,'CRTR-00000-00000-00000-00000');
});
test('malformed, oversized and missing links are rejected', ()=>{
  for (const value of ['', '#%', '#null', '#'+ 'A'.repeat(12001), '#'+Buffer.from('null').toString('base64url')])
    assert.throws(()=>parseActivation(value));
});
test('reject student fields, raw PC identifiers, empty hashes and injected API destinations', ()=>{
  for (const value of [{...body, name:'Student'}, {...body, api:'https://bad.invalid'},
    {...body, fp:{...body.fp, uuid:'raw-serial'}}, {...body, fp:{uuid:'',disk:'',guid:'',board:''}},
    {...body, install:'not-an-installation'}, {...body, nonce:'bad'}, {...body, app:{...body.app, platform:'linux'}},
    {...body, app:{...body.app, build:'<script>'}}]) assert.throws(()=>parseActivation(encode(value)));
});
test('every documented public error has friendly text and rate limits explain waiting', async()=>{
  const contract = await readFile(new URL('../../licensing/CONTRACT.md',import.meta.url),'utf8');
  const section = contract.split('Stable public error codes are ')[1].split('Rate-limit errors')[0];
  const codes = [...section.matchAll(/`([a-z_]+)`/g)].map(m=>m[1]);
  assert.equal(codes.length,27);
  for (const code of codes) assert.ok(ERRORS[code] || SHOP_ERRORS[code],code);
  assert.match(friendlyError({error:'rate_limited',retryAfter:121}),/3 minutes/);
  assert.doesNotMatch(friendlyError({error:'<script>',message:'secret-key'}),/script|secret/);
});
test('a download must be a complete JSON signed envelope', ()=>{
  assert.ok(validEnvelope({payload:'abc',sig:'A'.repeat(86),kid:'test-2026a'}));
  for (const value of [null, {}, {payload:'abc', sig:'bad', kid:'test'}, {payload:'<img>', sig:'A'.repeat(86), kid:'test'}]) {
    assert.ok(!validEnvelope(value));
  }
});
