// CRATOR website motion. Every animation explains the product or confirms an action; content never waits for it.
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const indian = (number, decimals = 0) => Number(number).toLocaleString('en-IN',
  {minimumFractionDigits: decimals, maximumFractionDigits: decimals});

document.documentElement.classList.add('js');

const themeToggle = document.querySelector('[data-theme-toggle]');
const showTheme = () => {
  const light = document.documentElement.dataset.theme === 'light';
  themeToggle?.setAttribute('aria-pressed', String(light));
  themeToggle?.setAttribute('aria-label', light ? 'Switch to dark mode' : 'Switch to light mode');
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', light ? '#fafaf9' : '#0d1012');
};
showTheme();

const speedDialog = document.querySelector('#timed-pc');
for (const link of document.querySelectorAll('[data-speed-open]')) {
  link.addEventListener('click', event => {
    event.preventDefault();
    speedDialog.showModal();
  });
}
speedDialog?.querySelector('[data-speed-close]').addEventListener('click', () => speedDialog.close());
speedDialog?.addEventListener('keydown', event => {
  if (event.key !== 'Tab') return;
  const first = speedDialog.querySelector('[data-speed-close]');
  const last = speedDialog.querySelector('a');
  if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
  else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
});
speedDialog?.addEventListener('click', event => {
  if (event.target === speedDialog) {
    const box = speedDialog.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) speedDialog.close();
  }
});
themeToggle?.addEventListener('click', () => {
  const theme = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
  document.documentElement.dataset.theme = theme;
  try { localStorage.setItem('crator-site-theme', theme); } catch {}
  showTheme();
});

const indexNav = document.querySelector('.home-index');
const indexLinks = [...document.querySelectorAll('.home-index a')];
if (indexLinks.length) {
  const sections = indexLinks.map(link => document.querySelector(link.getAttribute('href')));
  const wide = matchMedia('(min-width: 1320px)');
  const headerHeight = () => parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header'));
  // Once its bar has scrolled under the header, the index docks to the left (wide screens), so the header stays thin.
  const dock = () => indexNav.classList.toggle('docked',
    wide.matches && indexNav.parentElement.getBoundingClientRect().bottom < headerHeight());
  addEventListener('scroll', dock, {passive: true});
  wide.addEventListener('change', dock);
  dock();
  const highlight = () => {
    const top = headerHeight() + 80;
    let current = sections[0];
    for (const section of sections) if (section.getBoundingClientRect().top <= top + 20) current = section;
    for (const link of indexLinks) {
      if (link.hash === `#${current.id}`) {
        if (!link.hasAttribute('aria-current') && !indexNav.classList.contains('docked')) {
          const row = link.parentElement;
          const box = link.getBoundingClientRect();
          const bounds = row.getBoundingClientRect();
          if (box.left < bounds.left || box.right > bounds.right) {
            row.scrollTo({left: row.scrollLeft + box.left - bounds.left - (row.clientWidth - box.width) / 2});
          }
        }
        link.setAttribute('aria-current', 'location');
      }
      else link.removeAttribute('aria-current');
    }
  };
  addEventListener('scroll', highlight, {passive: true});
  highlight();
}

// Some decoders reject a source after selection. Retry the matching MP4 once.
for (const video of document.querySelectorAll('video[data-clip]')) {
  video.addEventListener('error', () => {
    const sources = [...video.querySelectorAll('source')];
    const mp4 = sources.find(source => source.type === 'video/mp4' && (!source.media || matchMedia(source.media).matches));
    if (!mp4 || video.src === mp4.src) return;
    video.src = mp4.src;
    video.load();
    video.play().catch(() => {});
  });
}

// Header: a hairline once the page has scrolled.
const header = document.querySelector('.site-header');
if (header) {
  const sentinel = document.createElement('div');
  sentinel.setAttribute('aria-hidden', 'true');
  document.body.prepend(sentinel);
  new IntersectionObserver(([entry]) => header.classList.toggle('scrolled', !entry.isIntersecting)).observe(sentinel);
}

// Mobile menu.
const toggle = document.querySelector('.menu-toggle');
const menu = document.getElementById('main-nav');
if (toggle && menu) {
  const close = () => {
    menu.classList.remove('open');
    toggle.setAttribute('aria-expanded', 'false');
  };
  toggle.addEventListener('click', () => {
    const open = !menu.classList.contains('open');
    menu.classList.toggle('open', open);
    toggle.setAttribute('aria-expanded', String(open));
  });
  menu.addEventListener('click', event => {
    if (event.target.closest('a')) close();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') close();
  });
}

