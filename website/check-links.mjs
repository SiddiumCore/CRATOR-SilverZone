import {readdir, readFile, stat} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

async function files(dir) {
  return (await Promise.all((await readdir(dir,{withFileTypes:true})).map(entry =>
    entry.isDirectory() ? files(path.join(dir,entry.name)) : path.join(dir,entry.name)))).flat();
}
export async function checkLinks(dist) {
  const pages = (await files(dist)).filter(file=>file.endsWith('.html'));
  const problems = [];
  if (pages.some(page => path.relative(dist, page).replaceAll('\\', '/') === 'demo/index.html')) {
    problems.push('The obsolete demo request page must not be published.');
  }
  let checked = 0;
  for (const page of pages) {
    const html = await readFile(page,'utf8');
    const refs = [...html.matchAll(/(?:href|src)="([^"]+)"/g)].map(m=>m[1]);
    refs.push(...[...html.matchAll(/srcset="([^"]+)"/g)].flatMap(m=>m[1].split(',').map(v=>v.trim().split(' ')[0])));
    for (const ref of refs) {
      if (/^(?:https?:|mailto:|tel:|data:)/.test(ref)) continue;
      checked++;
      const [pathname, fragment] = ref.split('#');
      const absolute = pathname?.startsWith('/');
      let target = pathname ? path.resolve(absolute ? dist : path.dirname(page), '.' + (absolute ? pathname : '/' + pathname)) : page;
      if (target !== dist && !target.startsWith(dist + path.sep)) {problems.push(`${page}: escaping link ${ref}`); continue;}
      try {
        if ((await stat(target)).isDirectory()) target = path.join(target,'index.html');
        const content = await readFile(target,'utf8');
        if (fragment && !content.includes(`id="${fragment}"`)) problems.push(`${page}: missing anchor ${ref}`);
      } catch {problems.push(`${page}: missing file ${ref}`);}
    }
  }
  if (problems.length) throw new Error(problems.join('\n'));
  console.log(`Internal links: ${checked} references across ${pages.length} pages, 0 broken.`);
  return {pages:pages.length, checked};
}
if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  await checkLinks(path.resolve(path.dirname(fileURLToPath(import.meta.url)), 'dist'));
}
