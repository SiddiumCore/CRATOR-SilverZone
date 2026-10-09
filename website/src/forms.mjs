export const ERRORS = Object.freeze({
  bad_request: 'Some details are missing or invalid. Check them and try again.',
  key_format: 'This key does not look right. Open a fresh activation link from CRATOR.',
  key_not_found: 'We could not find this key. Check it in CRATOR or contact support.',
  key_paused: 'This licence is paused. Contact support to resume it.',
  key_revoked: 'This key has been cancelled. Contact support if this seems wrong.',
  key_expired: 'This licence has ended. Contact support about renewal.',
  no_seats: 'All PCs on this licence are in use. Deactivate a previous PC or contact support.',
  no_moves_left: 'The self-service move allowance is used up. Contact support for help.',
  not_activated: 'This PC is not activated. Create a fresh activation link in CRATOR.',
  not_allowed: 'This key does not include offline activation. Use a paid key with offline rights or contact support.',
  demo_used_on_pc: 'This PC has already used its demo. Contact us if you need another trial.',
  demo_ended: 'The demo has ended. Contact us about a paid licence.',
  no_scans_left: 'The demo has no scans left. Contact us about a paid licence.',
  count_too_large: 'This request is larger than the allowance. Return to CRATOR and choose a smaller batch.',
  ticket_not_found: 'The batch permission could not be found. Return to CRATOR or contact support.',
  ticket_mismatch: 'The batch permission does not match this PC or batch. Return to CRATOR.',
  seal_mismatch: 'The batch receipt does not match. Return to CRATOR or contact support.',
  rate_limited: 'Too many requests today. Please wait before trying again, or contact support.',
  payload_too_large: 'The request is too large. Shorten your message or create a fresh activation link.',
  server_error: 'Our service could not finish the request. Please try again later.',
  not_found: 'The service address could not be found. Please contact support.'
});

export function friendlyError(data = {}) {
  const message = ERRORS[data.error] || 'We could not complete this request. Please try again later or contact support.';
  return data.error === 'rate_limited' && Number.isSafeInteger(data.retryAfter) && data.retryAfter > 0
    ? `${message} You can retry in about ${Math.ceil(data.retryAfter / 60)} minutes.` : message;
}

export function parseActivation(fragment) {
  const encoded = fragment.replace(/^#/, '');
  if (!encoded || encoded.length > 12000 || !/^[A-Za-z0-9_-]+$/.test(encoded)) throw new Error('link');
  const raw = atob(encoded.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - encoded.length % 4) % 4));
  const source = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(Uint8Array.from(raw, c => c.charCodeAt(0))));
  if (!source || typeof source !== 'object' || Array.isArray(source)) throw new Error('link');
  const exact = (obj, keys) => obj && typeof obj === 'object' && !Array.isArray(obj) &&
    Object.keys(obj).length === keys.length && keys.every(k => Object.hasOwn(obj, k));
  const fields = ['key', 'install', 'fp', 'nonce', 'app'];
  if (Object.hasOwn(source, 'terms')) fields.push('terms');
  if (!exact(source, fields)) throw new Error('link');
  if (typeof source.key !== 'string' || source.key.length > 200) throw new Error('link');
  let key = source.key.toUpperCase().replace(/[\s-]+/g, '');
  if (key.startsWith('CRTR')) key = key.slice(4);
  key = key.replace(/O/g, '0').replace(/[IL]/g, '1');
  if (!/^[0-9A-HJKMNP-TV-Z]{20}$/.test(key)) throw new Error('link');
  source.key = 'CRTR-' + key.match(/.{5}/g).join('-');
  const installationId = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
  if (typeof source.install !== 'string' || !installationId.test(source.install)) throw new Error('link');
  if (typeof source.nonce !== 'string' || !/^[A-Za-z0-9_-]{8,128}$/.test(source.nonce)) throw new Error('link');
  if (!exact(source.fp, ['uuid', 'disk', 'guid', 'board']) ||
      !Object.values(source.fp).every(v => typeof v === 'string' && /^(?:[a-f0-9]{32})?$/.test(v)) ||
      !Object.values(source.fp).some(Boolean)) throw new Error('link');
  if (!exact(source.app, ['version', 'build', 'platform']) || typeof source.app.version !== 'string' ||
      !/^\d+\.\d+\.\d+$/.test(source.app.version) || source.app.version.length > 40 ||
      typeof source.app.build !== 'string' || !/^[A-Za-z0-9._+-]{1,40}$/.test(source.app.build) ||
      !['win-x64', 'mac-arm64'].includes(source.app.platform)) throw new Error('link');
  if (Object.hasOwn(source, 'terms')) {
    const terms = source.terms;
    const version = value => typeof value === 'string' &&
      /^[0-9]{4}-(?:0[1-9]|1[0-2])-[1-9][0-9]{0,2}$/.test(value);
    if (!exact(terms, ['version', 'privacyVersion', 'acceptedAt', 'institution']) ||
        !version(terms.version) || !version(terms.privacyVersion) ||
        !Number.isSafeInteger(terms.acceptedAt) || terms.acceptedAt <= 0 || terms.acceptedAt > 253402300799 ||
        typeof terms.institution !== 'string' || terms.institution.length < 1 || terms.institution.length > 120 ||
        terms.institution !== terms.institution.trim() || /[\u0000-\u001f\u007f-\u009f\uD800-\uDFFF]/u.test(terms.institution)) {
      throw new Error('link');
    }
  }
  return source;
}