// Gentle reveal for content below the first screen. Anything already visible is never hidden.
const reveals = [...document.querySelectorAll('.reveal')];
if (!reduced.matches && reveals.length) {
  const seen = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (entry.isIntersecting) {
        entry.target.classList.add('in');
        seen.unobserve(entry.target);
      }
    }
  }, {rootMargin: '0px 0px -8% 0px'});
  for (const element of reveals) {
    if (element.getBoundingClientRect().top > innerHeight) {
      element.classList.add('pending');
      seen.observe(element);
    }
  }
}

// Run `start` while `element` is on screen and the tab is visible; `stop` otherwise.
function whileVisible(element, start, stop, threshold = 0.3) {
  let visible = false;
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (visible && !document.hidden) start();
    else stop();
  }, {threshold}).observe(element);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) stop();
    else if (visible) start();
  });
}

function countUp(element, target, decimals = 0, duration = 1100) {
  if (reduced.matches) {
    element.textContent = indian(target, decimals);
    return;
  }
  const started = performance.now();
  const run = now => {
    const progress = Math.min(1, (now - started) / duration);
    element.textContent = indian(target * (1 - Math.pow(1 - progress, 4)), decimals);
    if (progress < 1) requestAnimationFrame(run);
  };
  requestAnimationFrame(run);
}

// The film starts with sound only after a visitor presses its own control.
const film = document.querySelector('[data-film]');
if (film) {
  const video = film.querySelector('video');
  const button = film.querySelector('[data-film-toggle]');
  const status = film.querySelector('[role="status"]');
  const label = () => {
    film.classList.toggle('playing', !video.paused);
    film.classList.toggle('started', video.currentTime > 0 || !video.paused);
    button.setAttribute('aria-label', video.paused ? 'Play CRATOR film with sound' : 'Pause CRATOR film');
    status.textContent = video.paused ? (video.ended ? 'Film finished. Press play to watch again.' : '97 seconds · sound on when you press play') : 'Playing with sound';
  };
  for (const event of ['play', 'pause', 'ended']) video.addEventListener(event, label);
  button.addEventListener('click', async () => {
    if (!video.paused) { video.pause(); return; }
    video.muted = false;
    try { await video.play(); }
    catch { status.textContent = 'The film could not play. Press play to try again.'; }
  });
  video.addEventListener('error', () => { status.textContent = 'The film could not load. Press play to try again.'; });
  document.addEventListener('visibilitychange', () => { if (document.hidden) video.pause(); });
}

// Purchase enquiries work before the payment gateway opens.
const buyDialog = document.querySelector('#buy-contact');
if (buyDialog) {
  for (const button of document.querySelectorAll('[data-buy-open]')) button.addEventListener('click', () => buyDialog.showModal());
  buyDialog.querySelector('[data-buy-close]').addEventListener('click', () => buyDialog.close());
  buyDialog.addEventListener('click', event => {
    const box = buyDialog.getBoundingClientRect();
    if (event.target === buyDialog && (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom)) buyDialog.close();
  });
}

// ---------- Videos: play while on screen, with a pause button ----------
// Keep a separate poster above the decoder until a real frame is presented.
// Reduced motion uses the same manual controls, without starting automatically.
function autoplay(video) {
  let paused = false;
  let onScreen = false;
  const screen = video.closest('.screen');
  const poster = screen.querySelector('[data-clip-poster]');
  const button = screen.querySelector('[data-toggle]');
  video.controls = false;
  button.hidden = false;
  const label = () => {
    const playing = !video.paused;
    screen.classList.toggle('playing', playing);
    button.setAttribute('aria-label', playing ? 'Pause the video' : 'Play the video');
  };
  video.addEventListener('play', label);
  video.addEventListener('pause', label);
  video.addEventListener('emptied', () => { poster.hidden = false; });
  video.addEventListener('playing', () => {
    const shown = () => { if (!video.paused && video.readyState >= 2) poster.hidden = true; };
    if (video.requestVideoFrameCallback) video.requestVideoFrameCallback(shown);
    else shown();
  });
  label();
  const play = () => {
    if (paused || reduced.matches || !onScreen) return;
    video.preload = 'auto';
    video.play().catch(() => {});
  };
  whileVisible(video, () => {
    onScreen = true;
    play();
  }, () => {
    onScreen = false;
    video.pause();
  }, 0.35);
  const control = {
    get paused() { return paused; },
    set paused(value) {
      paused = value;
      if (value) video.pause();
      else {
        video.preload = 'auto';
        video.play().catch(() => {});
      }
    },
    play,
  };
  button.addEventListener('click', () => { control.paused = !video.paused; });
  return control;
}

// ---------- Designer: each part plays its own clip; the next part follows when one ends ----------
const designerSection = document.querySelector('[data-designer]');
if (designerSection) designer(designerSection);

