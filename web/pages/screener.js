/* Screener: every listed US company in the market table, filtered and sorted in the browser (no 50-row cap). */
(function () {
  const { h, fmt, api, page, rating } = Tickerman;
  const KEY = 'gains.screener';
  const F = {  // field: [label, kind]   kind: % percent, x multiple, $ money, s score, t text
    ticker: ['Ticker', 't'], name: ['Company', 't'], industry: ['Industry', 't'], price: ['Price', 'p'], market_cap: ['Market cap', '$'],
    score: ['Overall score', 's'], score_valuation: ['Valuation score', 's'], score_growth: ['Growth score', 's'], score_profitability: ['Profitability score', 's'],
    score_management: ['Management score', 's'], score_health: ['Health score', 's'], score_dividends: ['Dividend score', 's'],
    pe: ['P/E', 'x'], pfcf: ['P/FCF', 'x'], pocf: ['P/OCF', 'x'], ps: ['P/S', 'x'], pb: ['P/B', 'x'], ev_ebitda: ['EV/EBITDA', 'x'],
    fcf_yield: ['FCF yield', '%'], dividend_yield: ['Dividend yield', '%'], shareholder_yield: ['Shareholder yield', '%'],
    revenue: ['Revenue', '$'], net_income: ['Net income', '$'], fcf: ['Free cash flow', '$'],
    gross_margin: ['Gross margin', '%'], operating_margin: ['Operating margin', '%'], net_margin: ['Net margin', '%'], fcf_margin: ['FCF margin', '%'],
    roe: ['ROE', '%'], roic: ['ROIC', '%'], revenue_growth: ['Revenue growth', '%'], eps_growth: ['EPS growth', '%'], fcf_growth: ['FCF growth', '%'],
    debt_to_equity: ['Debt / equity', 'x'], current_ratio: ['Current ratio', 'x'], interest_coverage: ['Interest coverage', 'x'],
    payout_ratio: ['Payout ratio', '%'], sbc_to_revenue: ['Stock pay / revenue', '%'], next_earnings: ['Next earnings (est.)', 'd'],
  };
  const DEFAULT_COLS = ['ticker', 'name', 'market_cap', 'score', 'score_valuation', 'score_growth', 'pe', 'pfcf', 'pocf', 'net_margin', 'fcf_margin'];
  const PRESETS = {
    'Quality at a fair price': [['score', 3.5, null], ['score_valuation', 2.5, null], ['market_cap', 2e9, null]],
    'Cash machines': [['fcf_margin', 20, null], ['roic', 15, null], ['debt_to_equity', null, 1]],
    'Fast growers': [['revenue_growth', 20, null], ['score_growth', 4, null], ['gross_margin', 40, null]],
    'Dividend payers': [['dividend_yield', 2.5, null], ['payout_ratio', null, 75], ['score_health', 3, null]],
    'Cheap on cash flow': [['pfcf', 0.01, 12], ['fcf_growth', 0, null]],
  };
  const fmtv = (k, v) => {
    if (v == null || v === '') return '—';
    const kind = (F[k] || [])[1];
    return kind === '%' ? fmt.pct(v, 1) : kind === 'x' ? fmt.num(v, 1) + '×' : kind === '$' ? fmt.usd(v) : kind === 'p' ? '$' + fmt.num(v, 2) : kind === 'd' ? fmt.date(v) : kind === 's' ? fmt.num(v, 1) : String(v);
  };
  // "1.5B", "$500m" and "2,000,000" all work in money filters
  const readMoney = s => { const m = /^\$?([\d.,]+)\s*(k|m|b|t|thousand|million|billion|trillion)?$/i.exec(s.trim()); return m ? parseFloat(m[1].replace(/,/g, '')) * ({ k: 1e3, m: 1e6, b: 1e9, t: 1e12 }[(m[2] || ' ')[0].toLowerCase()] || 1) : NaN; };
  const showMoney = v => { if (v == null) return ''; for (const [n, u] of [[1e12, 'T'], [1e9, 'B'], [1e6, 'M'], [1e3, 'K']]) if (Math.abs(v) >= n) return +(v / n).toFixed(3) + u; return String(v); };
  const saved = () => { try { return JSON.parse(localStorage.getItem(KEY) || 'null') || {}; } catch { return {}; } };
  const save = s => { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch { } };

  page({
    path: '/screener', title: 'Screener',
    render(root) {
      root.append(h('h1', {}, 'Screener'), h('p', { class: 'lede' }, 'Filter every listed US company by value, quality, growth and score. Scores compare each company with its industry peers.'));
      const box = h('div', { class: 'spin' }, 'Loading the market table…');
      root.append(box);
      const tryLoad = () => api('screener/table').then(d => {
        if (!d.ready) {
          box.textContent = d.building ? `Preparing the market table the first time (${d.progress || 'starting'}). This takes 5 to 15 minutes; the page refreshes itself.` : (d.error ? `The market table could not be built: ${d.error}` : 'The market table is not ready yet.');
          setTimeout(() => document.body.contains(box) && tryLoad(), 15000); return;
        }
        box.replaceWith(screener(d));
      }).catch(e => { box.replaceWith(h('div', { class: e.snapshot ? 'empty' : 'err' }, e.snapshot ? 'The screener needs live data.' : e.message)); });
      tryLoad();
    },
  });

  function screener(d) {
    const st = Object.assign({ filters: [['score', 3.5, null], ['market_cap', 1e9, null]], cols: DEFAULT_COLS, sort: [['score', -1]], industry: '', q: '' }, saved());
    const out = h('div'), filtersBox = h('div', { class: 'filters' }), results = h('div');
    const industries = [...new Set(d.rows.map(r => r.industry).filter(Boolean))].sort();
    const indSel = h('select', { 'aria-label': 'Industry' }, h('option', { value: '' }, 'All industries'), industries.map(i => h('option', { value: i, selected: i === st.industry }, i)));
    indSel.addEventListener('change', () => { st.industry = indSel.value; run(); });
    const q = h('input', { type: 'search', placeholder: 'Find a stock: name or ticker', value: st.q, 'aria-label': 'Filter by name' });
    q.addEventListener('input', () => { st.q = q.value; run(); });
    const numFields = Object.keys(F).filter(k => !['t', 'd'].includes(F[k][1]));
    const drawFilters = () => {
      filtersBox.replaceChildren(...st.filters.map((f, i) => {
        const sel = h('select', { 'aria-label': 'Metric' }, numFields.map(k => h('option', { value: k, selected: k === f[0] }, F[k][0])));
        const cash = F[f[0]][1] === '$', name = F[f[0]][0];
        const msg = h('p', { class: 'form-err', role: 'status', id: `ferr${i}` });
        const box = (at, hint, label) => {
          const el = cash ? h('input', { type: 'text', placeholder: `${hint}, e.g. 1B`, value: showMoney(f[at]), 'aria-label': `${label} ${name}` })
            : h('input', { type: 'number', step: 'any', placeholder: hint, value: f[at] ?? '', 'aria-label': `${label} ${name}` });
          el.addEventListener('input', () => { const v = el.value.trim() === '' ? null : cash ? readMoney(el.value) : +el.value; const bad = v !== null && isNaN(v); el.setAttribute('aria-invalid', String(bad)); el.setAttribute('aria-describedby', msg.id); msg.textContent = bad ? 'Not applied yet. Write a number such as 500M or 2B.' : ''; if (!bad) { f[at] = v; run(); } });
          return el;
        };
        const mn = box(1, 'min', 'Minimum'), mx = box(2, 'max', 'Maximum');
        sel.addEventListener('change', () => { if (F[sel.value][1] !== F[f[0]][1]) f[1] = f[2] = null; f[0] = sel.value; drawFilters(); run(); filtersBox.querySelectorAll('select')[i]?.focus(); });
        return h('div', { class: 'frow' }, sel, mn, mx, h('button', { class: 'btn sm', type: 'button', 'aria-label': `Remove the ${name} filter`, on: { click: () => { st.filters.splice(i, 1); drawFilters(); run(); (filtersBox.querySelectorAll('.frow button')[Math.min(i, st.filters.length - 1)] || filtersBox.querySelector('.row button')).focus(); } } }, 'Remove'), msg);
      }), h('div', { class: 'row' },
        h('button', { class: 'btn sm', type: 'button', on: { click: () => { st.filters.push(['pe', null, null]); drawFilters(); [...filtersBox.querySelectorAll('select')].pop().focus(); } } }, '+ Add filter'),
        h('span', { class: 'small muted' }, 'Or start from:'),
        Object.entries(PRESETS).map(([name, fl]) => h('button', { class: 'btn sm', type: 'button', on: { click: () => { st.filters = fl.map(x => x.slice()); drawFilters(); run(); } } }, name))));
    };
    const colPick = h('details', {}, h('summary', {}, 'Columns'), h('div', { class: 'colpick' }, Object.keys(F).map(k => {
      const c = h('input', { type: 'checkbox', checked: st.cols.includes(k) });
      c.addEventListener('change', () => { st.cols = c.checked ? [...st.cols, k] : st.cols.filter(x => x !== k); run(); });
      return h('label', {}, c, ' ', F[k][0]);
    })));
    let shown = 100;
    const run = () => {
      save({ filters: st.filters, cols: st.cols, sort: st.sort, industry: st.industry, q: st.q });
      const qq = st.q.trim().toUpperCase();
      let rows = d.rows.filter(r => (!st.industry || r.industry === st.industry) && (!qq || (r.ticker || '').toUpperCase().includes(qq) || (r.name || '').toUpperCase().includes(qq))
        && (qq || st.filters.every(([k, mn, mx]) => (mn == null || (r[k] != null && r[k] >= mn)) && (mx == null || (r[k] != null && r[k] <= mx)))));
      rows.sort((a, b) => { for (const [k, dir] of st.sort) { const av = a[k], bv = b[k]; if (av == bv) continue; if (av == null) return 1; if (bv == null) return -1; return (av > bv ? 1 : -1) * dir; } return 0; });
      const near = r => { const t = (r.ticker || '').toUpperCase(); return t === qq ? 0 : t.startsWith(qq) ? 1 : (r.name || '').toUpperCase().startsWith(qq) ? 2 : 3; };
      if (qq) rows.sort((a, b) => near(a) - near(b));  // the stock you typed comes first; the chosen sort breaks ties
      const total = rows.length;
      rows = rows.slice(0, shown);
      const th = k => {
        const s = st.sort.findIndex(([x]) => x === k);
        return h('th', { class: ['t', 'd'].includes(F[k][1]) ? '' : 'n', 'aria-sort': s === 0 ? (st.sort[0][1] > 0 ? 'ascending' : 'descending') : null },
          h('button', { class: 'sortbtn', type: 'button', 'data-k': k, title: 'Click to sort. Shift-click to add a second sort.', on: { click: e => {
            const i = st.sort.findIndex(([x]) => x === k);
            if (e.shiftKey) { if (i >= 0) st.sort[i][1] *= -1; else st.sort.push([k, -1]); }
            else st.sort = [[k, i === 0 ? -st.sort[0][1] : (F[k][1] === 't' ? 1 : -1)]];
            run();
          } } }, F[k][0], s >= 0 ? (st.sort[s][1] > 0 ? ' ▲' : ' ▼') + (st.sort.length > 1 ? s + 1 : '') : ''));
      };
      const note = !qq ? '' : total ? (st.filters.length ? h('p', { class: 'note' }, 'Looking up by name searches every company, so the number filters are paused. Clear the name to use them again.') : '')
        : h('p', { class: 'note' }, `Nothing here matches “${st.q.trim()}”${st.industry ? ' in this industry' : ''}. Funds and most foreign companies aren't in this table. `, h('a', { href: `/stock/${encodeURIComponent(st.q.trim().toUpperCase())}` }, 'Search all SEC-listed stocks ›'));
      filtersBox.classList.toggle('paused', !!qq);
      const oldBox = results.querySelector('.scroll'), left = oldBox ? oldBox.scrollLeft : 0, sortKey = results.contains(document.activeElement) ? document.activeElement.dataset.k : null;
      results.replaceChildren(note, h('p', { class: 'small muted' }, `${total.toLocaleString()} of ${d.rows.length.toLocaleString()} companies match. Fundamentals are for calendar year ${d.year} (the SEC's yearly "frames"); prices are the latest close.`),
        !total && !qq ? h('div', { class: 'empty' }, h('b', {}, 'No company passes all of these filters.'), ' Loosen one, or start from one of the ready-made screens above. ', h('div', {}, h('button', { class: 'btn sm', type: 'button', on: { click: () => { st.filters = []; st.industry = indSel.value = ''; drawFilters(); run(); } } }, 'Clear all filters')))
          : h('div', { class: 'scroll', tabindex: 0, role: 'region', 'aria-label': 'Results, scrolls sideways' }, h('table', { class: 'screen' }, h('thead', {}, h('tr', {}, st.cols.map(th))),
          h('tbody', {}, rows.map(r => h('tr', {}, st.cols.map(k => h('td', { class: ['t', 'd'].includes(F[k][1]) ? '' : 'n' },
            k === 'ticker' ? h('a', { href: `/stock/${encodeURIComponent(r.ticker)}` }, h('b', {}, r.ticker)) : k === 'name' ? h('a', { href: `/stock/${encodeURIComponent(r.ticker)}` }, r.name) : F[k][1] === 's' ? h('span', { class: 'sc' }, rating(r[k]), ' ', fmtv(k, r[k])) : fmtv(k, r[k])))))))),
        total > shown ? h('button', { class: 'btn', type: 'button', on: { click: () => { const at = shown; shown += 200; run(); results.querySelectorAll('tbody tr')[at]?.querySelector('a')?.focus(); } } }, `Show more (${total - shown} left)`) : '');
      const box = results.querySelector('.scroll'); if (box) box.scrollLeft = left;
      if (sortKey) results.querySelector(`[data-k="${sortKey}"]`)?.focus({ preventScroll: true });
    };
    drawFilters();
    out.append(h('div', { class: 'row' }, q, indSel, colPick), filtersBox, results);
    run();
    return out;
  }
})();
