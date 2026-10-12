import {icon} from './icons.mjs';

export function pageLayout({route, title, body, forms, description, config, values, unfilled, production, assets, ph, escape}) {
  const href = route ? `/${route}/` : '/';
  const domain = unfilled.includes('WEBSITE_DOMAIN') ? '' : values.WEBSITE_DOMAIN.replace(/\/$/, '');
  const nav = [['features', 'Features'], ['how-it-works', 'How it works'], ['pricing', 'Pricing'], ['download', 'Download']];
  const columns = [
    ['Product', [['/features/', 'Features'], ['/how-it-works/', 'How it works'], ['/pricing/', 'Pricing'],
      ['/download/', 'Download'], ['/download/#free-demo', 'Free demo']]],
    ['Company', [['/about/', 'About'], ['/contact/', 'Contact'], ['/activate/', 'Activate offline']]],
    ['Legal', [['/privacy/', 'Privacy'], ['/terms/', 'Terms'], ['/refund/', 'Refund policy'],
      ['/open-source/', 'Open-source licences']]],
  ];
  const pageTitle = route ? `${escape(title)} · ${escape(config.SITE_NAME)}`
    : `${escape(config.SITE_NAME)}: OMR sheets checked on your own PC`;
  return `<!doctype html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>${pageTitle}</title>
  <meta name="description" content="${escape(description)}">
  ${domain ? `<link rel="canonical" href="${escape(domain + href)}">` : ''}
  <meta property="og:title" content="${pageTitle}">
  <meta property="og:description" content="${escape(description)}">
  <meta property="og:type" content="website">
  <meta property="og:image" content="${escape(domain + assets['social.webp'])}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="CRATOR reading a filled answer sheet">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="theme-color" content="#0d1012">
  <meta name="crator-api" content="${escape(config.API_BASE)}">
  <link rel="icon" href="${assets['favicon.ico']}">
  <link rel="preload" href="${assets['geist-latin.woff2']}" as="font" type="font/woff2" crossorigin>
  <script src="${assets['theme.js']}"></script>
  <link rel="stylesheet" href="${assets['site.css']}">
  <noscript><link rel="stylesheet" href="${assets['no-script.css']}"></noscript>
  <script type="module" src="${assets['motion.mjs']}"></script>
  ${forms ? `<script type="module" src="${assets['forms.mjs']}"></script>` : ''}
</head>
<body>
  <a class="skip" href="#main">Skip to content</a>
  ${!production ? `<div class="draft">Launch preview: owner details and legal review pending.
    ${unfilled.includes('API_BASE') ? ` Service address: ${ph('API_BASE')}` : ''}</div>` : ''}
  <header class="site-header">
    <div class="wrap header-row">
      <a class="brand" href="/" aria-label="CRATOR home">
        <img src="${assets['logo.webp']}" width="30" height="30" alt="">${escape(config.SITE_NAME)}<small>OMR Solution</small>
      </a>
      <button class="icon-button theme-toggle" type="button" data-theme-toggle aria-label="Switch to light mode" aria-pressed="false">
        <svg class="theme-sun icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></svg>
        <svg class="theme-moon icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 15.5A9 9 0 0 1 8.5 4 9 9 0 1 0 20 15.5Z"/></svg>
      </button>
      <button class="menu-toggle" type="button" aria-expanded="false" aria-controls="main-nav">
        ${icon('List')}<span>Menu</span>
      </button>
      <nav class="nav" id="main-nav" aria-label="Main">
        ${nav.map(([r, text]) => `<a href="/${r}/" ${r === route ? 'aria-current="page"' : ''}>${text}</a>`).join('\n')}
        <a data-sales-cta class="button" href="/download/#free-demo">Free demo</a>
      </nav>
    </div>
  </header>
  <main id="main" tabindex="-1">${body}</main>
  <footer class="footer">
    <div class="wrap">
      <div class="footer-grid">
        <div>
          <a class="brand" href="/"><img src="${assets['logo.webp']}" width="30" height="30" alt="">${
            escape(config.SITE_NAME)}</a>
          <p>OMR sheets checked on your own PC.</p>
          <p>© 2026 ${ph('BUSINESS_NAME')}, a venture of ${ph('PARENT_BUSINESS_NAME')}. All rights reserved.</p>
        </div>
        ${columns.map(([heading, links]) => `<div><h2>${heading}</h2><ul>${
          links.map(([href, text]) => `<li><a${href.startsWith('/download/') ? ' data-sales-cta class="sales-link"' : ''} href="${href}">${text}</a></li>`).join('')}</ul></div>`).join('\n')}
      </div>
      <div class="footer-base">
        <span>No cookies. No advertising.</span>
        <span>Made for schools and coaching institutes in India.</span>
      </div>
    </div>
  </footer>
</body>
</html>`;
}
