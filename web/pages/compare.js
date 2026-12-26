/* Compare up to 5 stocks on any line item or ratio: raw, year-on-year % or quarter-on-quarter %. */
(function () {
  const { h, fmt, api, page, multiLine, searchBox, tabs, table } = Tickerman;
  const COLORS = ['var(--c2)', 'var(--c3)', 'var(--c4)', 'var(--c5)', 'var(--c1)'];
  const ITEMS = [['revenue', 'Revenue'], ['gross_profit', 'Gross profit'], ['operating_income', 'Operating income'], ['net_income', 'Net income'],
    ['ebitda', 'EBITDA'], ['operating_cash_flow', 'Operating cash flow'], ['free_cash_flow', 'Free cash flow'], ['eps_diluted', 'EPS (diluted)'],
    ['rnd', 'R&D'], ['sbc', 'Stock-based compensation'], ['cash', 'Cash'], ['total_debt', 'Total debt'], ['equity', 'Equity'], ['shares_diluted', 'Diluted shares'],
    ['dividends_paid', 'Dividends paid'], ['buybacks', 'Buybacks']];
  const RATIOS = [['gross_margin', 'Gross margin', '%'], ['operating_margin', 'Operating margin', '%'], ['net_margin', 'Net margin', '%'], ['fcf_margin', 'FCF margin', '%'],
    ['roe', 'ROE', '%'], ['roic', 'ROIC', '%'], ['roa', 'ROA', '%'], ['revenue_growth', 'Revenue growth', '%'], ['eps_growth', 'EPS growth', '%'],
    ['current_ratio', 'Current ratio', 'x'], ['debt_to_equity', 'Debt / equity', 'x'], ['interest_coverage', 'Interest coverage', 'x'],
    ['sbc_to_revenue', 'Stock pay / revenue', '%'], ['rnd_to_revenue', 'R&D / revenue', '%'], ['payout_ratio', 'Payout ratio', '%'], ['fcf_per_share', 'FCF per share', '$']];
  const cache = {};
  const fin = t => cache[t] || (cache[t] = api('stock/financials', { ticker: t }).catch(e => { delete cache[t]; throw e; }));

  page({
    path: '/compare', title: 'Compare',
    render(root) {
      const qs = new URLSearchParams(location.search);
      const st = { t: (qs.get('t') || '').split(',').map(s => s.trim().toUpperCase()).filter(Boolean).slice(0, 5), metric: qs.get('m') || 'revenue', period: qs.get('p') || 'ttm', mode: qs.get('mode') || 'raw', from: qs.get('from') || '', to: qs.get('to') || '' };
      const chips = h('div', { class: 'row' }), body = h('div');
      const sync = () => history.replaceState(null, '', `/compare?${new URLSearchParams({ t: st.t.join(','), m: st.metric, p: st.period, mode: st.mode, ...(st.from ? { from: st.from } : {}), ...(st.to ? { to: st.to } : {}) })}`);
      const add = it => { if (!st.t.includes(it.ticker) && st.t.length < 5) { st.t.push(it.ticker); draw(); } };
      const metricSel = h('select', { 'aria-label': 'Metric' }, h('optgroup', { label: 'Line items' }, ITEMS.map(([k, l]) => h('option', { value: k, selected: k === st.metric }, l))),
        h('optgroup', { label: 'Ratios' }, RATIOS.map(([k, l]) => h('option', { value: 'r:' + k, selected: 'r:' + k === st.metric }, l))));
      metricSel.addEventListener('change', () => { st.metric = metricSel.value; draw(); });
      root.append(h('h1', {}, 'Compare'), h('p', { class: 'lede' }, 'Up to five stocks side by side on any line item or ratio.'),
        h('div', { class: 'row' }, searchBox(add, { placeholder: 'Add a stock (up to 5)' }), metricSel),
        h('div', { class: 'row' },
          tabs([{ id: 'quarterly', label: 'Quarterly' }, { id: 'annual', label: 'Annual' }, { id: 'ttm', label: 'TTM' }], v => { st.period = v; draw(); }, st.period),
          tabs([{ id: 'raw', label: 'Values' }, { id: 'yoy', label: 'YoY %' }, { id: 'qoq', label: 'QoQ %' }], v => { st.mode = v; draw(); }, st.mode)),
        chips, body);
      let drawing = 0;
      async function draw() {
        sync();
        chips.replaceChildren(...st.t.map((t, i) => h('span', { class: 'chip', style: `border-color:${COLORS[i]}` }, h('a', { href: `/stock/${t}` }, t),
          h('button', { type: 'button', 'aria-label': `Remove ${t}`, on: { click: () => { st.t.splice(i, 1); draw(); } } }, '✕'))));
        if (!st.t.length) { body.replaceChildren(h('div', { class: 'empty' }, 'Add a stock to start, for example LLY and NVO.')); return; }
        const n = ++drawing;
        body.replaceChildren(h('div', { class: 'spin' }, 'Loading financials…'));
        const data = await Promise.all(st.t.map(t => fin(t).catch(e => ({ error: e.message, ticker: t }))));
        if (n !== drawing) return;
        const isRatio = st.metric.startsWith('r:'), key = st.metric.replace('r:', '');
        const unit = isRatio ? (RATIOS.find(r => r[0] === key) || [])[2] : key === 'eps_diluted' ? '$' : key === 'shares_diluted' ? 'n' : 'usd';
        const series = data.map((f, i) => {
          if (f.error) return { name: st.t[i], color: COLORS[i], points: [], error: f.error };
          const rows = st.period === 'annual' ? f.annual : st.period === 'quarterly' ? f.quarterly : f.ttm;
          const val = r => isRatio ? (r.ratios || {})[key] : r[key];
          const lag = st.mode === 'yoy' ? (st.period === 'annual' ? 1 : 4) : 1;
          const pts = rows.map((r, j) => {
            let y = val(r);
            if (st.mode !== 'raw') { const p = rows[j - lag]; const pv = p ? val(p) : null; y = y != null && pv ? (y / Math.abs(pv) - Math.sign(pv)) * 100 : null; }
            return { x: r.end.slice(0, 7), y };
          });
          return { name: st.t[i], color: COLORS[i], points: pts };
        });
        const xs = [...new Set(series.flatMap(s => s.points.map(p => p.x)))].sort();
        if (!st.from || !xs.includes(st.from)) st.from = xs[Math.max(0, xs.length - 40)] || '';
        if (!st.to || !xs.includes(st.to)) st.to = xs[xs.length - 1] || '';
        const range = s => ({ ...s, points: s.points.filter(p => p.x >= st.from && p.x <= st.to) });
        const shown = series.map(range);
        const f = st.mode !== 'raw' || unit === '%' ? v => fmt.pct(v, 1) : unit === 'x' ? v => fmt.num(v, 2) + '×' : unit === '$' ? v => '$' + fmt.num(v, 2) : unit === 'n' ? v => fmt.num(v / 1e6, 0) + 'M' : fmt.usd;
        const fromSel = h('select', { 'aria-label': 'From' }, xs.map(x => h('option', { value: x, selected: x === st.from }, x)));
        const toSel = h('select', { 'aria-label': 'To' }, xs.map(x => h('option', { value: x, selected: x === st.to }, x)));
        fromSel.addEventListener('change', () => { st.from = fromSel.value; draw(); });
        toSel.addEventListener('change', () => { st.to = toSel.value; draw(); });
        const stats = shown.map(s => {
          const v = s.points.filter(p => p.y != null).map(p => p.y);
          if (!v.length) return { name: s.name, error: s.error };
          const first = v[0], last = v[v.length - 1], sorted = v.slice().sort((a, b) => a - b);
          const yrs = s.points.length > 1 ? (new Date(s.points[s.points.length - 1].x) - new Date(s.points[0].x)) / 3.156e10 : 0;
          return { name: s.name, latest: last, cagr: st.mode === 'raw' && first > 0 && last > 0 && yrs > 0.9 ? ((last / first) ** (1 / yrs) - 1) * 100 : null,
            change: st.mode === 'raw' && first ? (last / Math.abs(first) - Math.sign(first)) * 100 : null, avg: v.reduce((a, b) => a + b, 0) / v.length,
            median: sorted[Math.floor(sorted.length / 2)], high: sorted[sorted.length - 1], low: sorted[0] };
        });
        body.replaceChildren(h('div', { class: 'row small' }, 'From ', fromSel, ' to ', toSel),
          multiLine(shown, { format: f, label: 'Comparison chart', zero: st.mode !== 'raw' }),
          h('div', { class: 'legend' }, shown.map(s => h('span', {}, h('b', { style: `color:${s.color}` }, '■ '), s.name))),
          table([{ label: 'Stock', get: r => r.name }, { label: 'Latest', n: 1, get: r => r.error ? r.error : f(r.latest) }, { label: 'CAGR', n: 1, get: r => fmt.pct(r.cagr, 1) },
            { label: 'Total change', n: 1, get: r => fmt.signed(r.change, 0, '%') }, { label: 'Average', n: 1, get: r => r.avg == null ? '—' : f(r.avg) },
            { label: 'Median', n: 1, get: r => r.median == null ? '—' : f(r.median) }, { label: 'High', n: 1, get: r => r.high == null ? '—' : f(r.high) }, { label: 'Low', n: 1, get: r => r.low == null ? '—' : f(r.low) }], stats));
      }
      draw();
    },
  });
})();
