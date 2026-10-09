"""Run the existing pinned Lighthouse 12.8.2 against three local pages, headlessly."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--site', default='http://localhost:18838')
parser.add_argument('--out', type=Path, default=ROOT / 'website/.review')
args = parser.parse_args()
cli = ROOT / 'website/.test-runtime/lighthouse/node_modules/lighthouse/cli/index.js'
package = json.loads((cli.parents[1] / 'package.json').read_text(encoding='utf-8'))
assert package['version'] == '12.8.2'
args.out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    chrome = p.chromium.executable_path
env = dict(os.environ, CHROME_PATH=chrome, NO_UPDATE_NOTIFIER='1')
for route in ('', 'features/', 'how-it-works/'):
    name = route.strip('/') or 'home'
    target = args.out / f'{name}-lighthouse.json'
    with (args.out / f'{name}-lighthouse.log').open('w', encoding='utf-8') as log:
        subprocess.run([
            'node', str(cli), args.site + '/' + route,
            '--chrome-flags=--headless --no-sandbox --disable-background-networking',
            '--output=json', '--output-path=' + str(target), '--quiet'
        ], env=env, stdout=log, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=True)
    result = json.loads(target.read_text(encoding='utf-8'))
    print(name, {key: category['score'] * 100 for key, category in result['categories'].items()}, flush=True)
