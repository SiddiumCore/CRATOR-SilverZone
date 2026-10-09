import {createHash} from 'node:crypto';
import {readFileSync, writeFileSync} from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root = path.dirname(fileURLToPath(import.meta.url));

// Rollup's module list is evidence of code that survives into each chunk.
// Build tooling without delivered code does not become a runtime component.
export function bundleOrigins() {
  let outDir = '';
  return {
    name: 'crator-bundle-origins',
    apply: 'build',
    configResolved(config) {
      outDir = path.resolve(config.root, config.build.outDir);
    },
    // Vite still rewrites chunks during generateBundle (preload helpers), so hash the files
    // only after they are written: the release build compares these hashes with the shipped bytes.
    writeBundle(_options, bundle) {
      const files = {};
      for (const [name, output] of Object.entries(bundle)) {
        if (output.type !== 'chunk' && !name.endsWith('.css')) continue;
        const bytes = readFileSync(path.join(outDir, name));
        const packages = new Set();
        if (output.type === 'chunk') {
          for (const module of Object.keys(output.modules)) {
            const match = module.replaceAll('\\', '/').match(/\/node_modules\/((?:@[^/]+\/)?[^/]+)/);
            if (match) packages.add(`node_modules/${match[1]}`);
            if (module.includes('vite/preload-helper') || module.includes('vite/modulepreload-polyfill')) {
              packages.add('node_modules/vite');
            }
          }
        } else {
          const css = bytes.toString('utf8');
          if (css.includes('font-family:Geist Variable') || css.includes('font-family:"Geist Variable"')) {
            packages.add('node_modules/@fontsource-variable/geist');
          }
          if (css.includes('Geist Mono Variable')) packages.add('node_modules/@fontsource-variable/geist-mono');
        }
        files[name] = {
          sha256: createHash('sha256').update(bytes).digest('hex'),
          packages: Object.fromEntries([...packages].sort().map(location => {
            const metadata = JSON.parse(readFileSync(path.join(root, location, 'package.json'), 'utf8'));
            return [location, metadata.version];
          })),
        };
      }
      const record = JSON.stringify({schemaVersion: 1, files}, null, 2);
      writeFileSync(path.join(outDir, 'bundle-origins.json'), record);
    },
  };
}
