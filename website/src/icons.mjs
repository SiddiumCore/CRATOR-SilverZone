import {readFileSync} from 'node:fs';

// Phosphor icons (MIT), regular weight, frozen in icons.json so the site builds without the app's packages.
const {icons} = JSON.parse(readFileSync(new URL('./icons.json', import.meta.url), 'utf8'));

export function icon(name, className = '') {
  const paths = icons[name];
  if (!paths) throw new Error(`Unknown icon: ${name}`);
  return `<svg class="icon ${className}" viewBox="0 0 256 256" aria-hidden="true" focusable="false">${
    paths.map(d => `<path d="${d}"/>`).join('')}</svg>`;
}
