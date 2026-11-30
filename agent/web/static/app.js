// Search page: request -> /api/resolve (allam-2-7b + Yahoo check) -> confirm -> /api/reports job -> poll.
(() => {
  'use strict';

  const $ = (s, el = document) => el.querySelector(s);
  const form = $('#search');
  const input = $('#q');
  const go = $('#go');
  const panel = $('#panel');
  const hero = $('#hero');

  const ICON = {
    check: '<svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
    arrow: '<svg viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
    open: '<svg viewBox="0 0 24 24"><path d="M14 4h6v6M20 4l-9 9M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/></svg>',
    down: '<svg viewBox="0 0 24 24"><path d="M12 4v11M7 10l5 5 5-5M5 20h14"/></svg>',
    pause: '<svg viewBox="0 0 24 24"><path d="M12 8v5M12 16.5v.5"/><circle cx="12" cy="12" r="9"/></svg>',
    x: '<svg viewBox="0 0 24 24"><path d="M7 7l10 10M17 7L7 17"/></svg>',
    redo: '<svg viewBox="0 0 24 24"><path d="M4 12a8 8 0 1 0 2.4-5.7M4 4v4h4"/></svg>',
  };

  let meta = {
    stages: [
      { id: 'ingest', label: 'Fetching filings & market data' },
      { id: 'analyze', label: 'Computing metrics, flags & valuation' },
      { id: 'resolve_models', label: 'Checking the narration model' },
      { id: 'narrate', label: 'Writing & fact-checking every section' },
      { id: 'render', label: 'Rendering the report' },
      { id: 'render_pdf', label: 'Exporting the PDF' },
    ],
  };
  let busy = false;
  let pollTimer = null;
  let tickTimer = null;

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const sceneMode = (m) => window.dispatchEvent(new CustomEvent('scene:mode', { detail: m }));

  async function api(path, body) {
    const res = await fetch(path, body === undefined ? {} : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
    let data = null;
    try { data = await res.json(); } catch { /* empty body */ }
    if (!res.ok) {
      const d = data && data.detail;
      const msg = typeof d === 'string' ? d : Array.isArray(d) ? d.map((x) => x.msg).join('; ') : `HTTP ${res.status}`;
      throw new Error(msg);
    }
    return data;
  }

  function show(html, cls = '') {
    panel.hidden = false;
    panel.className = `panel ${cls}`;
    panel.innerHTML = html;
    // restart the entrance animation
    panel.style.animation = 'none'; void panel.offsetWidth; panel.style.animation = '';
    hero.classList.add('compact');
    requestAnimationFrame(() => panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' }));
  }
  function setBusy(b) { busy = b; go.disabled = b; }

  // ------------------------------------------------------------ resolve
  async function resolve(query) {
    if (busy) return;
    stopPolling();
    if (window.Sides) window.Sides.hide();
    setBusy(true);
    show(`<div class="thinking"><span class="orb"></span>
      <span class="shimmer">Reading your request and finding the company&hellip;</span></div>`);
    try {
      const r = await api('/api/resolve', { query });
      showMatch(r, r);
    } catch (e) {
      showError('Couldn’t find that company', e.message);
    } finally {
      setBusy(false);
    }
  }

  function methodLine(r) {
    if (r.method === 'direct') return 'Ticker entered directly · <span class="verified">listed on Yahoo Finance</span>';
    if (r.method === 'model') return `Read by ${esc((r.model || '').replace(/^groq:/, ''))} · <span class="verified">verified on Yahoo Finance</span>`;
    return 'Found by search · <span class="verified">listed on Yahoo Finance</span>';
  }

  function showMatch(r, original) {
    const alts = (original.alternatives || []).concat(
      original.ticker !== r.ticker ? [{ ticker: original.ticker, name: original.name, exchange: original.exchange }] : [],
    ).filter((a) => a.ticker !== r.ticker);
    show(`
      <div class="kicker">Company found</div>
      <div class="match">
        <div class="ticker-badge">${esc(r.ticker)}</div>
        <div>
          <div class="match-name">${esc(r.name)}</div>
          <div class="match-meta">
            ${r.exchange ? `<span class="tag">${esc(r.exchange)}</span>` : ''}
            <span>${methodLine(r)}</span>
          </div>
        </div>
      </div>
      ${r.note ? `<div class="note">${esc(r.note)}</div>` : ''}
      ${alts.length ? `<div class="alts">Not this one?
        ${alts.map((a, i) => `<button type="button" class="chip alt" data-i="${i}" title="${esc(a.name)}${a.exchange ? ' · ' + esc(a.exchange) : ''}">${esc(a.ticker)}</button>`).join('')}
      </div>` : ''}
      <div class="actions">
        <button type="button" class="btn primary" id="start">${ICON.arrow}<span>Generate the report</span></button>
        <button type="button" class="btn" id="again">Search again</button>
      </div>`);
    $('#start').addEventListener('click', () => start(r));
    $('#again').addEventListener('click', () => { input.focus(); input.select(); });
    panel.querySelectorAll('.alt').forEach((b) => b.addEventListener('click', () => {
      const a = alts[+b.dataset.i];
      showMatch({ ...a, method: original.method, model: original.model, note: '' }, original);
    }));
    $('#start').focus({ preventScroll: true });
  }

  // ------------------------------------------------------------ run a report
  async function start(r) {
    if (busy) return;
    setBusy(true);
    sceneMode('busy');
    try {
      const job = await api('/api/reports', { ticker: r.ticker, name: r.name });
      if (window.Sides) window.Sides.start(r);
      renderJob(job, r);
      poll(job.id, r);
    } catch (e) {
      sceneMode('idle');
      setBusy(false);
      showError('The report couldn’t start', e.message);
    }
  }

  function poll(id, r) {
    stopPolling();
    const t0 = Date.now();
    let serverElapsed = 0, seenAt = Date.now();
    tickTimer = setInterval(() => {
      const el = $('#timer');
      if (el) el.textContent = fmt(serverElapsed + (Date.now() - seenAt) / 1000);
    }, 250);
    const tick = async () => {
      try {
        const job = await api(`/api/reports/${id}`);
        serverElapsed = job.elapsed_s; seenAt = Date.now();
        if (['ok', 'held', 'failed'].includes(job.status)) { stopPolling(); finish(job, r); return; }
        renderJob(job, r);
      } catch (e) {
        if (Date.now() - t0 > 15000 && /no such job/.test(e.message)) { stopPolling(); finish({ status: 'failed', reason: e.message }, r); return; }
      }
      pollTimer = setTimeout(tick, 1500);
    };
    pollTimer = setTimeout(tick, 600);
  }
  function stopPolling() { clearTimeout(pollTimer); clearInterval(tickTimer); pollTimer = tickTimer = null; }

  const fmt = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;

  function renderJob(job, r) {
    if (window.Sides) window.Sides.stage(job);
    const done = new Set(job.stages_done || []);
    const total = meta.stages.length;
    // narration is most of the wall time, so it gets most of the bar
    const weight = { ingest: 10, analyze: 5, resolve_models: 3, narrate: 62, render: 5, render_pdf: 15 };
    let pct = 2;
    for (const s of meta.stages) {
      if (done.has(s.id)) pct += weight[s.id] || 100 / total;
      else if (s.id === job.stage) pct += (weight[s.id] || 100 / total) * 0.35;
    }
    const title = job.status === 'queued'
      ? `Queued${job.queue_position ? ` · ${job.queue_position} ahead` : ''}`
      : `Analysing ${esc(r.name || job.ticker)}`;
    const existing = $('#steps');
    const steps = meta.stages.map((s) => {
      const state = done.has(s.id) ? 'done' : s.id === job.stage ? 'active' : '';
      return `<li class="step ${state}"><span class="ic">${state === 'done' ? ICON.check : ''}</span>${esc(s.label)}</li>`;
    }).join('');
    if (existing) {
      // update in place so the panel doesn't re-animate every poll
      $('#run-title').innerHTML = title;
      existing.innerHTML = steps;
      $('#bar').style.width = `${Math.min(pct, 97)}%`;
      return;
    }
    show(`
      <div class="kicker">${esc(job.ticker)} · ${job.joined ? 'joined a report already in progress' : 'report in progress'}</div>
      <div class="run-head"><div class="run-title" id="run-title">${title}</div><div class="timer" id="timer">0:00</div></div>
      <div class="bar"><i id="bar"></i></div>
      <ul class="steps" id="steps">${steps}</ul>
      <div class="reason">Every figure is computed in code first; the AI only explains it, and each section is fact-checked before it is published. This usually takes a few minutes.</div>`);
    requestAnimationFrame(() => { $('#bar').style.width = `${Math.min(pct, 97)}%`; });
  }

  function finish(job, r) {
    if (window.Sides) requestAnimationFrame(() => window.Sides.finish(job));
    sceneMode('idle');
    setBusy(false);
    const name = esc(r.name || job.ticker);
    const again = `<button type="button" class="btn" id="another">${ICON.redo}<span>Analyse another company</span></button>`;
    if (job.status === 'ok') {
      const o = job.outputs || {};
      show(`
        <div class="done-head">
          <div class="done-icon">${ICON.check}</div>
          <div><div class="done-title">Your report on ${name} is ready</div>
          <div class="done-sub">Eleven questions, every section fact-checked${job.elapsed_s ? ` · built in ${fmt(job.elapsed_s)}` : ''}.</div></div>
        </div>
        ${job.reason ? `<div class="note">${esc(job.reason)}</div>` : ''}
        <div class="actions">
          ${o.html ? `<a class="btn primary" href="/reports/${encodeURIComponent(o.html)}" target="_blank" rel="noopener">${ICON.open}<span>Open the report</span></a>` : ''}
          ${o.pdf ? `<a class="btn" href="/reports/${encodeURIComponent(o.pdf)}?download=true">${ICON.down}<span>Download PDF</span></a>` : ''}
          ${again}
        </div>`, 'ok');
    } else if (job.status === 'held') {
      show(`
        <div class="done-head">
          <div class="done-icon">${ICON.pause}</div>
          <div><div class="done-title">Report held for review</div>
          <div class="done-sub">A section of the ${name} report failed the fact-check twice, so it wasn’t published. A review bundle was saved under <code>reports/held/</code>.</div></div>
        </div>
        ${job.reason ? `<div class="reason">${esc(job.reason)}</div>` : ''}
        <div class="actions">${again}</div>`, 'held');
    } else {
      show(`
        <div class="done-head">
          <div class="done-icon">${ICON.x}</div>
          <div><div class="done-title">The report couldn’t be built</div>
          <div class="done-sub">Nothing was published for ${name}.</div></div>
        </div>
        ${job.reason ? `<div class="reason">${esc(job.reason)}</div>` : ''}
        <div class="actions">${again}</div>`, 'failed');
    }
    const a = $('#another');
    if (a) a.addEventListener('click', () => { panel.hidden = true; hero.classList.remove('compact'); if (window.Sides) window.Sides.hide(); input.value = ''; input.focus(); });
  }

  function showError(title, detail) {
    show(`
      <div class="done-head">
        <div class="done-icon">${ICON.x}</div>
        <div><div class="done-title">${esc(title)}</div><div class="done-sub">${esc(detail)}</div></div>
      </div>`, 'error');
  }

  // ------------------------------------------------------------ form, chips, placeholder
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const q = input.value.trim() || input.placeholder;
    if (!input.value.trim()) input.value = q;
    resolve(q);
  });
  document.querySelectorAll('#chips .chip').forEach((c) => c.addEventListener('click', () => {
    input.value = c.dataset.q;
    resolve(c.dataset.q);
  }));
  addEventListener('keydown', (e) => {
    if (e.key === '/' && document.activeElement !== input) { e.preventDefault(); input.focus(); }
  });

  const examples = [
    'I want a fundamental analysis report on Tesla',
    'Is the iPhone maker worth owning at this price?',
    'How strong is Coca-Cola’s moat?',
    'Give me the fundamentals of Microsoft',
    'Analyse Nvidia for me',
  ];
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
    let ei = 0, ci = 0, dir = 1;
    const type = () => {
      if (document.activeElement === input || input.value) { setTimeout(type, 1200); return; }
      const ex = examples[ei];
      ci += dir;
      input.placeholder = ex.slice(0, ci) || ' ';
      let delay = dir > 0 ? 45 : 18;
      if (ci >= ex.length) { dir = -1; delay = 2600; }
      if (ci <= 0) { dir = 1; ei = (ei + 1) % examples.length; delay = 350; }
      setTimeout(type, delay);
    };
    setTimeout(type, 3000);
  }

  // ------------------------------------------------------------ 3D tilt
  const tiltEls = () => [form, panel.hidden ? null : panel].filter(Boolean);
  if (matchMedia('(hover: hover)').matches && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    addEventListener('pointermove', (e) => {
      for (const el of tiltEls()) {
        const b = el.getBoundingClientRect();
        const dx = (e.clientX - (b.left + b.width / 2)) / innerWidth;
        const dy = (e.clientY - (b.top + b.height / 2)) / innerHeight;
        el.style.transform = `rotateX(${(-dy * 6).toFixed(2)}deg) rotateY(${(dx * 8).toFixed(2)}deg)`;
        if (el === panel) panel.style.setProperty('--mx', `${((e.clientX - b.left) / b.width * 100).toFixed(1)}%`);
      }
    });
    document.addEventListener('pointerleave', () => tiltEls().forEach((el) => { el.style.transform = ''; }));
  }

  // ------------------------------------------------------------ meta & tape
  api('/api/meta').then((m) => {
    meta = { ...meta, ...m };
    $('#resolver-name').textContent = `resolver · ${(m.resolver_model || '').replace(/^groq:/, '')}`;
    $('#foot').textContent = m.disclaimer || '';
  }).catch(() => {});

  api('/api/tape').then(({ items }) => {
    if (!items || !items.length) return;
    const one = items.map((t) => {
      const cls = t.change_pct == null ? '' : t.change_pct >= 0 ? 'up' : 'down';
      const chg = t.change_pct == null ? '' : `${t.change_pct >= 0 ? '▲' : '▼'} ${Math.abs(t.change_pct).toFixed(2)}%`;
      return `<span class="tk"><b>${esc(t.symbol)}</b><span class="px">${t.price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</span><span class="${cls}">${chg}</span></span>`;
    }).join('');
    $('#tape-track').innerHTML = one + one;  // doubled for a seamless loop
    $('#tape').hidden = false;
  }).catch(() => {});
})();
