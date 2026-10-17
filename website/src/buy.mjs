const STORAGE = 'crator-shop-details';
const DETAIL_FIELDS = ['school', 'name', 'email', 'phone', 'state', 'country', 'gstin', 'legalName', 'tradeName',
  'address1', 'address2', 'city', 'pin', 'postalCode'];
const CONTROL = /[\u0000-\u001f\u007f-\u009f\ud800-\udfff]/u;
const NON_LATIN1 = /[^\u0020-\u007e\u00a0-\u00ff]/u;
const invoiceNameRequired = data => data.region === 'india' ? data.hasGstin : NON_LATIN1.test(data.school);
const EMAIL = /^[^\s@<>()",;:]+@[^\s@<>()",;:]+\.[^\s@<>()",;:]{2,}$/;
const normalizePhone = phone => phone.replace(/[ .()-]/g, '');
const GSTIN = /^[0-9]{2}[0-9A-Z]{13}$/;
const GSTIN_CHARACTERS = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ';
const escape = value => String(value ?? '').replace(/[&<>"']/g,
  c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

export const SHOP_ERRORS = Object.freeze({
  shop_closed: 'Online buying is not open right now. Please contact us to buy CRATOR.',
  unavailable: 'Online buying is temporarily unavailable. Please try again later or contact us.',
  payment_unavailable: 'We could not open Cashfree right now. Please try again in a little while.',
  order_not_found: 'We could not find this order. Check your private link or contact us for help.',
  invoice_not_found: 'Your invoice is not ready yet. Try again in a minute.',
  bad_request: 'Some details are missing or invalid. Please check them and try again.',
  rate_limited: 'Please wait a little before trying again.',
  server_error: 'We could not finish this request. Please try again later or contact us.'
});

export function friendlyShopError(data = {}) {
  const message = SHOP_ERRORS[data.error] || 'We could not finish this request. Please try again later or contact us.';
  return data.error === 'rate_limited' && Number.isSafeInteger(data.retryAfter) && data.retryAfter > 0
    ? `${message} Try again in about ${Math.ceil(data.retryAfter / 60)} minute(s).` : message;
}

export function gstinChecksumOk(gstin) {
  if (!GSTIN.test(gstin)) return false;
  let sum = 0;
  for (let i = 0; i < 14; i++) {
    const product = GSTIN_CHARACTERS.indexOf(gstin[i]) * (i % 2 ? 2 : 1);
    sum += Math.floor(product / 36) + product % 36;
  }
  return GSTIN_CHARACTERS[(36 - sum % 36) % 36] === gstin[14];
}

export function billingDetails(data) {
  // Hidden values stay available for Try again; only fields shown for this invoice type are sent.
  const fields = data.region === 'india'
    ? data.hasGstin ? ['gstin', 'legalName', 'tradeName', 'address1', 'address2', 'city', 'pin'] : []
    : ['legalName', 'address1', 'address2', 'city', 'postalCode'];
  return Object.fromEntries(fields.map(field => {
    const value = (data[field] || '').trim();
    return [field, field === 'gstin' ? value.toUpperCase() : value];
  }).filter(([, value]) => value));
}

export function validateDetails(data, {stateCode, validCountry} = {}) {
  const errors = {};
  for (const [field, label] of [['school', 'school or institution name'], ['name', 'name']]) {
    if (data[field].length < 2 || data[field].length > 80 || CONTROL.test(data[field]))
      errors[field] = `Enter your ${label} using 2 to 80 characters.`;
  }
  if (data.email.length > 100) errors.email = 'Use an e-mail address with 100 characters or fewer.';
  else if (!EMAIL.test(data.email) || CONTROL.test(data.email))
    errors.email = 'Enter an e-mail address with a domain, such as you@example.com.';
  const india = data.region === 'india';
  const phone = normalizePhone(data.phone);
  if (india ? !/^(?:\+91|0)?[6-9][0-9]{9}$/.test(phone)
    : !/^\+[1-9][0-9]{7,14}$/.test(phone) || phone.startsWith('+91'))
    errors.phone = india ? 'Enter a 10-digit Indian mobile number starting with 6, 7, 8 or 9.'
      : 'Enter + and your country code, with 8 to 15 digits. For +91 numbers, choose India.';
  if (india && !stateCode) errors.state = 'Choose your state or union territory.';
  if (!india && !validCountry) errors.country = 'Choose your country from the list.';
  const billing = billingDetails(data);
  const registered = india && data.hasGstin;
  const characterError = india ? 'Please use English letters and numbers here, as on your GST registration.'
    : 'Please use English letters and numbers in the address.';
  if (registered) {
    if (!gstinChecksumOk(billing.gstin || ''))
      errors.gstin = "This GSTIN doesn't look right. Check each character.";
    else if (stateCode && billing.gstin.slice(0, 2) !== stateCode)
      errors.gstin = 'The first two GSTIN digits must match your chosen state or union territory.';
  }
  for (const [field, label, min, max, required] of [
    ['legalName', india ? 'legal name' : 'organisation name on the invoice', 2, 100, invoiceNameRequired(data)],
    ['tradeName', 'trade name', 0, 100, false],
    ['address1', 'address line 1', 3, 100, true], ['address2', 'address line 2', 0, 100, false],
    ['city', 'city', 2, 60, true]
  ]) {
    if ((india && !registered) || (!registered && field === 'tradeName')) continue;
    const value = billing[field] || '';
    if (field === 'legalName' && !india && required && !value)
      errors[field] = 'Your school name has letters we cannot print on the invoice. '
        + 'Please enter it in English letters here.';
    else if (NON_LATIN1.test(value)) errors[field] = field === 'legalName' && !india
      ? 'Please use English letters and numbers in the organisation name on the invoice.' : characterError;
    else if (((required || value) && value.length < min) || value.length > max)
      errors[field] = min ? `Enter your ${label} using ${min} to ${max} characters.`
        : `Use up to ${max} characters for the ${label}, with no control characters.`;
  }
  if (registered && !/^[1-9][0-9]{5}$/.test(billing.pin || '')) errors.pin = 'Enter the 6-digit PIN code.';
  if (!india && billing.postalCode) {
    if (NON_LATIN1.test(billing.postalCode)) errors.postalCode = characterError;
    else if (!/^[A-Za-z0-9][A-Za-z0-9 -]{1,11}$/.test(billing.postalCode))
      errors.postalCode = 'Use 2 to 12 letters, numbers, spaces or hyphens for the postal code, starting with a letter or number.';
  }
  if (!data.accepted) errors.accept = 'Please agree to the Terms, Refund policy and Privacy policy to continue.';
  return errors;
}

async function send(api, path, body, signal, pdf = false) {
  let response;
  try {
    response = await fetch(`${api}${path}`, {method: 'POST', headers: {'Content-Type': 'application/json'},
      credentials: 'omit', cache: 'no-store', referrerPolicy: 'no-referrer', body: JSON.stringify(body),
      signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(20000)]) : AbortSignal.timeout(20000)});
  } catch {throw new Error('We could not reach the service. Check your internet connection and try again.');}
  if (response.ok && pdf) {
    try {
      if (response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase() !== 'application/pdf')
        throw new Error();
      return await response.blob();
    } catch {throw new Error('We could not read your invoice. Please try again later.');}
  }
  let data;
  try {data = await response.json();} catch {throw new Error('We could not read the reply. Please try again later.');}
  if (!response.ok) {
    const error = new Error(pdf && response.status === 404 ? SHOP_ERRORS.invoice_not_found : friendlyShopError(data));
    error.code = data?.error;
    error.retryAfter = data?.retryAfter;
    if (response.status === 400 && typeof data?.field === 'string')
      error.field = data.field;
    throw error;
  }
  if (!data || typeof data !== 'object') throw new Error('We could not read the reply. Please try again later.');
  return data;
}

let sdkPromise;
function loadCashfree() {
  if (typeof window.Cashfree === 'function') return Promise.resolve(window.Cashfree);
  if (sdkPromise) return sdkPromise;
  sdkPromise = new Promise((resolve, reject) => {
    const script = document.createElement('script');
    let timer;
    const fail = () => {
      clearTimeout(timer);
      script.remove();
      sdkPromise = undefined;
      reject(new Error('Cashfree could not load. Check your connection, then try opening Cashfree again.'));
    };
    script.src = 'https://sdk.cashfree.com/js/v3/cashfree.js';
    script.async = true;
    script.onload = () => {
      clearTimeout(timer);
      if (typeof window.Cashfree === 'function') resolve(window.Cashfree);
      else fail();
    };
    script.onerror = fail;
    timer = setTimeout(fail, 20000);
    document.head.append(script);
  });
  return sdkPromise;
}

function setupForm(form, api) {
  const input = name => form.elements.namedItem(name);
  const pay = form.querySelector('[data-pay]');
  const retry = form.querySelector('[data-checkout-retry]');
  const status = form.querySelector('#shop-status');
  const salesOpen = form.dataset.salesOpen === 'true';
  let busy = false, checkout;
  const price = () => input('region').value === 'india' ? `₹${form.dataset.priceInr}` : `$${form.dataset.priceUsd}`;
  function read() {
    const data = Object.fromEntries(DETAIL_FIELDS.map(name => [name, input(name).value.trim()]));
    data.region = input('region').value;
    data.phone = normalizePhone(data.phone);
    data.gstin = data.gstin.toUpperCase();
    data.hasGstin = input('hasGstin').checked;
    data.accepted = input('accept').checked;
    return data;
  }
  function save() {
    // Explicit field allowlist: payment credentials and policy acceptance are never saved.
    const data = Object.fromEntries(DETAIL_FIELDS.map(name => [name, input(name).value]));
    data.region = input('region').value;
    data.hasGstin = input('hasGstin').checked;
    try {sessionStorage.setItem(STORAGE, JSON.stringify(data));} catch {}
  }
  try {
    const saved = JSON.parse(sessionStorage.getItem(STORAGE));
    if (saved && typeof saved === 'object') {
      for (const name of DETAIL_FIELDS) if (typeof saved[name] === 'string') input(name).value = saved[name];
      input('gstin').value = input('gstin').value.toUpperCase();
      input('hasGstin').checked = saved.hasGstin === true;
      const region = ['india', 'international'].includes(saved.region) ? saved.region : 'india';
      form.querySelector(`input[name="region"][value="${region}"]`).checked = true;
    }
  } catch {}
  function fieldError(name, message = '') {
    const error = document.getElementById(`${name}-error`);
    error.textContent = message;
    error.hidden = !message;
    const fields = name === 'region' ? form.querySelectorAll('input[name="region"]') : [input(name)];
    for (const field of fields) {
      field.setCustomValidity(message);
      if (message) field.setAttribute('aria-invalid', 'true');
      else field.removeAttribute('aria-invalid');
    }
  }
  function errors() {
    const state = input('state').selectedOptions[0];
    return validateDetails(read(), {stateCode: state?.dataset.gstCode,
      validCountry: !!input('country').value && !!input('country').selectedOptions.length});
  }
  function updateInvoiceName() {
    input('legalName').required = invoiceNameRequired(read());
    if (input('region').value === 'international') fieldError('legalName', errors().legalName);
  }
  function switchRegion() {
    const india = input('region').value === 'india';
    const registered = india && input('hasGstin').checked;
    // Move the one name control so its value, label and errors follow the visible invoice type.
    const legalName = input('legalName').closest('.shop-field');
    input(india ? 'tradeName' : 'address1').closest('.shop-field').before(legalName);
    legalName.querySelector('label').textContent = india ? 'Legal name' : 'Organisation name on the invoice';
    document.getElementById('legalName-help').textContent = india ? 'Exactly as on your GST registration'
      : 'In English letters. Leave empty to use your school name.';
    for (const [selector, active] of [['[data-india]', india], ['[data-international]', !india],
      ['[data-gstin]', registered], ['[data-billing]', !india || registered],
      ['[data-pin]', registered], ['[data-postal]', !india]]) {
      for (const group of form.querySelectorAll(selector)) {
        group.hidden = !active;
        for (const field of group.querySelectorAll('input, select, textarea')) {
          field.disabled = !active;
          fieldError(field.name);
        }
      }
    }
    input('state').required = india;
    input('country').required = !india;
    for (const name of ['gstin', 'pin']) input(name).required = registered;
    updateInvoiceName();
    for (const name of ['address1', 'city']) input(name).required = !india || registered;
    input('phone').placeholder = india ? '98765 43210' : '+1 555 123 4567';
    document.getElementById('phone-help').textContent = india ? '10-digit mobile number'
      : 'With country code, for example +1 555 123 4567';
    document.querySelector('[data-shop-price]').textContent = price();
    document.querySelector('[data-price-note]').textContent = india ? 'including GST' : 'US dollars';
    pay.textContent = `Pay ${price()} with Cashfree`;
    fieldError('phone');
    fieldError('region');
  }
  switchRegion();
  // Once enhanced, custom messages accompany the browser's constraint validation.
  form.noValidate = true;
  form.addEventListener('input', event => {
    if (busy) return;
    if (event.target.name === 'gstin') event.target.value = event.target.value.toUpperCase();
    if (DETAIL_FIELDS.includes(event.target.name) || event.target.name === 'accept')
      fieldError(event.target.name, errors()[event.target.name]);
    if (event.target.name === 'school') updateInvoiceName();
    save();
  });
  form.addEventListener('change', event => {
    if (['region', 'hasGstin'].includes(event.target.name)) switchRegion();
    if (['state', 'gstin'].includes(event.target.name)) fieldError('gstin', errors().gstin);
    save();
  });
  function setBusy(value) {
    busy = value;
    form.setAttribute('aria-busy', String(value));
    // Lock details while handing this particular order to Cashfree.
    form.querySelector('fieldset').disabled = value || !!checkout;
    for (const field of form.querySelectorAll('input, select, textarea'))
      field.disabled = value || !!checkout || !!field.closest('[hidden]');
    pay.disabled = value || !salesOpen || !!checkout;
    retry.disabled = value;
    pay.textContent = value ? 'Opening Cashfree…' : `Pay ${price()} with Cashfree`;
  }
  function show(message) {status.textContent = message; status.hidden = false;}
  async function openCheckout() {
    const Cashfree = await loadCashfree();
    let result;
    try {
      result = await Cashfree({mode: checkout.mode}).checkout({paymentSessionId: checkout.sessionId,
        redirectTarget: '_self'});
    } catch {throw new Error('Cashfree could not open. Please try opening Cashfree again or contact us.');}
    if (result?.error) throw new Error('Cashfree could not open. Please try opening Cashfree again or contact us.');
    show('Opening Cashfree’s secure payment page…');
  }
  async function submit(event) {
    event.preventDefault();
    if (busy || !salesOpen || checkout) return;
    const invalid = errors();
    for (const name of [...DETAIL_FIELDS, 'region', 'hasGstin', 'accept']) fieldError(name, invalid[name]);
    const first = Object.keys(invalid)[0];
    if (first) {
      const field = input(first);
      show('Please check the highlighted details.');
      field.focus();
      form.reportValidity();
      return;
    }
    save();
    setBusy(true);
    status.hidden = true;
    const data = read();
    const body = {school: data.school, name: data.name, email: data.email, phone: data.phone, region: data.region,
      ...(data.region === 'india' ? {state: data.state} : {country: data.country}), ...billingDetails(data),
      accept: {terms: form.dataset.terms, privacy: form.dataset.privacy, refund: form.dataset.refund}};
    try {
      const response = await send(api, '/v1/shop/orders', body);
      if (typeof response.sessionId !== 'string' || !response.sessionId || response.mode !== form.dataset.cashfreeMode)
        throw new Error('We could not open checkout. Please contact us for help.');
      // Retain only what the SDK needs, in memory, for a failed SDK-load retry.
      checkout = {sessionId: response.sessionId, mode: response.mode};
      await openCheckout();
    } catch (error) {
      show(error.message);
      retry.hidden = !checkout;
      setBusy(false);
      if ([...DETAIL_FIELDS, 'region', 'hasGstin', 'accept'].includes(error.field)) {
        const field = error.field === 'region' ? form.querySelector('input[name="region"]:checked') : input(error.field);
        if (!field.disabled && !field.closest('[hidden]')) {
          fieldError(error.field, error.message);
          field.focus();
        }
      }
    }
  }
  form.addEventListener('submit', submit);
  retry.addEventListener('click', async () => {
    if (busy || !checkout || !salesOpen) return;
    setBusy(true);
    try {await openCheckout();} catch (error) {show(error.message); setBusy(false);}
  });
  const wide = matchMedia('(min-width: 861px)');
  const inclusions = document.querySelector('.shop-inclusions');
  const expand = () => {inclusions.open = wide.matches;};
  expand();
  wide.addEventListener('change', expand);
}

function setupDone(result, api) {
  const params = new URLSearchParams(location.search);
  const order = params.get('order'), token = params.get('t');
  const contact = '<a href="/contact/">Contact us</a>';
  const salesLink = (href, label, className = '') => result.dataset.salesOpen === 'false'
    ? `<button type="button" disabled aria-disabled="true" title="Coming soon" class="${className}">${label}</button>`
    : `<a href="${href}" class="${className}">${label}</a>`;
  const icon = name => {
    const id = {'◷': 'Clock', '✓': 'Check', '!': 'Info', '↩': 'ArrowCounterClockwise'}[name];
    return `<span class="shop-state-icon" aria-hidden="true">${document.getElementById(`shop-icon-${id}`).innerHTML}</span>`;
  };
  const reference = () => `<p class="hint">Order reference: <span class="shop-reference">${escape(order)}</span></p>`;
  const controller = new AbortController();
  let stopped = false, timer, inFlight = false;
  const start = Date.now(), deadline = start + 300000;
  let deadlineTimer;
  function stop() {
    stopped = true;
    clearTimeout(timer);
    clearTimeout(deadlineTimer);
    controller.abort();
  }
  function invalid() {
    stop();
    result.innerHTML = `${icon('!')}<h2>We could not find your order</h2>
      <p>Open the private link from your payment, or ${contact.toLowerCase()} for help.</p>`;
  }
  if (!order || !/^CRT[A-Za-z0-9_-]{1,120}$/.test(order) || !token || !/^[A-Za-z0-9_-]{8,512}$/.test(token)
      || params.getAll('order').length !== 1 || params.getAll('t').length !== 1) return invalid();
  function confirming(message = '') {
    if (result.dataset.state === 'pending' && result.dataset.message === message) return;
    result.dataset.state = 'pending';
    result.dataset.message = message;
    result.innerHTML = `${icon('◷')}<h2>Confirming your payment…</h2><span class="shop-progress" aria-hidden="true"></span>
      <p>This usually takes a few seconds.</p>${reference()}${message ? `<p>${escape(message)}</p>` : ''}`;
  }
  function timedOut() {
    stop();
    result.innerHTML = `${icon('◷')}<h2>Still confirming</h2><p>Still confirming. You can close this page: we e-mail your key as soon as Cashfree confirms the payment.</p>
      ${reference()}<p>${contact} if you need help.</p>`;
  }
  function paid(data) {
    stop();
    let amount;
    try {amount = new Intl.NumberFormat('en-IN', {style: 'currency', currency: data.currency}).format(Number(data.amount));}
    catch {amount = `${data.amount} ${data.currency}`;}
    const invoice = typeof data.invoice?.number === 'string' && data.invoice.number ? data.invoice.number : '';
    const email = data.email === 'sent' && data.maskedEmail
      ? `We have e-mailed it to ${escape(data.maskedEmail)}${invoice ? ' with your GST invoice attached' : ''}`
      : data.email === 'pending'
        ? 'Your e-mail is on its way. Copy and keep this key while you wait.'
        : 'Copy and keep this key; contact us if you need it again';
    result.innerHTML = `${icon('✓')}<h2>Payment confirmed</h2>
      <p class="shop-licensed">Licensed to <strong>${escape(data.school)}</strong></p>
      <div class="shop-key-row"><code class="shop-key" tabindex="0" aria-label="Your licence key">${escape(data.key)}</code>
        <button type="button" class="button secondary" data-copy-key>Copy</button></div>
      <p class="hint" data-copy-status></p><p>Paid ${escape(amount)}</p>
      ${invoice ? `<div class="shop-invoice"><p>GST invoice ${escape(invoice)}</p>
        <button type="button" class="button secondary" data-download-invoice>Download invoice (PDF)</button>
        <p class="hint" data-invoice-status hidden></p></div>` : ''}<p>${email}</p>
      <div class="notice shop-next"><h3>Next</h3><ol><li>${salesLink('/download/', 'Download CRATOR')} and open it.</li>
      <li>Choose <strong>Have a licence key?</strong></li><li>Paste your key and choose <strong>Activate</strong>.</li></ol></div>
      ${reference()}<p class="hint">Keep this page’s address private: it shows your key.</p>`;
    result.querySelector('[data-download-invoice]')?.addEventListener('click', async event => {
      const button = event.currentTarget, status = result.querySelector('[data-invoice-status]');
      if (button.disabled) return;
      button.disabled = true;
      button.setAttribute('aria-busy', 'true');
      status.hidden = false;
      status.textContent = 'Preparing your invoice…';
      let url, link;
      try {
        const blob = await send(api, '/v1/shop/invoice', {order, token}, undefined, true);
        url = URL.createObjectURL(blob);
        link = document.createElement('a');
        link.href = url;
        link.download = `${invoice.replaceAll('/', '-')}.pdf`;
        document.body.append(link);
        link.click();
        status.textContent = 'Your invoice download has started.';
      } catch (error) {status.textContent = error.message;}
      finally {
        link?.remove();
        // Give the browser time to start consuming the Blob before releasing it.
        if (url) setTimeout(() => URL.revokeObjectURL(url), 1000);
        button.disabled = false;
        button.removeAttribute('aria-busy');
      }
    });
    result.querySelector('[data-copy-key]').addEventListener('click', async () => {
      const status = result.querySelector('[data-copy-status]');
      try {await navigator.clipboard.writeText(data.key); status.textContent = 'Key copied.';}
      catch {
        const key = result.querySelector('.shop-key'), range = document.createRange();
        range.selectNodeContents(key);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        key.focus();
        status.textContent = 'Key selected. Use your device’s Copy command to copy it.';
      }
    });
  }
  function unpaid(attempt) {
    stop();
    const message = attempt === 'cancelled'
      ? 'The payment was cancelled before it finished, so no licence was issued.'
      : "The payment didn't go through, so no licence was issued.";
    result.innerHTML = `${icon('!')}<h2>Payment not completed</h2><p>${message}</p>
      <p>If money was deducted, it is normally returned to you automatically. If you have any doubt, contact us
      with your order reference.</p>${reference()}
      <div class="actions">${salesLink('/buy/', 'Try again', 'button')}<a class="button secondary" href="/contact/">Contact us</a></div>`;
  }
  function terminal(status) {
    stop();
    result.innerHTML = status === 'refunded'
      ? `${icon('↩')}<h2>This order was refunded</h2>${reference()}<p>${contact} if you need help.</p>`
      : `${icon('!')}<h2>Payment not completed</h2><p>Your payment ${status === 'expired' ? 'link has expired' : 'was not completed'}.</p>
        ${reference()}<div class="actions">${salesLink('/buy/', 'Try again', 'button')}<a class="button secondary" href="/contact/">Contact us</a></div>`;
  }
  function schedule(delay) {
    if (stopped || document.hidden) return;
    timer = setTimeout(poll, Math.min(delay, Math.max(0, deadline - Date.now())));
  }
  async function poll() {
    if (stopped || inFlight || document.hidden) return;
    if (Date.now() >= deadline) return timedOut();
    inFlight = true;
    let retryAfter = 0;
    try {
      const data = await send(api, '/v1/shop/status', {order, token}, controller.signal);
      if (stopped) return;
      if (data.status === 'paid' && typeof data.key === 'string' && data.key.startsWith('CRTR-')) return paid(data);
      if (data.status === 'unpaid') return unpaid(data.attempt);
      if (['failed', 'expired', 'refunded'].includes(data.status)) return terminal(data.status);
      if (data.status !== 'pending') throw new Error('We could not read the payment status. We will check again.');
      confirming();
    } catch (error) {
      if (stopped) return;
      if (['order_not_found', 'bad_request'].includes(error.code)) return invalid();
      if (Number.isSafeInteger(error.retryAfter) && error.retryAfter > 0) retryAfter = error.retryAfter * 1000;
      confirming(error.message);
    } finally {inFlight = false;}
    schedule(Math.max(retryAfter, Date.now() - start < 30000 ? 2000 : 5000));
  }
  document.addEventListener('visibilitychange', () => {
    clearTimeout(timer);
    if (!document.hidden && !stopped) poll();
  });
  window.addEventListener('pagehide', stop, {once: true});
  confirming();
  deadlineTimer = setTimeout(timedOut, 300000);
  poll();
}

if (typeof document !== 'undefined') {
  const api = document.querySelector('meta[name="crator-api"]')?.content;
  const form = document.getElementById('shop-form'), done = document.querySelector('[data-shop-result]');
  if (form) setupForm(form, api);
  if (done) setupDone(done, api);
}
