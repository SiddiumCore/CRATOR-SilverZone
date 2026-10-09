// CRATOR website motion. Every animation explains the product or confirms an action; content never waits for it.
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const EASE = 'cubic-bezier(0.23, 1, 0.32, 1)';
const indian = (number, decimals = 0) => Number(number).toLocaleString('en-IN',
  {minimumFractionDigits: decimals, maximumFractionDigits: decimals});
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

document.documentElement.classList.add('js');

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

// Video posters load only when a video comes near the screen (they are far below the first view).
const posters = [...document.querySelectorAll('video[data-poster]')];
if (posters.length) {
  const near = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      near.unobserve(entry.target);
      if (!entry.target.poster) entry.target.poster = entry.target.dataset.poster;
    }
  }, {rootMargin: '800px 0px'});
  posters.forEach(video => near.observe(video));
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

// ---------- Hero: one sheet read slowly, then the rest of its class into a ranked list ----------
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
  const first = list.querySelector('[data-current]');
  const student = {roll: first.dataset.roll, total: Number(first.dataset.total), grade: first.dataset.grade, seq: 0};
  const others = stage.dataset.order.split(' ').map((item, index) => {
    const [roll, score, grade] = item.split(':');
    return {roll, total: Number(score), grade, seq: index + 1};
  });
  const ROW = 40;
  let token = 0;
  let running = false;

  for (const chip of chips) {
    chip.style.left = chip.dataset.left;
    chip.style.top = chip.dataset.top;
  }
  if (reduced.matches) {
    stage.classList.add('static');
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
    count.textContent = String(done);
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
    say('Reading one sheet, slowed down');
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

    // The rest of the class, slowed down so each result can be seen arriving.
    say(`The rest of the class, slowed down`);
    for (const element of [...marks, ...chips]) element.animate([{opacity: 1}, {opacity: 0}], {duration: 300, fill: 'forwards'});
    sheet.classList.add('dim');
    status.classList.add('on');
    for (const item of others) {
      await sleep(240);
      if (!alive()) return;
      read.push(item);
      progress(read.length);
      render(read);
    }
    status.classList.remove('on');
    await sleep(500);
    if (!alive()) return;
    const seconds = total / rate;
    say(`At full speed, all ${total} take ${seconds < 1 ? seconds.toFixed(1) : Math.round(seconds)} seconds`);
    await sleep(3600);
    if (!alive()) return;
    stage.querySelector('.stage-body').animate([{opacity: 1}, {opacity: 0}, {opacity: 1}], {duration: 900});
    await sleep(450);
    if (alive()) play(mine);
  }

  list.classList.add('live');
  reset();
  whileVisible(stage, () => {
    if (running) return;
    running = true;
    play(++token);
  }, () => {
    running = false;
    token++;
  }, 0.25);
}

// ---------- Videos: play while on screen, with a pause button ----------
// With reduced motion nothing starts by itself and the browser's own controls stay, so a visitor can still play it.
function autoplay(video) {
  let paused = false;
  let onScreen = false;
  if (!reduced.matches) video.removeAttribute('controls');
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
  return {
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
}

const player = document.querySelector('[data-player]');
if (player) workflow(player);

function workflow(root) {
  const video = root.querySelector('video');
  const button = root.querySelector('[data-toggle]');
  const chapters = [...root.querySelectorAll('[data-seek]')];
  const control = autoplay(video);
  video.loop = true;
  button.hidden = false;
  const label = () => {
    const playing = !video.paused;
    root.classList.toggle('playing', playing);
    button.setAttribute('aria-label', playing ? 'Pause the video' : 'Play the video');
  };
  video.addEventListener('play', label);
  video.addEventListener('pause', label);
  button.addEventListener('click', () => {
    control.paused = !video.paused;
  });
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
    video.poster = tab.dataset.poster;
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
      control.paused = false;
      select(index);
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
  const watch = root.querySelector('[data-detect-watch]');
  const view = root.querySelector('[data-detect-view]');
  const scan = root.querySelector('.detect-scan');
  const found = [...root.querySelectorAll('[data-found]')];
  const items = [...root.querySelectorAll('[data-found-item]')];
  const label = run.querySelector('span');
  const clipBox = root.querySelector('.detect-video');
  const video = clipBox.querySelector('video');
  let busy = false;
  root.classList.add('ready');

  const clear = () => {
    for (const element of [...found, ...items]) element.classList.remove('on');
    root.classList.remove('done');
    label.textContent = 'Auto-detect this sheet';
    run.hidden = false;
    reset.hidden = true;
  };
  run.addEventListener('click', async () => {
    if (busy) return;
    busy = true;
    showSheet();
    clear();
    run.disabled = true;
    root.classList.add('running');
    label.textContent = 'Detecting…';
    if (!reduced.matches) {
      const height = Number(scan.getAttribute('height'));
      await scan.animate([{transform: `translateY(${-height}px)`, opacity: 1},
        {transform: `translateY(${height * 4.6}px)`, opacity: 1}], {duration: 1100, easing: 'ease-in-out'}).finished;
    }
    root.classList.remove('running');
    for (let i = 0; i < found.length; i++) {
      found[i].classList.add('on');
      items[i].classList.add('on');
      if (!reduced.matches) await sleep(230);
    }
    root.classList.add('done');
    run.disabled = false;
    run.hidden = true;
    reset.hidden = false;
    busy = false;
    reset.focus();
  });
  reset.addEventListener('click', () => {
    clear();
    run.focus();
  });
  const showSheet = () => {
    view.classList.remove('video');
    clipBox.hidden = true;
    video.pause();
    watch.lastChild.textContent = 'Watch it happen in the app';
  };
  watch.addEventListener('click', () => {
    if (view.classList.contains('video')) {
      showSheet();
      return;
    }
    view.classList.add('video');
    clipBox.hidden = false;
    video.removeAttribute('controls');
    video.controls = reduced.matches;
    video.preload = 'auto';
    video.currentTime = 0;
    video.play().catch(() => {});
    watch.lastChild.textContent = 'Back to the sheet';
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
    tabs.forEach((tab, i) => tab.setAttribute('aria-selected', String(i === index)));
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
    for (const tab of card.querySelectorAll('[data-view]')) tab.addEventListener('click', () => select(tab.dataset.view));
    card.querySelector('[data-close]').addEventListener('click', close);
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
