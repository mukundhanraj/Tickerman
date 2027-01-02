/* Tickerman core: section registry, routing, data access, stars, and small UI helpers.
   A section file calls Tickerman.section({id, title, order, refreshMinutes, render(root, ctx)}). */
(function () {
  const { icon, meaning } = window.TickermanUI;
  const sections = [];
  const state = { live: null, current: null, timer: null, snapshot: null };

  // ---------- DOM helper: strings always become text, never HTML ----------
  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === 'class') el.className = v;
      else if (k === 'on') for (const [ev, fn] of Object.entries(v)) el.addEventListener(ev, fn);
      else if (k === 'style') el.setAttribute('style', v);
      else if (k === 'href') el.setAttribute('href', safeUrl(v));
      else el.setAttribute(k, v === true ? '' : v);
    }
    for (const kid of kids.flat(Infinity)) {
      if (kid == null || kid === false) continue;
      el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    }
    if (tag === 'a' && /^https?:/.test(el.getAttribute('href') || '')) { el.target = '_blank'; el.rel = 'noopener'; }
    return el;
  }
  function safeUrl(u) { u = String(u || ''); return /^(https?:\/\/|#|\/)/.test(u) || !/^[a-z]+:/i.test(u) ? u : '#'; }

  // ---------- formatting ----------
  const fmt = {
    num(v, d = 1) { return v == null || isNaN(v) ? '—' : Number(v).toLocaleString(undefined, { maximumFractionDigits: d, minimumFractionDigits: 0 }); },
    pct(v, d = 1) { return v == null || isNaN(v) ? '—' : `${Number(v).toFixed(d)}%`; },
    signed(v, d = 1, unit = '') { return v == null || isNaN(v) ? '—' : `${v > 0 ? '+' : ''}${Number(v).toFixed(d)}${unit}`; },
    usd(v) {
      if (v == null || isNaN(v)) return '—';
      const a = Math.abs(v), s = v < 0 ? '-' : '';
      if (a >= 1e12) return `${s}$${(a / 1e12).toFixed(2)}T`;
      if (a >= 1e9) return `${s}$${(a / 1e9).toFixed(2)}B`;
      if (a >= 1e6) return `${s}$${(a / 1e6).toFixed(1)}M`;
      if (a >= 1e3) return `${s}$${(a / 1e3).toFixed(0)}K`;
      return `${s}$${a.toFixed(0)}`;
    },
    date(s) { if (!s) return '—'; const [y, m, d] = String(s).slice(0, 10).split('-').map(Number); return new Date(y, (m || 1) - 1, d || 1).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: d ? 'numeric' : undefined }); },
    ago(epoch) { if (!epoch) return ''; const m = Math.round((Date.now() / 1000 - epoch) / 60); return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`; },
  };

  // ---------- data ----------
  function key(path, params) {
    const q = Object.entries(params || {}).filter(([, v]) => v !== '' && v != null).sort().map(([k, v]) => `${k}=${v}`).join('&');
    return q ? `${path}?${q}` : path;
  }
  async function api(path, params) {
    if (state.live) {
      const r = await fetch(`/api/${key(path, params)}`);
      const body = await r.json().catch(() => ({ error: `Bad response (${r.status})` }));
      if (!r.ok) throw new Error(body.error || `Error ${r.status}`);
      return body;
    }
    if (!state.snapshot) state.snapshot = await fetch('/snapshot.json').then(r => r.json()).catch(() => ({}));
    const hit = state.snapshot[key(path, params)];
    if (hit === undefined) { const e = new Error('Live data needs the desktop app.'); e.snapshot = true; throw e; }
    return hit;
  }

  // Render an async block: shows a loading line, then fn(data) or an error.
  function load(target, path, params, fn) {
    const box = h('div', { class: 'spin' }, 'Loading…');
    target.append(box);
    const t0 = Date.now();
    const slow = setInterval(() => {
      const s = Math.round((Date.now() - t0) / 1000);
      box.textContent = `Still loading (${s}s). The first time, big filings are downloaded from the SEC, which can take a minute or two. After that they open instantly.`;
    }, 5000);
    api(path, params).then(d => { clearInterval(slow); box.replaceWith(fn(d) || h('span')); })
      .catch(e => { clearInterval(slow); box.replaceWith(e.snapshot ? offline() : h('div', { class: 'err' }, e.message)); });
    return box;
  }
  function offline() {
    return h('div', { class: 'empty' }, 'This part reads live data, which this preview copy cannot reach. Open your Tickerman website to see it.');
  }

  // ---------- stars ----------
  const STAR_KEY = 'gains.stars';
  function stars() { try { return JSON.parse(localStorage.getItem(STAR_KEY) || '[]'); } catch { return []; } }
  function saveStars(list) { try { localStorage.setItem(STAR_KEY, JSON.stringify(list)); } catch { } }
  function isStarred(id) { return stars().some(s => s.id === id); }
  function toggleStar(item) {
    const list = stars(); const i = list.findIndex(s => s.id === item.id);
    if (i >= 0) list.splice(i, 1); else list.unshift({ ...item, starredAt: new Date().toISOString(), note: '' });
    saveStars(list); return i < 0;
  }
  function starBtn(item) {
    const b = h('button', { class: 'star', type: 'button', 'aria-pressed': String(isStarred(item.id)), title: 'Star to check later', 'aria-label': `Star ${item.title}` }, icon('star'));
    b.addEventListener('click', () => { b.setAttribute('aria-pressed', String(toggleStar(item))); });
    return b;
  }

  // ---------- charts ----------
  const tip = () => document.getElementById('tip');
  function showTip(ev, text) { const t = tip(); t.hidden = false; t.textContent = text; const x = Math.min(ev.clientX + 12, innerWidth - 270); t.style.left = x + 'px'; t.style.top = (ev.clientY + 14) + 'px'; }
  function hideTip() { tip().hidden = true; }

  // A finance term with a dotted underline: hover, focus or tap shows what it means. Unknown terms stay plain text.
  function term(label) {
    const text = meaning(label);
    if (!text) return label;
    const b = h('button', { type: 'button', class: 'term' }, label);
    const show = () => {
      const t = tip(), r = b.getBoundingClientRect();
      t.hidden = false; t.textContent = text;
      t.style.left = Math.max(8, Math.min(r.left, innerWidth - t.offsetWidth - 8)) + 'px';
      t.style.top = (r.bottom + 8 + t.offsetHeight > innerHeight ? r.top - t.offsetHeight - 8 : r.bottom + 8) + 'px';
      b.setAttribute('aria-describedby', 'tip');
    };
    const hide = () => { hideTip(); b.removeAttribute('aria-describedby'); };
    for (const ev of ['pointerenter', 'focus', 'click']) b.addEventListener(ev, show);
    for (const ev of ['pointerleave', 'blur']) b.addEventListener(ev, hide);
    return b;
  }

  // Says what a chart shows in words, for screen readers.
  function chartLabel(label, pts, f) {
    if (pts.length < 2) return label;
    const ys = pts.map(p => p.y), a = pts[0], b = pts[pts.length - 1];
    return `${label}. From ${f(a.y)} (${a.x}) to ${f(b.y)} (${b.x}). Lowest ${f(Math.min(...ys))}, highest ${f(Math.max(...ys))}.`;
  }

  /* points: [{x: label/date string, y: number, f?: bool forecast}] */
  function lineChart(points, opts = {}) {
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('class', 'chart' + (opts.small ? ' sm' : ''));
    svg.setAttribute('role', 'img');
    const pts = points.filter(p => p.y != null && !isNaN(p.y));
    svg.setAttribute('aria-label', chartLabel(opts.label || 'Chart', pts, opts.format || (v => fmt.num(v, 2))));
    const draw = () => {
      const W = svg.clientWidth || 600, H = svg.clientHeight || (opts.small ? 60 : 220);
      while (svg.firstChild) svg.firstChild.remove();
      if (pts.length < 2) return;
      const padL = opts.small ? 2 : 64, padR = 8, padT = 8, padB = opts.small ? 2 : 22;
      let lo = Math.min(...pts.map(p => p.y)), hi = Math.max(...pts.map(p => p.y));
      if (opts.zero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
      if (lo === hi) { lo -= 1; hi += 1; }
      const X = i => padL + (i / (pts.length - 1)) * (W - padL - padR);
      const Y = v => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
      const el = (t, a) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); svg.append(e); return e; };
      if (!opts.small) {
        for (const v of [lo, (lo + hi) / 2, hi]) {
          el('line', { x1: padL, x2: W - padR, y1: Y(v), y2: Y(v), stroke: 'var(--line)' });
          const t = el('text', { x: padL - 6, y: Y(v) + 4, 'text-anchor': 'end' }); t.textContent = opts.format ? opts.format(v) : fmt.num(v, Math.abs(hi - lo) < 10 ? 1 : 0);
        }
        if (lo < 0 && hi > 0) el('line', { x1: padL, x2: W - padR, y1: Y(0), y2: Y(0), stroke: 'var(--mute)' });
        const first = el('text', { x: padL, y: H - 4 }); first.textContent = String(pts[0].x).slice(0, 7);
        const last = el('text', { x: W - padR, y: H - 4, 'text-anchor': 'end' }); last.textContent = String(pts[pts.length - 1].x).slice(0, 7);
      }
      const split = pts.findIndex(p => p.f);
      const path = arr => arr.map(([i, p], n) => `${n ? 'L' : 'M'}${X(i).toFixed(1)},${Y(p.y).toFixed(1)}`).join('');
      const idx = pts.map((p, i) => [i, p]);
      const solid = split > 0 ? idx.slice(0, split + 1) : idx;
      if (opts.area && split < 0) {
        const gid = 'g' + Math.random().toString(36).slice(2, 8);
        const defs = el('defs', {}); const g = document.createElementNS(NS, 'linearGradient'); g.setAttribute('id', gid); g.setAttribute('x1', 0); g.setAttribute('x2', 0); g.setAttribute('y1', 0); g.setAttribute('y2', 1);
        for (const [o, op] of [[0, 0.32], [1, 0]]) { const st = document.createElementNS(NS, 'stop'); st.setAttribute('offset', o); st.setAttribute('stop-color', opts.color || 'var(--accent)'); st.setAttribute('stop-opacity', op); g.append(st); }
        defs.append(g);
        el('path', { d: path(solid) + `L${X(pts.length - 1).toFixed(1)},${H - padB}L${X(0).toFixed(1)},${H - padB}Z`, fill: `url(#${gid})`, stroke: 'none' });
      }
      el('path', { d: path(solid), fill: 'none', stroke: opts.color || 'var(--ink)', 'stroke-width': 2 });
      if (split > 0) el('path', { d: path(idx.slice(split)), fill: 'none', stroke: 'var(--red)', 'stroke-width': 2, 'stroke-dasharray': '5 4' });
      const lp = pts[pts.length - 1];
      el('circle', { cx: X(pts.length - 1), cy: Y(lp.y), r: 3.5, fill: split > 0 ? 'var(--red)' : (opts.color || 'var(--ink)') });
      const hit = el('rect', { x: padL, y: 0, width: Math.max(0, W - padL - padR), height: H, fill: 'transparent' });
      const cursor = el('line', { x1: 0, x2: 0, y1: padT, y2: H - padB, stroke: 'var(--mute)', 'stroke-dasharray': '3 3', opacity: 0 });
      hit.addEventListener('pointermove', ev => {
        const r = svg.getBoundingClientRect(); const i = Math.max(0, Math.min(pts.length - 1, Math.round((ev.clientX - r.left - padL) / (W - padL - padR) * (pts.length - 1))));
        cursor.setAttribute('x1', X(i)); cursor.setAttribute('x2', X(i)); cursor.setAttribute('opacity', 1);
        showTip(ev, `${pts[i].x}${pts[i].f ? ' (forecast)' : ''}: ${opts.format ? opts.format(pts[i].y) : fmt.num(pts[i].y, 2)}`);
      });
      hit.addEventListener('pointerleave', () => { cursor.setAttribute('opacity', 0); hideTip(); });
    };
    const ro = new ResizeObserver(draw); ro.observe(svg);
    return svg;
  }

  /* rows: [{label, value, text?}] horizontal % bars */
  function bars(rows, opts = {}) {
    const max = opts.max || Math.max(...rows.map(r => Math.abs(r.value) || 0), 1);
    return h('div', { class: 'bars' }, rows.map(r =>
      h('div', { class: 'b' }, h('span', {}, r.label),
        h('div', { class: 'bar' + (opts.red ? ' r' : '') }, h('i', { style: `width:${Math.max(0.5, Math.abs(r.value) / max * 100).toFixed(2)}%` })),
        h('span', {}, r.text ?? fmt.pct(r.value)))));
  }

  function table(cols, rows) {
    const t = h('table', { class: 'stack' },
      h('thead', {}, h('tr', {}, cols.map(c => h('th', { class: c.n ? 'n' : '', scope: 'col' }, c.label || h('span', { class: 'sr' }, 'Actions'))))),
      h('tbody', {}, rows.map(r => h('tr', {}, cols.map(c => h('td', { class: c.n ? 'n' : '', 'data-l': c.label }, c.get(r)))))));
    return h('div', { class: 'scroll' }, t);
  }

  function tabs(items, onPick, initial) {
    const box = h('div', { class: 'tabs', role: 'group' });
    const pick = id => { for (const b of box.children) b.setAttribute('aria-pressed', String(b.dataset.id === id)); onPick(id); };
    for (const it of items) box.append(h('button', { type: 'button', 'data-id': it.id, 'aria-pressed': 'false', on: { click: () => pick(it.id) } }, it.label));
    queueMicrotask(() => pick(initial || items[0].id));
    return box;
  }

  // Tabs that are links. On narrow screens they scroll sideways, starting at the current one.
  function subnav(label, items, current) {
    const nav = h('nav', { class: 'subnav', 'aria-label': label }, items.map(([id, text, href]) => h('a', { href, 'aria-current': id === current ? 'page' : null }, text)));
    requestAnimationFrame(() => { const on = nav.querySelector('[aria-current]'); if (on) nav.scrollLeft = on.offsetLeft - nav.offsetLeft - 48; });
    return nav;
  }

  // ---------- pages, sections and routing ----------
  // A page has a path pattern such as '/stock/:ticker/:tab?'. Old-style sections are pages at '/<id>'.
  const pages = [];
  function section(def) { sections.push(def); sections.sort((a, b) => (a.order || 50) - (b.order || 50)); }
  function page(def) { pages.push(def); }
  function match(pattern, path) {
    const p = pattern.split('/').filter(Boolean), a = path.split('/').filter(Boolean).map(decodeURIComponent);
    const params = {};
    for (let i = 0; i < Math.max(p.length, a.length); i++) {
      const seg = p[i];
      if (seg == null) return null;
      if (seg.startsWith(':')) { const opt = seg.endsWith('?'); const k = seg.slice(1).replace('?', ''); if (a[i] == null) { if (opt) continue; return null; } params[k] = a[i]; }
      else if (seg !== a[i]) return null;
    }
    return params;
  }
  function resolveRoute() {
    const path = location.pathname.replace(/\/+$/, '') || '/';
    for (const pg of pages) { const params = match(pg.path, path); if (params) return { pg, params }; }
    const id = path.slice(1).split('/')[0];
    const sec = sections.find(s => s.id === id);
    if (sec) return { pg: { path: '/' + sec.id, nav: sec.id, title: sec.title, render: (root, params) => sec.render(root, ctx), refreshMinutes: sec.refreshMinutes }, params: {} };
    return { pg: pages.find(p => p.path === '/') || { render: r => r.append(h('p', {}, 'Page not found.')) }, params: {} };
  }
  function go(url, replace) {
    if (url === location.pathname + location.search && !replace) return;
    history[replace ? 'replaceState' : 'pushState'](null, '', url);
    render();
    scrollTo(0, 0);
    document.getElementById('main').focus({ preventScroll: true });   // keyboard and screen-reader users land on the new page
  }
  // Background refreshes: redraw only if you haven't touched the page, otherwise offer a button.
  function refresh() {
    if (!state.touched) return render();
    const main = document.getElementById('main');
    if (!main.querySelector('.fresh')) main.prepend(h('p', { class: 'note fresh', role: 'status' }, 'Newer data may be available. ', h('button', { class: 'btn sm', type: 'button', on: { click: () => render() } }, 'Refresh this page')));
  }
  function render() {
    state.touched = false;
    const { pg, params } = resolveRoute();
    state.current = pg;
    const navId = pg.nav || (pg.path || '').split('/')[1] || 'home';
    const path = location.pathname.replace(/\/+$/, '') || '/';
    if (navId === 'stock' && params.ticker) { const t = params.ticker.toUpperCase(); if (t !== lastTicker()) { try { localStorage.setItem('gains.lastTicker', t); } catch { } } }
    buildNav();
    // The closest menu entry: '/markets/crypto' beats '/markets'; pages outside the menu use their own nav id.
    for (const box of ['sidenav', 'bottombar']) {
      const links = [...document.querySelectorAll(`#${box} a`)];
      const under = links.filter(a => a.dataset.at !== '/' && (path === a.dataset.at || path.startsWith(a.dataset.at + '/'))).sort((a, b) => b.dataset.at.length - a.dataset.at.length)[0];
      const on = under || links.find(a => a.dataset.at === (navId === 'home' ? '/' : '/' + navId));
      for (const a of links) a === on ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current');
    }
    hideTip();
    openMenu(false);
    document.title = (typeof pg.title === 'function' ? pg.title(params) : pg.title) ? `${typeof pg.title === 'function' ? pg.title(params) : pg.title} · Tickerman` : 'Tickerman';
    const say = document.getElementById('announce'); if (say && say.textContent !== document.title) say.textContent = document.title;
    const main = document.getElementById('main');
    main.replaceChildren();
    if (state.live && state.contactSet === false) main.append(h('p', { class: 'note' }, h('b', {}, 'One setting missing. '), state.hosted ? 'The website cannot see GAINS_CONTACT_EMAIL, so the SEC refuses its requests. In Vercel open your project, then Settings, then Environment Variables. Add the key GAINS_CONTACT_EMAIL with your email as the value, tick Production, and save. Then open Deployments, click ⋯ on the newest one and choose Redeploy. A variable only reaches the site after a redeploy.' : 'The SEC blocks tools that do not give a contact email, so company, fund and insider data may fail. Open settings.bat in Notepad, put your email after "set GAINS_CONTACT_EMAIL=", save, then close and restart Tickerman.'));
    if (!state.live) main.append(h('p', { class: 'note' }, h('b', {}, 'Preview. '), 'This copy shows the hand-checked research only. The Tickerman website fills every page with live data from the SEC and other free sources.'));
    try { pg.render(main, params, ctx); } catch (e) { main.append(h('div', { class: 'err' }, `This page failed to draw: ${e.message}`)); console.error(e); }
    clearInterval(state.timer);
    if (state.live && pg.refreshMinutes) state.timer = setInterval(() => { if (!document.hidden) { refresh(); stamp(); } }, pg.refreshMinutes * 60000);
    stamp();
  }
  function stamp() {
    const s = document.getElementById('status');
    if (!s) return;
    s.replaceChildren(h('span', { class: 'dot' + (state.live ? '' : ' snap') }),
      state.live ? h('span', {}, h('b', {}, 'Live'), ` · ${new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}`)
        : h('span', {}, h('b', {}, 'Preview')));
  }
  // The menu, by what you want to do. A new section file that isn't listed here is added to the last group.
  const MENU = [
    ['', [['', 'Home', 'home'], ['portfolio', 'Portfolio', 'briefcase'], ['starred', 'Starred', 'star']]],
    ['Research stocks', [['stock', 'Stock page', 'chart'], ['screener', 'Screener', 'sliders'], ['compare', 'Compare', 'compare'], ['supply', 'Supply chain', 'network'], ['companies', 'New filings', 'file'], ['owners/ipos', 'IPO watch', 'rocket']]],
    ['Who is buying', [['smart', 'Smart money', 'users'], ['politicians', 'Politicians', 'landmark'], ['owners', 'Who owns what', 'building'], ['funds', 'Funds & insiders', 'wallet'], ['etfs', 'ETFs', 'layers']]],
    ['Markets & economy', [['markets', 'Markets', 'trending'], ['markets/crypto', 'Crypto', 'coin'], ['calendar', 'Calendar', 'calendar'], ['countries', 'Countries', 'globe'], ['money', 'Where money is moving', 'money']]],
    ['More', [['quant', 'Quant tools', 'flask'], ['data', 'Data & setup', 'database']]],
  ];
  const BOTTOM = [['', 'Home', 'home'], ['markets', 'Markets', 'trending'], ['screener', 'Screener', 'sliders'], ['portfolio', 'Portfolio', 'briefcase']];
  const lastTicker = () => { try { return localStorage.getItem('gains.lastTicker') || 'AAPL'; } catch { return 'AAPL'; } };
  let builtFor = null;
  function buildNav() {
    const t = lastTicker();
    if (builtFor === t) return;
    builtFor = t;
    const link = ([id, label, ic]) => h('a', { href: id === 'stock' ? `/stock/${encodeURIComponent(t)}` : `/${id}`, 'data-at': `/${id}` }, icon(ic), h('span', {}, label), id === 'stock' ? h('span', { class: 'tk' }, t) : '');
    const listed = new Set(MENU.flatMap(([, items]) => items.map(([id]) => id)));
    const extra = sections.filter(s => !listed.has(s.id)).map(s => [s.id, s.title, 'file']);
    const side = document.getElementById('sidenav');
    if (side) side.replaceChildren(...MENU.flatMap(([title, items], i) => [title ? h('h2', { class: 'grp' }, title) : '', ...(i === MENU.length - 1 ? [...items, ...extra] : items).map(link)]).filter(Boolean));
    const bar = document.getElementById('bottombar'), mb = document.getElementById('menu-btn');
    if (bar) { bar.querySelectorAll('a').forEach(a => a.remove()); mb.before(...BOTTOM.map(link)); }
  }
  // Slide-in menu on tablets and phones. While it is open the page behind can't be reached.
  function openMenu(open) {
    const was = document.body.classList.contains('side-open');
    if (open === was) return;
    document.body.classList.toggle('side-open', open);
    for (const id of ['maincol', 'bottombar']) document.getElementById(id).inert = open;
    const mb = document.getElementById('menu-btn');
    mb.setAttribute('aria-expanded', String(open));
    if (open) document.getElementById('side-close').focus(); else if (document.getElementById('side').contains(document.activeElement)) mb.focus();
  }
  function setTheme(t) {
    document.documentElement.dataset.theme = t;
    try { localStorage.setItem('gains.theme', t); } catch { }
    const b = document.getElementById('theme-btn'), to = t === 'light' ? 'dark' : 'light';
    if (b) { b.replaceChildren(icon(t === 'light' ? 'moon' : 'sun')); b.title = `Switch to ${to} theme`; b.setAttribute('aria-label', b.title); }
  }
  function sizer() {
    const box = document.getElementById('sizer');
    if (!box) return;
    const now = () => document.documentElement.dataset.size || 'm';
    const draw = () => { for (const b of box.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.size === now())); };
    box.append(h('span', {}, 'Text size'), ...[['m', 'Normal text'], ['l', 'Larger text'], ['xl', 'Largest text']].map(([id, label]) => h('button', { type: 'button', 'data-size': id, 'aria-label': label, title: label, on: { click: () => { document.documentElement.dataset.size = id; try { localStorage.setItem('gains.size', id); } catch { } draw(); } } }, 'A')));
    draw();
  }
  // Non-stock assets the main search knows (they open /asset/SYMBOL instead of a stock page).
  const ASSETS = [['BTC-USD', 'Bitcoin', 'bitcoin btc crypto'], ['ETH-USD', 'Ethereum', 'ethereum eth ether crypto'], ['SOL-USD', 'Solana', 'solana sol crypto'],
    ['XRP-USD', 'XRP', 'xrp ripple crypto'], ['BNB-USD', 'BNB', 'bnb binance crypto'], ['DOGE-USD', 'Dogecoin', 'dogecoin doge crypto'], ['ADA-USD', 'Cardano', 'cardano ada crypto'],
    ['TRX-USD', 'TRON', 'tron trx crypto'], ['AVAX-USD', 'Avalanche', 'avalanche avax crypto'], ['LINK-USD', 'Chainlink', 'chainlink link crypto'], ['DOT-USD', 'Polkadot', 'polkadot dot crypto'],
    ['LTC-USD', 'Litecoin', 'litecoin ltc crypto'], ['BCH-USD', 'Bitcoin Cash', 'bitcoin cash bch crypto'], ['XLM-USD', 'Stellar', 'stellar xlm crypto'], ['SHIB-USD', 'Shiba Inu', 'shiba inu shib crypto'],
    ['GC=F', 'Gold', 'gold commodity'], ['SI=F', 'Silver', 'silver commodity'], ['CL=F', 'Crude oil (WTI)', 'oil crude wti commodity'], ['NG=F', 'Natural gas', 'natural gas commodity'],
    ['^GSPC', 'S&P 500', 's&p 500 sp500 spx index'], ['^IXIC', 'Nasdaq Composite', 'nasdaq index'], ['^DJI', 'Dow Jones', 'dow jones index'], ['^NSEI', 'Nifty 50', 'nifty india index'],
    ['EURUSD=X', 'Euro / dollar', 'euro eur forex'], ['USDINR=X', 'Dollar / rupee', 'rupee inr forex'], ['USDJPY=X', 'Dollar / yen', 'yen jpy forex']];
  const ASSET_NAMES = Object.fromEntries(ASSETS.map(([s, n]) => [s, n]));
  const isAsset = t => /[=^]|-USD$/.test(t) || t in ASSET_NAMES;
  function assetHits(q) {
    q = q.toLowerCase();
    return ASSETS.filter(([s, n, kw]) => s.toLowerCase().startsWith(q) || n.toLowerCase().startsWith(q) || kw.split(' ').some(w => w.startsWith(q) && q.length >= 3))
      .slice(0, 4).map(([s, n]) => ({ ticker: s, name: n, asset: true }));
  }

  function searchBox(onPick, opts = {}) {
    const input = h('input', { type: 'search', placeholder: opts.placeholder || 'Search a stock: ticker or name', 'aria-label': opts.label || 'Search stocks', autocomplete: 'off', class: 'q', value: opts.value || null, role: 'combobox', 'aria-expanded': 'false', 'aria-autocomplete': 'list' });
    const uid = 'ac' + Math.random().toString(36).slice(2, 8);
    const list = h('div', { class: 'ac', id: uid, hidden: true, role: 'listbox', 'aria-label': 'Suggestions' });
    input.setAttribute('aria-controls', uid);
    const shown = on => { list.hidden = !on; input.setAttribute('aria-expanded', String(on)); if (!on) input.removeAttribute('aria-activedescendant'); };
    let timer, items = [], sel = -1, note = '', seq = 0, pending = null, looked = '';
    const pick = it => { seq++; pending = null; clearTimeout(timer); shown(false); input.value = opts.keep ? it.ticker : ''; (onPick || (t => go(isAsset(t.ticker) ? `/asset/${encodeURIComponent(t.ticker)}` : `/stock/${encodeURIComponent(t.ticker)}`)))(it); };
    const draw = () => {
      list.replaceChildren(...items.map((it, i) => h('button', { type: 'button', role: 'option', id: `${uid}-${i}`, tabindex: -1, 'aria-selected': String(i === sel), on: { mousedown: e => { e.preventDefault(); pick(it); } } }, h('b', {}, it.ticker), ' ', h('span', { class: 'muted' }, it.name), it.asset ? h('span', { class: 'badge info' }, 'market') : '')),
        ...(note ? [h('div', { class: 'ac-note small muted', role: 'status' }, note)] : []));
      shown(items.length > 0 || !!note);
      if (items[sel]) { input.setAttribute('aria-activedescendant', `${uid}-${sel}`); list.children[sel].scrollIntoView({ block: 'nearest' }); } else input.removeAttribute('aria-activedescendant');
    };
    // Only the newest search may fill the list: a slow answer to an earlier keystroke is dropped.
    const lookup = q => {
      const mine = ++seq, extra = assetHits(q);
      items = extra; sel = -1; note = extra.length ? '' : 'Searching…'; draw();
      return pending = api('sec/search', { q, limit: 8 }).then(r => { if (mine !== seq) return; items = [...extra, ...r].slice(0, 10); note = items.length ? '' : `No US-listed stock matches “${q}”.`; },
        e => { if (mine === seq) note = e.snapshot ? 'Search needs live data.' : 'Could not search just now. Press Enter to try again.'; })
        .then(() => { if (mine !== seq) return false; pending = null; draw(); return true; });
    };
    // Enter opens the highlighted row, else the exact ticker, else the best match; it waits for the answer if needed.
    const enter = async () => {
      const q = input.value.trim();
      if (!q) return;
      if (items[sel]) return pick(items[sel]);
      clearTimeout(timer);
      if (looked !== q || !items.length || pending) { looked = q; if (!await lookup(q)) return; }
      const hit = items.find(it => it.ticker.toUpperCase() === q.toUpperCase()) || items[0];
      if (hit) pick(hit);
    };
    input.addEventListener('input', () => { clearTimeout(timer); const q = input.value.trim(); seq++; pending = null; sel = -1; if (!q) { items = []; note = ''; looked = ''; draw(); return; } timer = setTimeout(() => { looked = q; lookup(q); }, 180); });
    input.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown') { sel = Math.min(items.length - 1, sel + 1); draw(); e.preventDefault(); }
      else if (e.key === 'ArrowUp') { sel = Math.max(0, sel - 1); draw(); e.preventDefault(); }
      else if (e.key === 'Enter') { e.preventDefault(); enter(); }
      else if (e.key === 'Escape') { shown(false); }
    });
    input.addEventListener('blur', () => setTimeout(() => shown(false), 150));
    return h('div', { class: 'search' }, icon('search'), input, list);
  }

  // ---------- account: sign in with Google, keep saved data in the cloud ----------
  const SYNC = ['gains.portfolio', 'gains.watchlist', 'gains.stars', 'gains.screener', 'gains.seen'];
  const account = { cfg: null, email: null, status: '' };
  let pushTimer = null, applying = false;
  function localData() { const d = {}; for (const k of SYNC) { const v = localStorage.getItem(k); if (v != null) d[k] = v; } return d; }
  async function post(path, body) {
    const r = await fetch('/api/account/' + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}), credentials: 'same-origin' });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || `Error ${r.status}`);
    return j;
  }
  function pushSoon() {
    if (!account.email || applying) return;
    clearTimeout(pushTimer);
    pushTimer = setTimeout(async () => { try { await post('data', { data: localData() }); account.status = 'Saved'; } catch (e) { account.status = 'Not saved: ' + e.message; } drawAcct(); }, 800);
  }
  const _set = Storage.prototype.setItem, _rm = Storage.prototype.removeItem;
  Storage.prototype.setItem = function (k, v) { _set.call(this, k, v); if (this === window.localStorage && SYNC.includes(k)) pushSoon(); };
  Storage.prototype.removeItem = function (k) { _rm.call(this, k); if (this === window.localStorage && SYNC.includes(k)) pushSoon(); };
  // merge two saved values: lists are joined (no duplicates), anything else takes the cloud copy
  function merge(cloud, local) {
    try {
      const a = JSON.parse(cloud), b = JSON.parse(local);
      if (Array.isArray(a) && Array.isArray(b)) { const seen = new Set(a.map(x => JSON.stringify(x))); return JSON.stringify(a.concat(b.filter(x => !seen.has(JSON.stringify(x))))); }
    } catch { }
    return cloud;
  }
  async function pull(mergeLocal) {
    const r = await fetch('/api/account/data', { credentials: 'same-origin' });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || `Error ${r.status}`);
    const cloud = j.data || {}, local = localData();
    let changed = false;
    applying = true;
    try {
      for (const k of SYNC) {
        if (cloud[k] == null) continue;
        const v = mergeLocal && local[k] != null ? merge(cloud[k], local[k]) : cloud[k];
        if (v !== localStorage.getItem(k)) { _set.call(localStorage, k, v); changed = true; }
      }
    } finally { applying = false; }
    const merged = localData();
    if (!j.updated || JSON.stringify(merged) !== JSON.stringify(cloud)) await post('data', { data: merged });
    account.status = 'Synced';
    return changed;
  }
  function drawAcct() {
    const box = document.getElementById('acct');
    if (!box) return;
    if (!account.cfg) { box.replaceChildren(); return; }
    if (!account.cfg.enabled || account.cfg.storage === 'none') { box.replaceChildren(h('a', { href: '/account', class: 'small muted' }, 'Sign-in: not set up')); return; }
    box.replaceChildren(account.email
      ? h('a', { href: '/account', class: 'acct-in', title: account.status }, h('span', { class: 'ic', 'aria-hidden': 'true' }, '●'), h('span', {}, account.email, h('span', { class: 'small muted' }, account.status ? ` · ${account.status}` : '')))
      : h('a', { href: '/account', class: 'btn sm red' }, 'Sign in with Google'));
  }
  async function initAccount() {
    try { const r = await fetch('/api/account/config', { credentials: 'same-origin' }); account.cfg = await r.json(); account.email = account.cfg.email; } catch { account.cfg = null; }
    drawAcct();
    if (account.email && account.cfg.storage !== 'none') {
      try { if (await pull(false)) refresh(); } catch (e) { account.status = 'Sync failed: ' + e.message; }
      drawAcct();
    }
  }
  function loadGoogle() {
    return window.google?.accounts?.id ? Promise.resolve() : new Promise((ok, fail) => {
      const s = document.createElement('script'); s.src = 'https://accounts.google.com/gsi/client'; s.async = true; s.onload = ok; s.onerror = () => fail(new Error('Google sign-in could not load'));
      document.head.append(s);
    });
  }
  function googleButton(box, onDone) {
    loadGoogle().then(() => {
      google.accounts.id.initialize({ client_id: account.cfg.client_id, callback: async resp => {
        try { const j = await post('login', { credential: resp.credential }); account.email = j.email; account.status = 'Syncing…'; drawAcct(); await pull(true); drawAcct(); onDone && onDone(); }
        catch (e) { box.append(h('div', { class: 'err' }, e.message)); }
      } });
      google.accounts.id.renderButton(box, { theme: document.documentElement.dataset.theme === 'light' ? 'outline' : 'filled_black', size: 'large', text: 'signin_with', shape: 'pill' });
    }).catch(e => box.append(h('div', { class: 'err' }, e.message)));
  }
  async function signOut() {
    try { await post('logout'); } catch { }
    account.email = null; account.status = ''; drawAcct();
    try { window.google?.accounts?.id?.disableAutoSelect(); } catch { }
  }

  async function start() {
    try { const r = await fetch('/api/health'); const j = await r.json(); state.live = r.ok && j.ok === true; state.contactSet = j.contact_set; state.hosted = j.hosted; state.version = j.version; } catch { state.live = false; }
    if (location.pathname === '/' && /^#[a-z]/.test(location.hash) && location.hash !== '#main') history.replaceState(null, '', '/' + location.hash.slice(1).split('-')[0]);  // old bookmarks
    buildNav();
    setTheme(document.documentElement.dataset.theme === 'light' ? 'light' : 'dark');
    document.getElementById('theme-btn')?.addEventListener('click', () => setTheme(document.documentElement.dataset.theme === 'light' ? 'dark' : 'light'));
    const mb = document.getElementById('menu-btn');
    mb?.addEventListener('click', e => { e.stopPropagation(); openMenu(true); });
    document.getElementById('side-close')?.addEventListener('click', () => openMenu(false));
    document.addEventListener('click', e => { if (!e.target.closest('#side')) openMenu(false); });
    matchMedia('(min-width:1001px)').addEventListener('change', e => { if (e.matches) openMenu(false); });
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') { hideTip(); openMenu(false); }
      if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !e.target.closest?.('input,select,textarea')) { e.preventDefault(); document.querySelector('#searchbox input')?.focus(); }
    });
    document.addEventListener('pointerdown', e => { if (!e.target.closest?.('.term')) hideTip(); if (e.target.closest?.('#main')) state.touched = true; });
    document.addEventListener('keydown', e => { if (e.target.closest?.('#main') && e.target.id !== 'main') state.touched = true; });
    document.addEventListener('scroll', hideTip, { capture: true, passive: true });
    sizer();
    const ver = document.getElementById('side-ver'); if (ver) ver.textContent = state.version ? `Version ${state.version}` : '';
    const sb = document.getElementById('searchbox'); if (sb) sb.append(searchBox(null, { placeholder: 'Search stocks or crypto' }));
    document.addEventListener('click', e => {
      const a = e.target.closest('a[href]');
      if (!a || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || a.target) return;
      const href = a.getAttribute('href');
      if (!href.startsWith('/') || href.startsWith('//') || href.startsWith('/api/')) return;
      e.preventDefault(); go(href);
    });
    addEventListener('popstate', render);
    render();
    initAccount();
  }

  const ctx = { account, googleButton, signOut, h, fmt, api, load, starBtn, isStarred, stars, saveStars, lineChart, bars, table, tabs, subnav, icon, term, chartLabel, offline, go, page, searchBox, get live() { return state.live; }, get hosted() { return state.hosted; } };
  window.Tickerman = { section, start, ASSET_NAMES, ...ctx };
})();
