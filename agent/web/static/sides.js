// The two cards beside a running report, one bold thing each:
//   left  an investor alert: one at a time, colour-coded, swapping every few seconds.
//         Teaching lessons, not live data.
//   right a flash card: a term that flips on its own to a one-line meaning and an example.
// app.js calls Sides.start(r), Sides.stage(job), Sides.finish(job) and Sides.hide().
(() => {
  'use strict';

  const ALERTS = [
    ['red', 'Profit without cash', 'Earnings up, cash flow down? Look closer.'],
    ['green', 'Margins widening', 'Rising margins often mean pricing power.'],
    ['amber', 'One-year wonder', 'One great year can fake a growth trend.'],
    ['red', 'Shares multiplying', 'More shares every year shrink your slice.'],
    ['green', 'More cash than debt', 'Room to survive a bad year.'],
    ['amber', 'Thin interest cover', 'Profit under 3× the interest bill is a warning.'],
    ['red', 'One-product company', 'One bad launch can hit everything.'],
    ['green', 'Cash-backed profit', 'Free cash close to net income means it’s real.'],
    ['amber', 'Price still matters', 'A great company bought too high can disappoint.'],
    ['red', 'Capex hungry', 'Little cash is left once it reinvests.'],
    ['amber', 'Shares as pay', 'Stock-based pay quietly dilutes owners.'],
    ['green', 'Cheap buybacks', 'Buybacks help most below fair value.'],
  ];
  const LABEL = { red: 'Red flag', green: 'Green flag', amber: 'Watch out' };
  const ICON = {
    red: '<svg viewBox="0 0 24 24"><path d="M12 3.5l9.5 16.5h-19z"/><path d="M12 10v4.5M12 17.3v.2"/></svg>',
    green: '<svg viewBox="0 0 24 24"><path d="M4 16l5-5 4 4 7-8"/><path d="M15 7h5v5"/></svg>',
    amber: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7v5.5l3.5 2"/></svg>',
  };

  const CARDS = [
    ['Gross margin', 'What’s left of each sale after making it.', '$100 − $60 = 40%'],
    ['Free cash flow', 'Cash left after investing in the business.', '$50 − $20 = $30'],
    ['Moat', 'An edge rivals can’t easily copy.', 'Brand · Scale · Lock-in'],
    ['P/E ratio', 'Price paid for each $1 of yearly profit.', '$50 ÷ $2 = 25×'],
    ['Net cash', 'Cash minus debt, when cash wins.', '$50 − $20 = $30'],
    ['Margin of safety', 'Buy well below what it’s worth.', 'Worth $100 → pay $75'],
    ['Dilution', 'New shares shrink your slice.', '100 → 110 shares'],
    ['CAGR', 'The steady yearly growth rate.', '$100 → $121 = 10%/yr'],
    ['Reverse DCF', 'The growth today’s price assumes.', 'Price ⇒ growth bet'],
    ['Interest cover', 'How many times profit pays the interest.', '$30 ÷ $3 = 10×'],
  ];

  // Unhurried on purpose: time to read and think. The alert changes slowest.
  const ALERT_MS = 12000;
  const FRONT_MS = 6000;
  const BACK_MS = 9000;

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const shuffle = (a) => { a = a.slice(); for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
  const left = () => document.getElementById('side-left');
  const right = () => document.getElementById('side-right');

  let shown = false, alerts = [], ai = 0, alertTimer = null;
  let cards = [], ci = 0, cardTimer = null, flipped = false;

  function place() {
    const panel = document.getElementById('panel');
    if (!panel || panel.hidden) return;
    for (const el of [left(), right()]) el.style.top = `${panel.offsetTop}px`;
  }

  function restartBar(el, ms) {
    const bar = el.querySelector('.sd-bar i');
    if (!bar) return;
    bar.style.animation = 'none'; void bar.offsetWidth;
    bar.style.animation = `sdBar ${ms}ms linear forwards`;
  }

  // ------------------------------------------------------------ alert
  function showAlert() {
    const [kind, title, text] = alerts[ai % alerts.length];
    ai++;
    const el = left();
    el.dataset.kind = kind;
    el.innerHTML = `
      <div class="sd-label">Investor alert</div>
      <div class="al-one">
        <span class="al-badge">${ICON[kind]}</span>
        <span class="al-chip">${LABEL[kind]}</span>
        <span class="al-name">${esc(title)}</span>
        <span class="al-text">${esc(text)}</span>
      </div>
      <div class="sd-bar"><i></i></div>`;
    restartBar(el, ALERT_MS);
  }

  // ------------------------------------------------------------ flash card
  function showCard() {
    const [term, what, example] = cards[ci % cards.length];
    flipped = false;
    right().innerHTML = `
      <div class="sd-label">Flash card</div>
      <button type="button" class="fc" aria-label="${esc(term)}: ${esc(what)} ${esc(example)}">
        <span class="fc-in">
          <span class="fc-face fc-front"><span class="fc-term">${esc(term)}</span><span class="fc-tap">tap to flip</span></span>
          <span class="fc-face fc-back"><span class="fc-name">${esc(term)}</span><span class="fc-what">${esc(what)}</span><span class="fc-eg">${esc(example)}</span></span>
        </span>
      </button>
      <div class="sd-bar"><i></i></div>`;
    schedule(FRONT_MS, flip);
  }

  function flip() {
    if (flipped) return;
    flipped = true;
    const fc = right().querySelector('.fc');
    if (fc) fc.classList.add('flipped');
    schedule(BACK_MS, () => { ci++; showCard(); });
  }

  function schedule(ms, fn) {
    clearTimeout(cardTimer);
    restartBar(right(), ms);
    cardTimer = setTimeout(() => shown && fn(), ms);
  }

  // ------------------------------------------------------------ lifecycle
  function ready() {
    // Only when the stylesheet is in force; otherwise show nothing at all.
    return getComputedStyle(left()).getPropertyValue('--side-ready').trim() === '1';
  }

  window.Sides = {
    start() {
      this.hide();
      left().hidden = false; right().hidden = false;
      if (!ready()) { this.hide(); return; }
      shown = true;
      alerts = shuffle(ALERTS); ai = 0;
      cards = shuffle(CARDS); ci = 0;
      showAlert();
      alertTimer = setInterval(showAlert, ALERT_MS);
      showCard();
      requestAnimationFrame(place);
    },
    stage() { if (shown) place(); },
    finish() { if (shown) requestAnimationFrame(place); },
    hide() {
      shown = false;
      clearInterval(alertTimer); clearTimeout(cardTimer); alertTimer = cardTimer = null;
      for (const el of [left(), right()]) { if (el) { el.hidden = true; el.innerHTML = ''; } }
    },
  };

  document.addEventListener('click', (e) => { if (shown && e.target.closest('#side-right .fc')) flip(); });
  addEventListener('resize', place);
})();
