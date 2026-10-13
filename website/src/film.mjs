import {icon} from './icons.mjs';

export function filmSlot({ready, assets, image}) {
  if (!ready) return `<div class="film-slot film-fallback" data-film-fallback>${image}</div>`;
  return `<div class="film-slot" data-film>
    <video id="crator-film" playsinline preload="none" width="1600" height="900"
      poster="${assets['video/crator-film-poster.webp']}" aria-label="CRATOR's 100-second film" aria-describedby="film-status">
      <source src="${assets['video/crator-film.mp4']}" type="video/mp4">
    </video>
    <button class="film-control" type="button" data-film-toggle aria-controls="crator-film" aria-label="Play CRATOR film with sound">
      ${icon('Play', 'film-play')}${icon('Pause', 'film-pause')}
    </button>
    <p class="film-status" id="film-status" role="status">100 seconds · sound on when you press play</p>
    <noscript><p class="film-no-script">Enable JavaScript to play the film.</p></noscript>
  </div>`;
}