function designer(panel) {
  const tabs = [...document.querySelectorAll('[data-clip-name]')];
  const video = panel.querySelector('video');
  let current = 0;
  const control = autoplay(video);
  video.loop = false;
  const select = (index, focus = false) => {
    current = (index + tabs.length) % tabs.length;
    tabs.forEach((tab, i) => {
      tab.setAttribute('aria-selected', String(i === current));
      tab.tabIndex = i === current ? 0 : -1;
      tab.querySelector('.part-bar').style.transform = 'scaleX(0)';
    });
    const tab = tabs[current];
    if (focus) tab.focus();
    panel.setAttribute('aria-labelledby', tab.id);
    video.removeAttribute('src');
    video.dataset.clip = tab.dataset.clipName;
    video.poster = tab.dataset.poster;
    const poster = panel.querySelector('[data-clip-poster]');
    poster.src = tab.dataset.poster;
    poster.hidden = false;
    video.replaceChildren(...[['phoneWebm', 'video/webm', true], ['phoneMp4', 'video/mp4', true],
      ['webm', 'video/webm'], ['mp4', 'video/mp4']].map(([key, type, phone]) => {
      const source = document.createElement('source');
      if (phone) source.media = '(max-width: 760px)';
      source.src = tab.dataset[key];
      source.type = type;
      return source;
    }));
    video.load();
    control.play();
  };
  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => {
      select(index);
      control.paused = false;
    });
    tab.addEventListener('keydown', event => {
      const step = {ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1}[event.key];
      if (step) {
        event.preventDefault();
        select(current + step, true);
      }
    });
  });
  video.addEventListener('timeupdate', () => {
    if (video.duration) tabs[current].querySelector('.part-bar').style.transform = `scaleX(${video.currentTime / video.duration})`;
  });
  video.addEventListener('ended', () => {
    if (!reduced.matches) setTimeout(() => select(current + 1), 700);
  });
}

// ---------- Auto-detect: what the app found on this sheet, drawn in one field at a time ----------
const detectRoot = document.querySelector('[data-detect]');
if (detectRoot) detector(detectRoot);

function detector(root) {
  const run = root.querySelector('[data-detect-run]');
  const reset = root.querySelector('[data-detect-reset]');
  const found = [...root.querySelectorAll('[data-found]')];
  const items = [...root.querySelectorAll('[data-found-item]')];
  const hint = root.querySelector('[data-detect-hint]');
  const beam = root.querySelector('[data-detect-scan]');
  const invite = root.querySelector('[data-click-me]');
  const height = Number(root.querySelector('[data-detect-height]').dataset.detectHeight);
  // The first look runs by itself; once the visitor uses the widget, nothing happens without them.
  let touched = false;
  let autoReset = 0;
  root.classList.add('ready');
  const select = index => {
    found.forEach((field, i) => field.classList.toggle('on', i === index));
    items.forEach((button, i) => button.setAttribute('aria-pressed', String(i === index)));
    root.classList.toggle('selected', index >= 0);
  };
  const reveal = index => {
    found[index].classList.add('visible');
    items[index].classList.add('found-item');
    items[index].disabled = false;
  };
  const use = () => {
    touched = true;
    clearTimeout(autoReset);
  };
  items.forEach((button, index) => button.addEventListener('click', () => { use(); select(index); }));
  found.forEach((field, index) => field.addEventListener('click', () => { if (!items[index].disabled) { use(); select(index); } }));
  const find = async ({auto = false} = {}) => {
    clearTimeout(autoReset);
    if (invite) invite.hidden = true;
    run.disabled = true;
    run.querySelector('span').textContent = 'Finding the fields…';
    root.setAttribute('aria-busy', 'true');
    select(-1);
    if (reduced.matches) found.forEach((_, i) => reveal(i));
    else {
      root.classList.add('scanning');
      const started = performance.now();
      await new Promise(resolve => {
        const sweep = now => {
          const progress = Math.min(1, (now - started) / 3600);
          beam.setAttribute('transform', `translate(0 ${progress * height})`);
          root.dataset.scanPosition = String(progress);
          found.forEach((field, index) => { if (Number(field.dataset.foundY) / height <= progress) reveal(index); });
          if (progress < 1) requestAnimationFrame(sweep);
          else resolve();
        };
        requestAnimationFrame(sweep);
      });
      root.classList.remove('scanning');
    }
    root.classList.add('done');
    root.setAttribute('aria-busy', 'false');
    run.hidden = true;
    reset.hidden = false;
    hint.hidden = false;
    run.disabled = false;
    run.querySelector('span').textContent = 'Find the fields';
    // Keep keyboard users at the result, with the field list next in tab order. An automatic run moves no focus.
    if (!auto && (document.activeElement === run || document.activeElement === document.body)) reset.focus({preventScroll: true});
    // After the automatic run, put the sheet back and invite the visitor to press the button themselves.
    if (auto) autoReset = setTimeout(() => { if (!touched) clear(); }, 4200);
  };
  const clear = ({focus = false} = {}) => {
    clearTimeout(autoReset);
    select(-1);
    root.classList.remove('done');
    found.forEach(field => field.classList.remove('visible'));
    items.forEach(button => { button.disabled = true; button.classList.remove('found-item'); });
    hint.hidden = true;
    reset.hidden = true;
    run.hidden = false;
    if (focus) run.focus({preventScroll: true});
    // Un-hiding restarts the hand-drawn animation.
    if (invite) invite.hidden = false;
  };
  run.addEventListener('click', () => { use(); find(); });
  reset.addEventListener('click', () => { use(); clear({focus: true}); });
  const firstLook = new IntersectionObserver(([entry]) => {
    if (!entry.isIntersecting) return;
    firstLook.disconnect();
    if (!touched) find({auto: true});
  }, {threshold: 0.35});
  firstLook.observe(root);
}

