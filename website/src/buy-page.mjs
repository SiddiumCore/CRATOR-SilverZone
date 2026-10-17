import {icon} from './icons.mjs';
import {COUNTRIES, BLOCKED_COUNTRIES} from './shop-countries.mjs';

// Current 28 states and 8 UTs: https://knowindia.india.gov.in/states-uts/
// GST state codes: https://docs.ewaybillgst.gov.in/apidocs/state-code.html
export const INDIA_STATES = {
  'Andhra Pradesh': '37', 'Arunachal Pradesh': '12', Assam: '18', Bihar: '10', Chhattisgarh: '22',
  Goa: '30', Gujarat: '24', Haryana: '06', 'Himachal Pradesh': '02', Jharkhand: '20', Karnataka: '29',
  Kerala: '32', 'Madhya Pradesh': '23', Maharashtra: '27', Manipur: '14', Meghalaya: '17', Mizoram: '15',
  Nagaland: '13', Odisha: '21', Punjab: '03', Rajasthan: '08', Sikkim: '11', 'Tamil Nadu': '33',
  Telangana: '36', Tripura: '16', 'Uttar Pradesh': '09', Uttarakhand: '05', 'West Bengal': '19',
  'Andaman and Nicobar Islands': '35', Chandigarh: '04', 'Dadra and Nagar Haveli and Daman and Diu': '26',
  Delhi: '07', 'Jammu and Kashmir': '01', Ladakh: '38', Lakshadweep: '31', Puducherry: '34'
};

