import {heroRows, heroCountAt} from './hero-data.mjs';
// CRATOR website motion. Every animation explains the product or confirms an action; content never waits for it.
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const EASE = 'cubic-bezier(0.23, 1, 0.32, 1)';
const indian = (number, decimals = 0) => Number(number).toLocaleString('en-IN',
  {minimumFractionDigits: decimals, maximumFractionDigits: decimals});
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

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

const indexLinks = [...document.querySelectorAll('.home-index a')];
if (indexLinks.length) {
  const sections = indexLinks.map(link => document.querySelector(link.getAttribute('href')));
  const highlight = () => {
    const top = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header')) + 80;
    let current = sections[0];
    for (const section of sections) if (section.getBoundingClientRect().top <= top + 20) current = section;
    for (const link of indexLinks) {
      if (link.hash === `#${current.id}`) {
        if (!link.hasAttribute('aria-current')) {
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
for (const video of document.querySelectorAll('video')) {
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

// ---------- Hero: one sheet read slowly, then 5,000 illustrated at the measured rate ----------
const stage = document.querySelector('[data-hero]');
if (stage) hero(stage);

function hero(stage) {
  const height = Number(stage.dataset.height);
  const total = Number(stage.dataset.class);
  const max = Number(stage.dataset.max);
  const visible = Number(stage.dataset.visible);
  const rate = Number(stage.dataset.rate) / 60;
  const sheet = stage.querySelector('[data-sheet]');
  const beam = stage.querySelector('[data-beam]');
  const marks = [...stage.querySelectorAll('.overlay .ring, .overlay .box-hit')];
  const chips = [...stage.querySelectorAll('.read-chip')];
  const checkChip = stage.querySelector('[data-check]');
  const count = stage.querySelector('[data-count]');
  const bar = stage.querySelector('[data-progress]');
  const caption = stage.querySelector('[data-caption]');
  const status = stage.querySelector('[data-pane-status]');
  const list = stage.querySelector('[data-results]');
  const allRows = heroRows({roll: stage.dataset.firstRoll, total: Number(stage.dataset.firstTotal),
    grade: stage.dataset.firstGrade, max});
  const student = allRows[0];
  const ROW = 40;
  let token = 0;
  let running = false;

  for (const chip of chips) {
    chip.style.left = chip.dataset.left;
    chip.style.top = chip.dataset.top;
  }
  if (reduced.matches) {
    stage.classList.add('static');
    caption.textContent = 'Example run: 5,000 sheets at the measured speed';
    for (const element of [...marks, ...chips]) element.style.opacity = '1';
    checkChip.classList.add('done');
    return;
  }
  const pane = stage.querySelector('.sheet-pane');

  // The live list: one row per student read, placed by rank; ties share a rank, as in CRATOR.
  const rows = new Map();
  const rowFor = item => {
    if (rows.has(item.roll)) return rows.get(item.roll);
    const li = document.createElement('li');
    li.dataset.roll = item.roll;
    li.dataset.total = String(item.total);
    if (item.roll === student.roll) li.className = 'current';
    li.innerHTML = `<span class="rank mono"></span><span class="mono">${item.roll}</span>
      <span class="score mono">${item.total}/${max}</span><span class="grade">${item.grade}</span>`;
    li.style.opacity = '0';
    li.style.transform = `translate(18px, ${visible * ROW}px)`;
    list.append(li);
    rows.set(item.roll, li);
    return li;
  };
  const render = read => {
    const ranked = read.slice().sort((a, b) => b.total - a.total || a.seq - b.seq);
    ranked.forEach((item, index) => {
      item.rank = index && item.total === ranked[index - 1].total ? ranked[index - 1].rank : index + 1;
    });
    const top = new Set(ranked.slice(0, visible).map(item => item.roll));
    for (const [roll, li] of rows) {
      if (top.has(roll)) continue;
      li.remove();
      rows.delete(roll);
    }
    for (const item of ranked) {
      const slot = ranked.indexOf(item);
      if (!top.has(item.roll)) {
        if (rows.has(item.roll)) {
          const li = rows.get(item.roll);
          li.style.opacity = '0';
          li.style.transform = `translateY(${visible * ROW}px)`;
        }
        continue;
      }
      const li = rowFor(item);
      li.querySelector('.rank').textContent = String(item.rank);
      li.getBoundingClientRect();
      li.style.opacity = '1';
      li.style.transform = `translateY(${slot * ROW}px)`;
    }
  };
  const progress = done => {
    count.textContent = indian(done);
    stage.dataset.read = String(done);
    bar.style.transform = `scaleX(${done / total})`;
  };
  const say = text => {
    caption.textContent = text;
    caption.animate([{opacity: 0.25}, {opacity: 1}], {duration: 260, fill: 'forwards'});
  };
  const show = (element, delay, scale = true) => element.animate(
    scale ? [{opacity: 0, transform: 'scale(0.7)'}, {opacity: 1, transform: 'scale(1)'}]
      : [{opacity: 0, transform: 'translateY(6px)'}, {opacity: 1, transform: 'none'}],
    {duration: 320, delay, easing: EASE, fill: 'forwards'},
  );
  // The sheet window follows the light bar down the page, like a camera over the scanner bed.
  const follow = duration => {
    const style = getComputedStyle(pane);
    const view = pane.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
    const tall = sheet.offsetHeight;
    const furthest = tall - view;
    if (furthest <= 0) return;
    const lead = view * 0.62;
    const from = Math.min(1, lead / tall);
    const to = Math.min(1, (furthest + lead) / tall);
    const shift = Math.min(furthest, to * tall - lead);
    sheet.animate([
      {transform: 'translateY(0px)', offset: 0},
      {transform: 'translateY(0px)', offset: from},
      {transform: `translateY(${-shift}px)`, offset: to},
      {transform: `translateY(${-shift}px)`, offset: 1},
    ], {duration, easing: 'linear', fill: 'forwards'});
  };
  const reset = () => {
    for (const animation of stage.getAnimations({subtree: true})) animation.cancel();
    for (const element of [...marks, ...chips]) element.style.opacity = '0';
    checkChip.classList.remove('done');
    status.classList.remove('on');
    sheet.classList.remove('dim');
    list.replaceChildren();
    rows.clear();
    progress(0);
  };

  async function play(mine) {
    const alive = () => mine === token;
    reset();
    say('First, one sheet, slowed down so you can see it');
    stage.dataset.phase = 'one';
    sheet.animate([{opacity: 0, transform: 'translateY(14px)'}, {opacity: 1, transform: 'none'}],
      {duration: 600, easing: EASE, fill: 'backwards'});
    await sleep(650);
    if (!alive()) return;

    // The light bar moves at a steady speed, like a scanner; each mark lights up as the bar reaches it.
    const sweep = 3200;
    beam.animate([
      {transform: 'translateY(0px)', opacity: 0},
      {transform: `translateY(${height * 0.04}px)`, opacity: 1, offset: 0.04},
      {transform: `translateY(${height * 0.96}px)`, opacity: 1, offset: 0.96},
      {transform: `translateY(${height}px)`, opacity: 0},
    ], {duration: sweep, easing: 'linear', fill: 'both'});
    follow(sweep);
    for (const mark of marks) show(mark, Number(mark.dataset.y) / height * sweep);
    for (const chip of chips) show(chip, Number(chip.dataset.y) / height * sweep + 260, false);
    await sleep(sweep + 300);
    if (!alive()) return;
    progress(1);
    say('You check the flagged answer');
    await sleep(1300);
    if (!alive()) return;
    checkChip.classList.add('done');
    await sleep(500);
    if (!alive()) return;
    const read = [student];
    render(read);
    await sleep(1500);
    if (!alive()) return;

    // The counter advances at the measured rate, with elapsed time from the animation clock.
    say('Example run: 5,000 sheets at the measured speed');
    stage.dataset.phase = 'speed';
    progress(0);
    list.replaceChildren();
    rows.clear();
    for (const element of [...marks, ...chips]) element.animate([{opacity: 1}, {opacity: 0}], {duration: 300, fill: 'forwards'});
    sheet.classList.add('dim');
    status.classList.add('on');
    let done = 0;
    let top = [];
    const started = performance.now();
    stage.dataset.speedStarted = String(started);
    await new Promise(resolve => {
      const tick = now => {
        if (!alive()) return resolve();
        const next = heroCountAt(now - started, rate * 60, total);
        if (next !== done) {
          for (let i = done; i < next; i++) {
            top.push(allRows[i]);
            top.sort((a,b) => b.total - a.total || a.seq - b.seq);
            top = top.slice(0, visible);
          }
          done = next;
          progress(done);
          render(top);
        }
        if (done === total) resolve();
        else requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });
    if (!alive()) return;
    stage.dataset.speedFinished = String(performance.now());
    stage.dataset.phase = 'done';
    status.classList.remove('on');
    running = false;
  }

  list.classList.add('live');
  reset();
  whileVisible(stage, () => {
    if (running || stage.dataset.phase === 'done') return;
    running = true;
    play(++token);
  }, () => {
    running = false;
    token++;
  }, 0.25);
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

const player = document.querySelector('[data-player]');
if (player) workflow(player);

function workflow(root) {
  const video = root.querySelector('video');
  const chapters = [...root.querySelectorAll('[data-seek]')];
  const control = autoplay(video);
  video.loop = true;
  for (const chapter of chapters) {
    chapter.addEventListener('click', () => {
      const go = () => {
        video.currentTime = Number(chapter.dataset.seek) + 0.05;
      };
      // Before the video has loaded, the jump waits for its length to be known.
      if (video.readyState >= 1) go();
      else video.addEventListener('loadedmetadata', go, {once: true});
      control.paused = false;
    });
  }
  video.addEventListener('timeupdate', () => {
    const now = video.currentTime;
    for (const chapter of chapters) {
      const from = Number(chapter.dataset.seek);
      const until = Number(chapter.dataset.until);
      const done = Math.min(1, Math.max(0, (now - from) / (until - from)));
      chapter.classList.toggle('active', now >= from && now < until);
      chapter.querySelector('.chapter-bar i').style.transform = `scaleX(${done})`;
    }
  });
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
  root.classList.add('ready');
  const select = index => {
    found.forEach((field, i) => field.classList.toggle('on', i === index));
    items.forEach((button, i) => button.setAttribute('aria-pressed', String(i === index)));
    root.classList.toggle('selected', index >= 0);
  };
  items.forEach((button, index) => button.addEventListener('click', () => select(index)));
  run.addEventListener('click', async () => {
    run.disabled = true;
    run.querySelector('span').textContent = 'Finding the fields…';
    if (!reduced.matches) await sleep(700);
    select(-1);
    items.forEach(button => button.disabled = false);
    root.classList.add('done');
    run.hidden = true;
    reset.hidden = false;
    hint.hidden = false;
    run.disabled = false;
    run.querySelector('span').textContent = 'Find the fields';
  });
  reset.addEventListener('click', () => {
    select(-1);
    root.classList.remove('done');
    items.forEach(button => button.disabled = true);
    hint.hidden = true;
    reset.hidden = true;
    run.hidden = false;
    run.focus();
  });
}

// ---------- Student analysis: the dialog the app shows for one student ----------
const analysisRoot = document.querySelector('[data-analysis]');
if (analysisRoot) analysis(analysisRoot);

function analysis(dialog) {
  const card = dialog.querySelector('[data-dialog-card]');
  const section = dialog.closest('section');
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