// ---------- Student analysis: the dialog the app shows for one student ----------
const analysisRoot = document.querySelector('[data-analysis]');
if (analysisRoot) analysis(analysisRoot);

function analysis(dialog) {
  const card = dialog.querySelector('[data-dialog-card]');
  const section = dialog.closest('section');
  // Each "click me!" above a tab goes once that tab has been opened, in this and every later student's dialog.
  const opened = new Set();
  const hideHints = () => {
    for (const view of opened) card.querySelector(`[data-tab-hint="${view}"]`)?.classList.add('seen');
  };
  const close = () => {
    dialog.classList.add('closing');
    setTimeout(() => {
      dialog.classList.remove('closing');
      dialog.close();
    }, reduced.matches ? 0 : 160);
  };
  const select = view => {
    const tabs = [...card.querySelectorAll('[data-view]')];
    const index = tabs.findIndex(tab => tab.dataset.view === view);
    tabs.forEach((tab, i) => {
      tab.setAttribute('aria-selected', String(i === index));
      tab.tabIndex = i === index ? 0 : -1;
    });
    card.querySelector('.segmented-thumb').style.transform = `translateX(${index * 100}%)`;
    for (const panel of card.querySelectorAll('[data-panel]')) panel.hidden = panel.dataset.panel !== view;
    opened.add(view);
    hideHints();
  };
  const animate = () => {
    for (const element of card.querySelectorAll('[data-count-to]')) {
      countUp(element, Number(element.dataset.countTo), Number(element.dataset.decimals || 0));
    }
    for (const marker of card.querySelectorAll('.sec-bar b')) marker.style.left = `${Number(marker.dataset.at) * 100}%`;
    card.querySelectorAll('.verdict').forEach((cell, index) => cell.style.setProperty('--i', String(index)));
    requestAnimationFrame(() => requestAnimationFrame(() => {
      for (const fill of card.querySelectorAll('.sec-bar i')) fill.style.transform = `scaleX(${fill.dataset.to})`;
      card.classList.add('shown');
    }));
  };
  section.addEventListener('click', event => {
    const opener = event.target.closest('[data-open]');
    if (!opener) return;
    const template = section.querySelector(`template[data-student="${opener.dataset.open}"]`);
    card.classList.remove('shown');
    card.replaceChildren(template.content.cloneNode(true));
    hideHints();
    const tabs = [...card.querySelectorAll('[data-view]')];
    tabs.forEach((tab, index) => {
      tab.tabIndex = index === 0 ? 0 : -1;
      tab.addEventListener('click', () => select(tab.dataset.view));
      tab.addEventListener('keydown', event => {
        const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1
          : event.key === 'ArrowRight' ? (index + 1) % tabs.length
          : event.key === 'ArrowLeft' ? (index + tabs.length - 1) % tabs.length : -1;
        if (next < 0) return;
        event.preventDefault();
        select(tabs[next].dataset.view);
        tabs[next].focus();
      });
    });
    card.querySelector('[data-close]').addEventListener('click', close);
    const hint = section.querySelector('[data-analysis-hint]');
    if (hint) hint.hidden = true;
    section.querySelector('.analysis-invite')?.classList.remove('analysis-invite');
    dialog.showModal();
    animate();
  });
  dialog.addEventListener('click', event => {
    if (event.target === dialog) close();
  });
  dialog.addEventListener('cancel', event => {
    event.preventDefault();
    close();
  });
}

// ---------- Speed figures count up once ----------
const figures = [...document.querySelectorAll('.figure [data-count-to]')];
if (figures.length && !reduced.matches) {
  const counted = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      counted.unobserve(entry.target);
      countUp(entry.target, Number(entry.target.dataset.countTo), 0, 1400);
    }
  }, {threshold: 0.6});
  figures.forEach(figure => counted.observe(figure));
}
