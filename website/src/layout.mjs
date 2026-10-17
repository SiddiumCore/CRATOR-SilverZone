import {icon} from './icons.mjs';

export function pageLayout({route, title, body, forms, description, config, values, unfilled, production, assets, ph, escape}) {
  const href = route ? `/${route}/` : '/';
  const domain = unfilled.includes('WEBSITE_DOMAIN') ? '' : values.WEBSITE_DOMAIN.replace(/\/$/, '');
  const nav = [['', 'Home'], ['features', 'Features'], ['how-it-works', 'How it works'], ['pricing', 'Pricing'],
    ['download', 'Download']];
  const columns = [
    ['Product', [['/features/', 'Features'], ['/how-it-works/', 'How it works'], ['/pricing/', 'Pricing'],
      ['/download/', 'Download'], ['/download/#free-demo', 'Free demo'], ['/#faq', 'FAQ']]],
    ['Company', [['/about/', 'About'], ['/contact/', 'Contact'], ['/activate/', 'Activate offline']]],
    ['Legal', [['/privacy/', 'Privacy'], ['/terms/', 'Terms'], ['/refund/', 'Refund policy'],
      ['/open-source/', 'Open-source licences']]],
  ];
  const buy = config.CHECKOUT_OPEN && route.startsWith('buy');
  if (config.CHECKOUT_OPEN) columns[0][1].splice(3, 0, ['/buy/', 'Buy']);
  const pageTitle = route ? `${escape(title)} · ${escape(config.SITE_NAME)}`
    : `${escape(config.SITE_NAME)}: OMR sheets checked on your own PC`;
  return `<!doctype html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>${pageTitle}</title>
  <meta name="description" content="${escape(description)}">${buy || config.TEST_SITE ? '\n  <meta name="robots" content="noindex">' : ''}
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
  <link rel="stylesheet" href="${assets['site.css']}">${buy || config.TEST_SITE ? `\n  <link rel="stylesheet" href="${assets['buy.css']}">` : ''}
  <noscript><link rel="stylesheet" href="${assets['no-script.css']}"></noscript>
  <script type="module" src="${assets['motion.mjs']}"></script>
  ${forms ? `<script type="module" src="${assets['forms.mjs']}"></script>` : ''}
  ${route === 'download' ? `<script type="module" src="${assets['download-os.mjs']}"></script>` : ''}${buy ? `\n  <script type="module" src="${assets['buy.mjs']}"></script>` : ''}
</head>
<body>
  <a class="skip" href="#main">Skip to content</a>${config.TEST_SITE ? '\n  <div class="test-site-bar">Test site: payments use Cashfree’s test mode, no real money</div>' : ''}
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
        ${nav.map(([r, text]) => `<a href="${r ? `/${r}/` : '/'}" ${r === route ? 'aria-current="page"' : ''}>${text}</a>`).join('\n')}
        <a data-sales-cta class="button" href="/download/#free-demo">Free demo</a>
      </nav>
    </div>
  </header>
  <main id="main" tabindex="-1">${body}</main>
  ${body.includes('data-buy-open') ? `<dialog class="buy-dialog" id="buy-contact" aria-labelledby="buy-title">
    <header class="dialog-head"><h2 id="buy-title">${config.CHECKOUT_OPEN ? 'For schools paying by purchase order or bank transfer' : 'Talk to us to buy'}</h2>
      <button class="icon-button" type="button" data-buy-close aria-label="Close contact details">${icon('X')}</button></header>
    <div class="buy-links">
      <a href="mailto:shop.eleway@gmail.com"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 5h18v14H3Z M3 5l9 7 9-7" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg><span><small>Email</small>shop.eleway@gmail.com</span></a>
      <a href="https://wa.me/917838944917"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20.5 3.5a11.8 11.8 0 0 0-18.6 14L.3 23.7l6.4-1.7a11.8 11.8 0 0 0 17.1-10.5c0-3.1-1.2-6-3.3-8ZM12 21.4a9.7 9.7 0 0 1-4.9-1.3l-.4-.2-3.8 1 1-3.7-.3-.4a9.8 9.8 0 1 1 8.4 4.6Zm5.4-7.3c-.3-.2-1.7-.8-2-.9-.2-.1-.4-.2-.6.1l-.9 1.1c-.2.2-.3.2-.6.1-1.7-.8-2.8-1.5-3.9-3.4-.3-.5.3-.5.8-1.6.1-.2 0-.4 0-.6l-.9-2.1c-.2-.5-.5-.4-.6-.4h-.6c-.2 0-.5.1-.7.3-.3.3-.9.9-.9 2.2s.9 2.6 1.1 2.8c.1.2 1.9 2.9 4.6 4.1 1.7.7 2.4.8 3.2.7.5-.1 1.7-.7 1.9-1.4.3-.7.3-1.3.2-1.4-.1-.1-.3-.2-.6-.4Z"/></svg><span><small>WhatsApp</small>+91 78389 44917</span></a>
    </div>
  </dialog>` : ''}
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
          links.map(([href, text]) => `<li><a${href.startsWith('/download/') || href === '/buy/' ? ' data-sales-cta class="sales-link"' : ''} href="${href}">${text}</a></li>`).join('')}</ul></div>`).join('\n')}
      </div>
      <div class="footer-base">
        <span>No cookies. No advertising.</span>
      </div>
    </div>
  </footer>
</body>
</html>`;
}