export function validEnvelope(value) {
  return value && typeof value === 'object' && typeof value.payload === 'string' &&
    /^[A-Za-z0-9_-]{1,16000}$/.test(value.payload) && typeof value.sig === 'string' &&
    /^[A-Za-z0-9_-]{86}$/.test(value.sig) && typeof value.kid === 'string' &&
    /^[A-Za-z0-9._-]{1,80}$/.test(value.kid);
}

function setup() {
  const api = document.querySelector('meta[name="crator-api"]')?.content;
  const status = document.querySelector('[data-status]');
  if (!status) return;
  const show = message => {status.textContent = message;};
  let configured = false;
  try {const url = new URL(api); configured = ['http:', 'https:'].includes(url.protocol);} catch {}
  async function send(path, body) {
    if (!configured) throw new Error('The service address is awaiting setup. Please use the contact page.');
    let response;
    try {
      response = await fetch(`${api}${path}`, {method: 'POST', headers: {'Content-Type': 'application/json'},
        credentials: 'omit', referrerPolicy: 'no-referrer', body: JSON.stringify(body), signal: AbortSignal.timeout(20000)});
    } catch {throw new Error('We could not reach the service. Check your internet connection and try again.');}
    let data;
    try {data = await response.json();} catch {throw new Error('The service sent an unexpected reply. Please try again later.');}
    if (!response.ok) throw new Error(friendlyError(data));
    return data;
  }
  const demo = document.querySelector('#demo-form');
  if (demo) demo.addEventListener('submit', async event => {
    event.preventDefault();
    const button = demo.querySelector('button');
    const fields = Object.fromEntries(new FormData(demo));
    if (fields.students === '') delete fields.students; else fields.students = Number(fields.students);
    button.disabled = true;
    show('Sending your request…');
    try {
      const result = await send('/v1/demo-request', fields);
      if (result.ok !== true) throw new Error('The service sent an unexpected reply. Please try again later.');
      show('Thank you. Your demo request has been received. We will contact you using the details you gave.');
      demo.reset();
    } catch (error) {show(error.message);} finally {button.disabled = false;}
  });
  const activate = document.querySelector('#activation-form');
  if (activate) {
    let payload;
    const button = activate.querySelector('button');
    function readLink() {
      const fragment = location.hash;
      history.replaceState(null, '', location.pathname + location.search);
      payload = undefined;
      activate.hidden = true;
      document.querySelector('[data-load-steps]').hidden = true;
      const download = document.querySelector('[data-download]');
      const oldUrl = download.querySelector('a')?.href;
      if (oldUrl) URL.revokeObjectURL(oldUrl);
      download.replaceChildren();
      button.disabled = false;
      try {payload = parseActivation(fragment);} catch {
        show('This activation link is missing or incomplete. On the original PC, open CRATOR → Settings → Licence → ' +
          'This PC has no internet, and scan its new QR code.');
        return;
      }
      document.querySelector('[data-key-ending]').textContent = payload.key.slice(-5);
      activate.hidden = false;
      show('');
    }
    readLink();
    addEventListener('hashchange', readLink);
    activate.addEventListener('submit', async event => {
      event.preventDefault();
      if (!payload) return;
      const submitted = payload;
      button.disabled = true;
      show('Preparing the licence file for your PC…');
      try {
        const result = await send('/v1/offline/activate', submitted);
        if (payload !== submitted) return;
        if (!validEnvelope(result.lease)) throw new Error('The licence reply was incomplete. Please try again or contact support.');
        const url = URL.createObjectURL(new Blob([JSON.stringify(result.lease)], {type: 'application/json'}));
        const link = document.createElement('a');
        link.href = url; link.download = 'CRATOR.licence'; link.textContent = 'Download CRATOR.licence again';
        const download = document.querySelector('[data-download]');
        const oldUrl = download.querySelector('a')?.href;
        if (oldUrl) URL.revokeObjectURL(oldUrl);
        download.replaceChildren(link); link.click();
        addEventListener('pagehide', () => URL.revokeObjectURL(url), {once: true});
        document.querySelector('[data-load-steps]').hidden = false;
        show('Your licence file is ready. Copy it to the original PC and load it in CRATOR. ' +
          'CRATOR checks the signature before accepting it.');
      } catch (error) {if (payload === submitted) show(error.message);}
      finally {if (payload === submitted) button.disabled = false;}
    });
  }
}
if (typeof document !== 'undefined') setup();
