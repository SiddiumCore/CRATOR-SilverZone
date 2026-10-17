import {icon} from './icons.mjs';

// The Download page: one card per computer (the visitor's lights up, src/download-os.mjs), the free demo, and the
// install steps for Windows and Mac. The operating-system screens are drawn here (marked as pictures); the CRATOR
// screen is a real capture (make_download_shots.py).

const fileOf = url => {
  try { return decodeURIComponent(new URL(url).pathname.split('/').pop()); } catch { return ''; }
};
const versionOf = url => (String(url).match(/\/download\/v(\d+\.\d+\.\d+)\//) || [])[1] || '';

// A click target in a picture, with the pointer on it.
const cursor = `<i class="mk-cursor">${icon('CursorFill')}</i>`;
const target = (text, className = 'mk-btn') => `<span class="${className} mk-target">${text}${cursor}</span>`;

function windowsScreens(file, version) {
  const name = file || 'CRATOR-Setup.exe';
  return {
    download: `<div class="mk mk-edge">
  <div class="mk-browser">
    <div class="mk-tabs"><span class="mk-tab">CRATOR · Download</span></div>
    <div class="mk-toolbar"><span class="mk-url">crator.eleway.in/download/</span><span class="mk-tool">${icon('DownloadSimple')}</span></div>
    <div class="mk-page"><i></i><i></i><i></i><i class="short"></i></div>
  </div>
  <div class="mk-flyout">
    <div class="mk-flyout-head">Downloads</div>
    <div class="mk-dl-item"><span class="mk-file">${icon('Package')}</span>
      <p><b>${name}</b> isn't commonly downloaded. Make sure you trust ${name} before you open it.</p></div>
    <div class="mk-dl-actions"><span class="mk-btn">Delete</span><span class="mk-btn mk-dots">···</span></div>
    <div class="mk-menu">${target('Keep', 'mk-menu-item')}<span class="mk-menu-item">Report this file as safe</span></div>
  </div>
</div>`,
    smartscreen: `<div class="mk mk-ss-scene">
  <div class="mk-ss">
    <span class="mk-ss-close">✕</span>
    <p class="mk-ss-title">Windows protected your PC</p>
    <p>Microsoft Defender SmartScreen prevented an unrecognized app from starting. Running this app might put your PC at risk.</p>
    <p class="mk-ss-facts"><span>App:</span> ${name}<br><span>Publisher:</span> Unknown publisher</p>
    <div class="mk-ss-buttons">${target('Run anyway', 'mk-ss-btn')}<span class="mk-ss-btn">Don't run</span></div>
  </div>
</div>`,
    mode: `<div class="mk mk-center">
  <div class="mk-win mk-task">
    <div class="mk-titlebar"><span>Select Setup Install Mode</span><span class="mk-caption"><i>✕</i></span></div>
    <div class="mk-task-body">
      <p class="mk-instruction">Select install mode</p>
      <p>CRATOR can be installed for you only, or for all users (requires administrative privileges).</p>
      ${target('<b>→</b> Install for me only (recommended)', 'mk-command')}
      <span class="mk-command"><b>→</b> Install for all users</span>
    </div>
    <div class="mk-task-foot"><span class="mk-btn">Cancel</span></div>
  </div>
</div>`,
    ready: `<div class="mk mk-center">
  <div class="mk-win mk-wizard">
    <div class="mk-titlebar"><span>Setup - CRATOR</span><span class="mk-caption"><i>–</i><i>▢</i><i>✕</i></span></div>
    <div class="mk-wiz-head"><b>Ready to Install</b><span>Setup is now ready to begin installing CRATOR on your computer.</span></div>
    <div class="mk-wiz-body">
      <p>Click Install to continue with the installation, or click Back if you want to review or change any settings.</p>
      <div class="mk-memo">Install CRATOR${version ? ` ${version}` : ''} in:<br>C:\\Users\\You\\AppData\\Local\\Programs\\CRATOR<br><br>Your templates and settings will be kept. You accept the Terms when you activate CRATOR.</div>
    </div>
    <div class="mk-wiz-foot"><span class="mk-btn">&lt; Back</span>${target('Install', 'mk-btn mk-primary')}<span class="mk-btn">Cancel</span></div>
  </div>
</div>`,
  };
}

function macScreens(file, logo) {
  const zip = file || 'CRATOR-mac-arm64.zip';
  const app = `<img class="mk-app" src="${logo}" alt="" width="96" height="96">`;
  const sidebar = selected => `<div class="mk-side"><span class="mk-lights"><i></i><i></i><i></i></span>
      <span class="mk-side-head">Favorites</span>${['Recents', 'Applications', 'Desktop', 'Documents', 'Downloads'].map(item =>
        item === selected ? `<span class="mk-side-item sel">${item}</span>`
          : item === 'Applications' && selected === 'drop' ? `<span class="mk-side-item mk-drop mk-target">${item}</span>`
            : `<span class="mk-side-item">${item}</span>`).join('')}</div>`;
  return {
    unzip: `<div class="mk mk-mac-scene">
  <div class="mk-mac">
    ${sidebar('Downloads')}
    <div class="mk-main"><div class="mk-mac-bar"><span>‹ ›</span><b>Downloads</b></div>
      <div class="mk-icons">
        <span class="mk-item"><span class="mk-zip">${icon('FileZip')}</span><span class="mk-label">${zip}</span></span>
        <span class="mk-item mk-picked"><span class="mk-target mk-app-wrap">${app}${cursor}</span><span class="mk-label">OMR CRATOR</span></span>
      </div>
    </div>
  </div>
</div>`,
    drag: `<div class="mk mk-mac-scene">
  <div class="mk-mac">
    ${sidebar('drop')}
    <div class="mk-main"><div class="mk-mac-bar"><span>‹ ›</span><b>Downloads</b></div>
      <div class="mk-icons">
        <span class="mk-item"><span class="mk-zip">${icon('FileZip')}</span><span class="mk-label">${zip}</span></span>
        <span class="mk-item mk-ghost">${app}<span class="mk-label">OMR CRATOR</span></span>
      </div>
      <svg class="mk-drag" viewBox="0 0 100 60" preserveAspectRatio="none" aria-hidden="true"><path d="M92 18 C 70 -2, 30 -4, 6 8"/></svg>
      <span class="mk-dragged">${app}${cursor}</span>
    </div>
  </div>
</div>`,
    alert: `<div class="mk mk-mac-scene mk-dim">
  <div class="mk-alert">
    ${app}
    <b>“OMR CRATOR” Not Opened</b>
    <p>Apple could not verify “OMR CRATOR” is free of malware that may harm your Mac or compromise your privacy.</p>
    ${target('Done', 'mk-mac-btn mk-default')}
    <span class="mk-mac-btn">Move to Trash</span>
  </div>
</div>`,
    settings: `<div class="mk mk-mac-scene">
  <div class="mk-mac mk-settings">
    <div class="mk-side"><span class="mk-lights"><i></i><i></i><i></i></span><span class="mk-search">Search</span>${
      ['General', 'Appearance', 'Accessibility', 'Displays', 'Notifications', 'Privacy &amp; Security', 'Desktop &amp; Dock']
        .map(item => `<span class="mk-side-item${item.startsWith('Privacy') ? ' sel blue' : ''}">${item}</span>`).join('')}</div>
    <div class="mk-main mk-pane">
      <b class="mk-pane-title">Privacy &amp; Security</b>
      <span class="mk-group-title">Security</span>
      <div class="mk-group"><p>“OMR CRATOR” was blocked to protect your Mac.</p>${target('Open Anyway', 'mk-mac-btn mk-small')}</div>
    </div>
  </div>
</div>`,
  };
}

// The real CRATOR screen, in the browser window it opens in; light or dark like the page.
function startScreen(assets, manifest) {
  const img = (theme, className) => {
    const {variants} = manifest[`download-start-${theme}`];
    const largest = variants.at(-1);
    return `<img class="${className}" src="${assets[largest.file]}" srcset="${variants.map(v => `${assets[v.file]} ${v.width}w`).join(', ')}"
      sizes="(max-width: 860px) calc(100vw - 80px), 560px" width="${largest.width}" height="${largest.height}" loading="lazy" decoding="async"
      alt="CRATOR's Start using CRATOR window, filled in with example details, with the Start free demo button">`;
  };
  return `<div class="browser-frame">
    <div class="browser-bar"><span class="browser-dots"><i></i><i></i><i></i></span><span class="browser-url">127.0.0.1:5757</span></div>
    ${img('dark', 'only-dark')}${img('light', 'only-light')}
  </div>`;
}

// A drawn picture is one image to assistive technology (its label); the real screen keeps its own alt text.
const step = (number, title, text, picture, {label = '', wall = '', final = false} = {}) => `<li class="install-step${
  final ? ' final' : ''}">
  <figure class="shot${wall ? ` ${wall}` : ''}${final ? ' shot-real' : ''}"${label ? ` role="img" aria-label="${label}"` : ''}>${picture}</figure>
  <div class="install-text"><span class="how-number">${number}</span><h4>${title}</h4><p>${text}</p></div>
</li>`;

export function downloadPage({values, unfilled, config, assets, manifest, ph, escape}) {
  const windowsFile = unfilled.includes('DOWNLOAD_URL') ? '' : fileOf(values.DOWNLOAD_URL);
  const macFile = unfilled.includes('MAC_DOWNLOAD_URL') ? '' : fileOf(values.MAC_DOWNLOAD_URL);
  const windowsVersion = versionOf(values.DOWNLOAD_URL);
  const macVersion = versionOf(values.MAC_DOWNLOAD_URL);
  // A preview without a link shows the missing setting (and, before sales open, the inert button).
  const button = (key, label, linkLabel) => unfilled.includes(key)
    ? `<p class="hint">${linkLabel}: ${ph(key)}</p>${!config.SALES_OPEN ? `<a data-sales-cta class="button" href="/download/">${label}</a>` : ''}`
    : `<a data-sales-cta class="button" href="${escape(values[key])}">${label}</a>`;
  const checksum = (id, label, key) => `<details class="checksum">
      <summary>${icon('ShieldCheck')}Check the download</summary>
      <p>${label} SHA-256: <span class="download-code" id="${id}">${ph(key)}</span></p>
      <button class="copy-button" type="button" data-copy="${id}" hidden>${icon('Copy')}<span>Copy</span></button>
      <p class="hint">Compare it with your downloaded file's SHA-256 before opening it.</p>
    </details>`;
  const facts = items => `<dl class="platform-facts">${items.filter(([, value]) => value)
    .map(([term, value]) => `<div><dt>${term}</dt><dd>${value}</dd></div>`).join('')}</dl>`;
  const win = windowsScreens(windowsFile, windowsVersion);
  const mac = macScreens(macFile, assets['logo.webp']);
  const start = startScreen(assets, manifest);
  return `<div class="page-head download-head">
<h1>Download CRATOR</h1>
<p class="lead">Start with the free demo on the computer you will use for your sheets. The same CRATOR for Windows and Mac.</p>
</div>
<div id="free-demo" class="download-start">
<p class="os-phone-hint" data-os-phone hidden>${icon('Info')}<span>CRATOR runs on a Windows PC or a Mac. Open this page on the computer you will use.</span></p>
<div class="platforms">
<article class="platform" data-platform="windows" aria-labelledby="platform-windows">
  <header class="platform-head">
    <span class="platform-icon">${icon('Desktop')}</span>
    <div><h2 id="platform-windows">Windows</h2><p>Windows 10 or 11, 64-bit</p></div>
    <span class="platform-badge" data-os-badge hidden>${icon('Check')}Your computer</span>
  </header>
  ${facts([['Version', windowsVersion], ['File', 'Installer (.exe)'], ['Administrator', 'Not needed']])}
  ${button('DOWNLOAD_URL', `${icon('DownloadSimple')}Download CRATOR for Windows`, 'Installer link')}
  <a class="text-link" href="#install" data-install-link="windows">How to install on Windows ${icon('ArrowDown')}</a>
  ${checksum('sha-windows', 'Installer', 'DOWNLOAD_SHA256')}
</article>
<article class="platform" data-platform="mac" aria-labelledby="platform-mac">
  <header class="platform-head">
    <span class="platform-icon">${icon('Laptop')}</span>
    <div><h2 id="platform-mac">Mac</h2><p>Apple silicon (M1 or newer), macOS 14 Sonoma or newer</p></div>
    <span class="platform-badge" data-os-badge hidden>${icon('Check')}Your computer</span>
  </header>
  ${facts([['Version', macVersion], ['File', 'ZIP'], ['First start', 'A few minutes']])}
  ${button('MAC_DOWNLOAD_URL', `${icon('DownloadSimple')}Download CRATOR for Mac`, 'Mac ZIP link')}
  <a class="text-link" href="#install" data-install-link="mac">How to install on a Mac ${icon('ArrowDown')}</a>
  ${checksum('sha-mac', 'Mac ZIP', 'MAC_DOWNLOAD_SHA256')}
</article>
</div>
<section class="demo-start" aria-labelledby="demo-title">
  <h2 id="demo-title">Start your free demo</h2>
  <ol class="demo-steps">
    <li><span class="how-number">1</span><div><strong>Download and install CRATOR</strong><span>Choose your computer above, then follow its steps below.</span></div></li>
    <li><span class="how-number">2</span><div><strong>Press Start free demo</strong><span>Open it. Enter your school name, your name, mobile number and e-mail, agree to the Terms and Privacy policy, and press <b>Start free demo</b>.</span></div></li>
    <li><span class="how-number">3</span><div><strong>10,000 scans or 7 days</strong><span>Whichever comes first. No key needed.</span></div></li>
  </ol>
  <p class="demo-fine">GST and billing details are optional. One free demo per PC. The demo needs the internet. Outputs carry a small CRATOR DEMO mark. Saving templates to share needs a licence.</p>
</section>
</div>
<section class="install" id="install" aria-labelledby="install-title">
  <div class="install-head">
    <div>
      <h2 id="install-title">Install CRATOR</h2>
      <p>Five steps on either computer. The pictures show what to look for; your screen may look slightly different.</p>
    </div>
    <div class="os-tabs" role="tablist" aria-label="Install steps for">
      <button type="button" role="tab" id="tab-windows" aria-controls="install-windows" aria-selected="true" data-install-tab="windows">${icon('Desktop')}Windows</button>
      <button type="button" role="tab" id="tab-mac" aria-controls="install-mac" aria-selected="false" data-install-tab="mac" tabindex="-1">${icon('Laptop')}Mac</button>
    </div>
  </div>
  <div class="install-panel" id="install-windows" role="tabpanel" aria-labelledby="tab-windows">
    <h3 class="install-panel-title">On Windows</h3>
    <ol class="install-steps">
      ${step(1, 'Download the installer', `Choose <b>Download CRATOR for Windows</b>. If your browser says the file isn't commonly downloaded, open Downloads, choose the file's <b>three dots</b>, then <b>Keep</b> and <b>Keep anyway</b>.`,
        win.download, {label: "Picture: the browser's Downloads list, with Keep chosen in the file's menu", wall: 'shot-win'})}
      ${step(2, 'Open it', `Open the installer from Downloads. If <b>Windows protected your PC</b> appears, check that the app is CRATOR's installer, choose <b>More info</b>, then <b>Run anyway</b>.`,
        win.smartscreen, {label: 'Picture: Windows SmartScreen after More info, with Run anyway', wall: 'shot-win'})}
      ${step(3, 'Install it for you', `Choose <b>Install for me only (recommended)</b>. It needs no administrator password.`,
        win.mode, {label: 'Picture: the installer asking for the install mode, with Install for me only chosen', wall: 'shot-win'})}
      ${step(4, 'Finish setup', `Keep the folder the installer suggests and choose <b>Next</b>, then <b>Install</b> and <b>Finish</b>. Tick <b>Create a desktop shortcut</b> on the way if you want one.`,
        win.ready, {label: 'Picture: the installer ready to install CRATOR, with Install', wall: 'shot-win'})}
      ${step(5, 'Start your free demo', `Open <b>CRATOR</b> from the Start menu. It opens in your web browser: enter your details and press <b>Start free demo</b>.`,
        start, {final: true})}
    </ol>
    <div class="notice install-notice">${icon('Info')}<div><h4>If Windows blocks the app</h4>
      <p>Windows 11 Smart App Control may block a new app without a Run anyway button. Keep your security settings on. <a href="/contact/">Contact us for help.</a></p></div></div>
  </div>
  <div class="install-panel" id="install-mac" role="tabpanel" aria-labelledby="tab-mac">
    <h3 class="install-panel-title">On a Mac</h3>
    <div class="install-time">${icon('Clock')}<div><h4>Plan a few minutes for the first start</h4>
      <p>macOS checks every new app before it first opens, and asks you to allow OMR CRATOR once in System Settings. You only do this once. (This step disappears once the Mac app is notarized by Apple.) After that, OMR CRATOR opens in seconds.</p></div></div>
    <ol class="install-steps">
      ${step(1, 'Download and open the ZIP', `Choose <b>Download CRATOR for Mac</b>. In Downloads, double-click ${macFile ? `<b>${macFile}</b>` : 'the ZIP'}: <b>OMR CRATOR</b> appears next to it (Safari may open the ZIP for you).`,
        mac.unzip, {label: 'Picture: Finder showing the downloaded ZIP and OMR CRATOR in Downloads', wall: 'shot-mac'})}
      ${step(2, 'Move it to Applications', `Drag <b>OMR CRATOR</b> onto <b>Applications</b> in the Finder sidebar.`,
        mac.drag, {label: 'Picture: OMR CRATOR dragged onto Applications in the Finder sidebar', wall: 'shot-mac'})}
      ${step(3, 'Open it once', `Open OMR CRATOR from Applications. macOS says it cannot verify the app: choose <b>Done</b>.`,
        mac.alert, {label: 'Picture: the macOS message that OMR CRATOR was not opened, with Done', wall: 'shot-mac'})}
      ${step(4, 'Allow it in System Settings', `Open <b>System Settings → Privacy &amp; Security</b>, scroll to "OMR CRATOR was blocked" and choose <b>Open Anyway</b>, then confirm with Touch ID or your password.`,
        mac.settings, {label: 'Picture: Privacy and Security settings with Open Anyway for OMR CRATOR', wall: 'shot-mac'})}
      ${step(5, 'Start your free demo', `OMR CRATOR opens in your web browser and its icon stays in the Dock. If macOS asks whether it may use your Downloads or Documents folder, choose <b>Allow</b>. Then press <b>Start free demo</b>.`,
        start, {final: true})}
    </ol>
  </div>
</section>
<section class="download-more" aria-labelledby="requirements-title">
  <div class="requirements">
    <h2 id="requirements-title">System requirements</h2>
    <p class="requirements-lead">A 64-bit Windows 10 or 11 PC, or a Mac with Apple silicon (M1 or newer) and macOS 14 Sonoma or newer.</p>
    <ul class="requirements-list">
      <li>${icon('Images')}<span>Clear JPG, PNG, TIFF, BMP or WebP scans. Keep the four corner marks visible.</span></li>
      <li>${icon('Folder')}<span>Space for your scans, results and backups. Try the demo on your PC before buying.</span></li>
      <li>${icon('WifiSlash')}<span>The demo needs the internet. After purchase, activate once. CRATOR then works offline forever.</span></li>
      <li>${icon('Sparkle')}<span>Google AI and update downloads use the internet only when you choose them.</span></li>
    </ul>
  </div>
  <div class="download-side">
    <div class="card"><h3>${icon('ArrowCounterClockwise')}Updates</h3><p>Your purchase includes 1 year of updates. Renew updates later if you want. Your version keeps working forever.</p></div>
    <div class="card"><h3>${icon('ShieldCheck')}Check your download</h3><p>Each download's SHA-256 is under <b>Check the download</b> on its card. Check that your downloaded file's SHA-256 matches before opening it.</p></div>
    <div class="card"><h3>${icon('Info')}Need a hand?</h3><p>Stuck on a step? <a href="/contact/">Contact us</a> and we will walk you through it.</p></div>
  </div>
</section>`;
}
