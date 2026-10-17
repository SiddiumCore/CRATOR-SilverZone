// The Download page: light up the card of the computer this page is open on, open its install steps, and copy a
// checksum on request. The operating system is read in the browser only; nothing is stored or sent.
const agent = navigator.userAgent || '';
const platform = (navigator.userAgentData && navigator.userAgentData.platform) || navigator.platform || '';
// iPadOS asks for desktop sites as a Mac with a touch screen.
const tablet = /Mac/i.test(platform) && navigator.maxTouchPoints > 1;
const os = /iPhone|iPad|iPod|Android/i.test(agent) || tablet ? 'phone'
  : /Win/i.test(platform) || /Windows/.test(agent) ? 'windows'
    : /Mac/i.test(platform) || /Macintosh/.test(agent) ? 'mac' : '';

for (const card of document.querySelectorAll('[data-platform]')) {
  if (card.dataset.platform !== os) continue;
  card.classList.add('this-os');
  card.querySelector('[data-os-badge]')?.removeAttribute('hidden');
}
if (os === 'phone') document.querySelector('[data-os-phone]')?.removeAttribute('hidden');

const tabs = [...document.querySelectorAll('[data-install-tab]')];
function show(name, focus = false) {
  for (const tab of tabs) {
    const on = tab.dataset.installTab === name;
    tab.setAttribute('aria-selected', String(on));
    tab.tabIndex = on ? 0 : -1;
    document.getElementById(tab.getAttribute('aria-controls')).hidden = !on;
    if (on && focus) tab.focus();
  }
}
if (tabs.length) {
  tabs.find(tab => tab.dataset.installTab === os)?.classList.add('this-os');
  const asked = /^#install-(windows|mac)$/.exec(location.hash);
  show(asked ? asked[1] : os === 'mac' ? 'mac' : 'windows');
  for (const tab of tabs) {
    tab.addEventListener('click', () => show(tab.dataset.installTab));
    tab.addEventListener('keydown', event => {
      const index = tabs.indexOf(tab);
      const next = {ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      show(tabs[(next + tabs.length) % tabs.length].dataset.installTab, true);
    });
  }
  for (const link of document.querySelectorAll('[data-install-link]')) {
    link.addEventListener('click', () => show(link.dataset.installLink));
  }
}

for (const button of document.querySelectorAll('[data-copy]')) {
  const code = document.getElementById(button.dataset.copy);
  const label = button.querySelector('span');
  if (!code || !label) continue;
  button.hidden = false;
  let timer;
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(code.textContent.trim());
      label.textContent = 'Copied';
    } catch {
      // No clipboard (an older browser or a blocked permission): select it for Ctrl+C / Cmd+C.
      const range = document.createRange();
      range.selectNodeContents(code);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      label.textContent = 'Selected';
    }
    clearTimeout(timer);
    timer = setTimeout(() => { label.textContent = 'Copy'; }, 2200);
  });
}
