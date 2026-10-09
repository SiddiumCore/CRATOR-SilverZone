import {test} from 'node:test';
import assert from 'node:assert/strict';
import {buildSync} from 'esbuild';
import {createRequire} from 'node:module';
import {renderToStaticMarkup} from 'react-dom/server';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';

const require = createRequire(import.meta.url);

// Exercise the real view's effect/callback code without a DOM dependency.
// React still creates and renders the elements; hooks have a deterministic
// scheduler so network responses and unmounts need no browser or live agent.
function view(fetcher) {
  const states = [];
  const effects = [];
  let stateAt = 0;
  let effectAt = 0;
  let pending = [];
  const hooks = {
    useState(initial) {
      const at = stateAt++;
      if (!(at in states)) states[at] = initial;
      return [states[at], value => { states[at] = value; }];
    },
    useEffect(callback, deps) {
      const at = effectAt++;
      const previous = effects[at];
      if (!previous || deps.some((value, index) => value !== previous.deps[index])) {
        pending.push(() => {
          previous?.cleanup?.();
          effects[at] = {deps, cleanup: callback()};
        });
      }
    },
  };
  const output = buildSync({
    entryPoints: [fileURLToPath(new URL('../src/components/OpenSourceLicences.tsx', import.meta.url))],
    bundle: true,
    write: false,
    format: 'cjs',
    platform: 'node',
    jsx: 'automatic',
    external: ['react', 'react/jsx-runtime'],
  }).outputFiles[0].text;
  const exports = {};
  const localRequire = name => name === 'react' ? hooks : require(name);
  const run = new Function('require', 'exports', 'module', 'fetch', output);
  const module = {exports};
  run(localRequire, exports, module, fetcher);
  return {
    render() {
      stateAt = 0;
      effectAt = 0;
      pending = [];
      const tree = module.exports.OpenSourceLicences();
      for (const callback of pending) callback();
      return tree;
    },
    close() { for (const effect of effects) effect?.cleanup?.(); },
  };
}

function find(tree, predicate) {
  if (tree == null || typeof tree !== 'object') return undefined;
  if (Array.isArray(tree)) {
    for (const child of tree) {
      const found = find(child, predicate);
      if (found) return found;
    }
    return undefined;
  }
  if (predicate(tree)) return tree;
  return find(tree.props?.children, predicate);
}

const settle = () => new Promise(resolve => setImmediate(resolve));
const components = [
  {id: 'widget-1.0', name: 'Widget', version: '1.0', licence: 'MIT', files: ['LICENSE']},
  {id: 'other-2.0', name: 'Other', version: '2.0', licence: 'BSD', files: ['COPYING']},
];

test('lists and searches components; loads exact text only after opening a file', async () => {
  const calls = [];
  const app = view(async url => {
    calls.push(url);
    return url.includes('/text?')
      ? new Response(Uint8Array.from(Buffer.from('Copyright \u00a9 publisher', 'latin1')))
      : Response.json({components});
  });
  let tree = app.render();
  await settle();
  tree = app.render();
  assert.match(renderToStaticMarkup(tree), /Widget 1.0/);
  assert.deepEqual(calls.map(url => new URL(url).pathname), ['/api/notices']);
  find(tree, node => node.type === 'input').props.onChange({target: {value: 'widget'}});
  tree = app.render();
  assert.ok(!renderToStaticMarkup(tree).includes('Other 2.0'));
  find(tree, node => node.type === 'button' && node.props.children === 'LICENSE').props.onClick();
  tree = app.render();
  tree = app.render();
  assert.match(renderToStaticMarkup(tree), /Opening licence/);
  await settle();
  tree = app.render();
  assert.match(renderToStaticMarkup(tree), /Copyright \u00a9 publisher/);
  assert.equal(calls.length, 2);
  assert.equal(new URL(calls[1]).searchParams.get('file'), 'LICENSE');
  app.close();
});

test('shows a readable error when a notice cannot be opened', async () => {
  const app = view(async url => url.includes('/text?') ? new Response('', {status: 404}) : Response.json({components}));
  app.render();
  await settle();
  let tree = app.render();
  find(tree, node => node.type === 'button').props.onClick();
  app.render();
  await settle();
  tree = app.render();
  assert.match(renderToStaticMarkup(tree), /That licence could not be opened/);
  app.close();
});

test('closing the view aborts an outstanding text request', async () => {
  let signal;
  const app = view(async (url, options) => {
    if (!url.includes('/text?')) return Response.json({components});
    signal = options.signal;
    return new Promise(() => {});
  });
  app.render();
  await settle();
  const tree = app.render();
  find(tree, node => node.type === 'button').props.onClick();
  app.render();
  assert.equal(signal.aborted, false);
  app.close();
  assert.equal(signal.aborted, true);
});

test('the legal dialog and source settings expose the same notice view', () => {
  const dialog = readFileSync(new URL('../src/components/LegalPage.tsx', import.meta.url), 'utf8');
  const settings = readFileSync(new URL('../src/components/Privacy.tsx', import.meta.url), 'utf8');
  assert.match(dialog, /name === "open-source" \? <OpenSourceLicences/);
  assert.match(dialog, /openLegal\("open-source"\)/);
  assert.match(settings, /if \(!licence\?\.enforced\) return <Panel title="Legal information"/);
  assert.match(settings, /openLegal\("open-source"\)/);
});