export function buyPage({values, config, legalVersions, escape}) {
  const help = (name, text = '') => `${text ? `<span class="field-help" id="${name}-help">${text}</span>` : ''}
    <span class="field-error" id="${name}-error" aria-live="polite" hidden></span>`;
  const field = (name, title, attrs, hint = '') => `<div class="shop-field"><label for="shop-${name}">${title}</label>
    <input id="shop-${name}" name="${name}" ${attrs} aria-describedby="${hint ? `${name}-help ` : ''}${name}-error">
    ${help(name, hint)}</div>`;
  const price = `₹${escape(values.PRICE_INR)}`;
  const options = Object.entries(INDIA_STATES).sort(([a], [b]) => a.localeCompare(b, 'en'))
    .map(([name, code]) => `<option value="${escape(name)}" data-gst-code="${code}">${escape(name)}</option>`).join('');
  const countries = COUNTRIES.filter(([code]) => code !== 'IN' && !BLOCKED_COUNTRIES.includes(code))
    .map(([code, name]) => `<option value="${code}">${escape(name)}</option>`).join('');
  return `<div class="page-head buy-head"><h1>Buy CRATOR</h1>
<p class="lead">One licence for one PC, for life. Pay on Cashfree’s secure page; your key appears here when the payment is confirmed, and we e-mail it to you.</p></div>
<div class="shop-grid">
  <aside class="shop-summary card" aria-labelledby="summary-title">
    <h2 id="summary-title">CRATOR licence</h2>
    <p class="shop-entitlement">One PC, for life · every feature · 1 year of updates</p>
    <p class="shop-price"><strong data-shop-price>${price}</strong><span data-price-note>including GST</span></p>
    <details class="shop-inclusions" open><summary>What you get ${icon('Plus')}</summary>
      <div><h3 class="shop-inclusions-title">What you get</h3><p>Every CRATOR feature. One licence for one PC, for life, with 1 year of updates.</p>
      <h3>What happens next</h3>
      <ol class="shop-steps">
        <li><span class="how-number">1</span><span>Pay on Cashfree’s page <small>UPI, cards, net banking</small></span></li>
        <li><span class="how-number">2</span><span>Your key appears here and in your e-mail</span></li>
        <li><span class="how-number">3</span><span>Download CRATOR and paste the key</span></li>
      </ol>
      <p><a href="/refund/">48-hour refund with the PC online</a></p>
      <p class="hint shop-trust">${icon('ShieldCheck')}<span>Payments are processed by Cashfree Payments. Your card, UPI and bank details are entered on Cashfree’s page, never on ours.</span></p></div>
    </details>
  </aside>
  <section class="shop-form card" aria-labelledby="details-title">
    <h2 id="details-title">Your licence details</h2>
    <form id="shop-form" data-sales-open="${config.SALES_OPEN}" data-cashfree-mode="${config.CASHFREE_MODE}"
      data-price-inr="${escape(values.PRICE_INR)}" data-price-usd="${escape(values.PRICE_USD)}"
      data-terms="${escape(legalVersions.terms)}" data-privacy="${escape(legalVersions.privacy)}"
      data-refund="${escape(legalVersions.refund)}">
      <fieldset class="shop-region"><legend>Where is your school?</legend>
        <div class="shop-segments"><label><input type="radio" name="region" value="india" checked
          aria-describedby="region-error">India</label>
        <label><input type="radio" name="region" value="international" aria-describedby="region-error">Outside India</label></div>
        ${help('region')}
      </fieldset>
      ${field('school', 'School or institution name', 'required minlength="2" maxlength="80" autocomplete="organization"', 'Shown in CRATOR as Licensed to')}
      ${field('name', 'Your name', 'required minlength="2" maxlength="80" autocomplete="name"')}
      ${field('email', 'E-mail', 'required type="email" maxlength="100" autocomplete="email" inputmode="email"', 'We send your key here')}
      ${field('phone', 'Mobile number', 'required type="tel" placeholder="98765 43210" maxlength="40" autocomplete="tel" inputmode="tel"', '10-digit mobile number')}
      <div class="shop-field" data-india><label for="shop-state">State or union territory</label>
        <select id="shop-state" name="state" required autocomplete="address-level1" aria-describedby="state-error">
          <option value="">Choose your state or union territory</option>${options}</select>${help('state')}</div>
      <div class="shop-field" data-international hidden><label for="shop-country">Country</label>
        <select id="shop-country" name="country" disabled autocomplete="country" aria-describedby="country-help country-error">
          <option value="">Choose your country</option>${countries}</select>
        ${help('country', 'We cannot accept payments from Belarus, Cuba, Iran, Sudan, Syria, Russia, Iraq, Pakistan or Afghanistan.')}</div>
      <div class="shop-gst" data-india>
        <label class="checkbox" for="shop-hasGstin"><input id="shop-hasGstin" name="hasGstin" type="checkbox"
          aria-controls="gst-details" aria-describedby="hasGstin-help hasGstin-error">
          <span>My school or institution has a GSTIN</span></label>
        ${help('hasGstin', "For a GST invoice in your organisation's name, so it can claim input tax credit.")}
        <div class="stack" id="gst-details" data-gstin hidden>
          ${field('gstin', 'GSTIN', 'disabled maxlength="15" autocapitalize="characters" autocomplete="off" spellcheck="false"', 'It must match your chosen state.')}
          ${field('legalName', 'Legal name', 'disabled minlength="2" maxlength="100" autocomplete="organization"', 'Exactly as on your GST registration')}
          ${field('tradeName', 'Trade name (optional)', 'disabled maxlength="100"')}
        </div>
      </div>
      <fieldset class="shop-address stack" data-billing hidden aria-describedby="billing-help">
        <legend>Billing address</legend><p class="field-help" id="billing-help">Shown on your invoice.</p>
        ${field('address1', 'Address line 1', 'disabled minlength="3" maxlength="100" autocomplete="address-line1"')}
        ${field('address2', 'Address line 2 (optional)', 'disabled maxlength="100" autocomplete="address-line2"')}
        ${field('city', 'City', 'disabled minlength="2" maxlength="60" autocomplete="address-level2"')}
        <div data-pin hidden>${field('pin', 'PIN code', 'disabled maxlength="6" pattern="[1-9][0-9]{5}" autocomplete="postal-code" inputmode="numeric"')}</div>
        <div data-postal hidden>${field('postalCode', 'Postal code (optional)', 'disabled minlength="2" maxlength="12" pattern="[A-Za-z0-9][A-Za-z0-9 \\-]{1,11}" autocomplete="postal-code"')}</div>
      </fieldset>
      <div><label class="checkbox" for="shop-accept"><input id="shop-accept" name="accept" type="checkbox" required
        aria-describedby="accept-error"><span>I agree to the <a href="/terms/" target="_blank" rel="noopener noreferrer">Terms</a>,
        <a href="/refund/" target="_blank" rel="noopener noreferrer">Refund policy</a> and
        <a href="/privacy/" target="_blank" rel="noopener noreferrer">Privacy policy</a></span></label>${help('accept')}</div>
      <p class="hint">Delivery: your key appears on the next page as soon as Cashfree confirms the payment, and by e-mail.</p>
      <button class="button" type="submit" ${config.SALES_OPEN ? '' : 'disabled aria-disabled="true" title="Coming soon"'}
        data-pay>Pay ${price} with Cashfree</button>
      <div class="form-status" id="shop-status" role="status" aria-live="polite" aria-atomic="true" hidden></div>
      <button class="button secondary" type="button" data-checkout-retry hidden>Try opening Cashfree again</button>
    </form>
    <noscript><p>Buying online needs JavaScript. <a href="/contact/">Contact us to buy CRATOR.</a></p></noscript>
  </section>
</div>`;
}

export function buyDonePage({salesOpen = true} = {}) {
  return `<div class="page-head buy-head"><h1>Your CRATOR order</h1></div>
<section class="shop-result card" data-shop-result data-sales-open="${salesOpen}" role="status" aria-live="polite" aria-atomic="true">
  <span class="shop-state-icon">${icon('Clock')}</span><h2>Confirming your payment…</h2>
  <span class="shop-progress" aria-hidden="true"></span><p>This usually takes a few seconds.</p>
</section>
${['Clock', 'Check', 'Info', 'ArrowCounterClockwise'].map(name => `<template id="shop-icon-${name}">${icon(name)}</template>`).join('')}
<noscript><p>Enable JavaScript to see your key here. We also e-mail it after payment confirmation.
<a href="/contact/">Contact us for help.</a></p></noscript>`;
}
