/* Quant tools: correlation matrix, risk/return statistics and a regression for a list of tickers. */
(function () {
  const { h, fmt, api, page, table, tabs, searchBox, scatter } = Tickerman;
  const panel = (title, more, ...kids) => h('section', { class: 'panel' }, h('h2', { class: 'panel-h' }, title, more || ''), ...kids);
  const mine = () => { try { return [...new Set([...JSON.parse(localStorage.getItem('gains.portfolio') || '[]').map(p => p.ticker), ...JSON.parse(localStorage.getItem('gains.watchlist') || '[]')])]; } catch { return []; } };
  const heat = v => {
    if (v == null) return '';
    const a = Math.min(1, Math.abs(v));
    return v >= 0 ? `background:rgba(229,72,77,${(a * 0.55).toFixed(2)})` : `background:rgba(47,127,216,${(a * 0.55).toFixed(2)})`;
  };

  page({
    path: '/quant', nav: 'quant', title: 'Quant tools',
    render(root) {
      const qs = new URLSearchParams(location.search);
      const st = { t: (qs.get('t') || mine().slice(0, 6).join(',') || 'AAPL,MSFT,NVDA,GLD,TLT').split(',').map(s => s.trim().toUpperCase()).filter(Boolean).slice(0, 12), years: qs.get('y') || '3' };
      const chips = h('div', { class: 'row' }), body = h('div');
      const draw = () => {
        history.replaceState(null, '', `/quant?t=${st.t.join(',')}&y=${st.years}`);
        chips.replaceChildren(...st.t.map((t, i) => h('span', { class: 'pill' + (i < 2 ? ' red' : '') }, t, ' ', h('button', { class: 'x', type: 'button', 'aria-label': `Remove ${t}`, on: { click: () => { st.t.splice(i, 1); draw(); } } }, '×'))),
          h('span', { class: 'small muted' }, 'The first two are used for the regression. Click a ticker to move it first.'));
        chips.querySelectorAll('.pill').forEach((el, i) => el.addEventListener('click', ev => { if (ev.target.tagName === 'BUTTON' || !i) return; st.t.unshift(...st.t.splice(i, 1)); draw(); }));
        body.replaceChildren(h('div', { class: 'spin' }, 'Crunching daily returns…'));
        if (st.t.length < 2) { body.replaceChildren(h('p', { class: 'muted' }, 'Add at least two tickers.')); return; }
        api('quant/analysis', { tickers: st.t.join(','), years: st.years }).then(d => {
          const n = d.tickers;
          const corr = h('div', { class: 'scroll', tabindex: 0, role: 'region', 'aria-label': 'Correlation table' }, h('table', { class: 'heat' },
            h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, h('span', { class: 'sr' }, 'Item')), n.map(t => h('th', { class: 'n' }, t)))),
            h('tbody', {}, d.matrix.map((row, i) => h('tr', {}, h('th', {}, n[i]), row.map((v, j) => h('td', { class: 'n', style: i === j ? '' : heat(v), title: `${n[i]} vs ${n[j]}` }, v == null ? '—' : v.toFixed(2))))))));
          const stats = table([{ label: 'Ticker', get: r => h('a', { href: `/stock/${encodeURIComponent(r.ticker)}` }, h('b', {}, r.ticker)) },
            { label: 'Yearly return', n: 1, get: r => h('span', { class: r.cagr >= 0 ? 'good' : 'bad' }, fmt.signed(r.cagr, 1, '%')) },
            { label: 'Volatility', n: 1, get: r => fmt.pct(r.vol, 1) }, { label: 'Sharpe', n: 1, get: r => r.sharpe == null ? '—' : r.sharpe.toFixed(2) },
            { label: 'Worst fall', n: 1, get: r => h('span', { class: 'bad' }, '−' + fmt.pct(r.max_drawdown, 1)) },
            { label: 'Beta vs S&P', n: 1, get: r => r.beta == null ? '—' : r.beta.toFixed(2) }, { label: 'Days', n: 1, get: r => r.days }], d.stats);
          const g = d.regression;
          body.replaceChildren(
            panel('Correlation of daily returns', h('span', { class: 'small muted' }, 'red = move together · blue = move opposite · near 0 = unrelated'), corr,
              h('p', { class: 'small muted' }, 'Low or negative correlation between holdings means they diversify each other.')),
            panel('Risk and return', h('span', { class: 'small muted' }, `since ${fmt.date(d.since)}`), stats),
            g ? panel(`Regression: ${g.y} against ${g.x}`, '', h('div', { class: 'stats' },
              h('div', {}, h('div', { class: 'lbl' }, 'Beta (slope)'), h('b', {}, g.beta.toFixed(2)), h('div', { class: 'small muted' }, `${g.y} moves ${g.beta.toFixed(2)}% for each 1% move in ${g.x}`)),
              h('div', {}, h('div', { class: 'lbl' }, 'R²'), h('b', {}, g.r2 == null ? '—' : g.r2.toFixed(2)), h('div', { class: 'small muted' }, `share of ${g.y}'s daily moves explained by ${g.x}`)),
              h('div', {}, h('div', { class: 'lbl' }, 'Alpha (yearly)'), h('b', { class: g.alpha_yearly >= 0 ? 'good' : 'bad' }, fmt.signed(g.alpha_yearly, 1, '%')), h('div', { class: 'small muted' }, `return not explained by ${g.x}`))),
              scatter(g.points, { label: `${g.y} vs ${g.x} daily returns`, fit: [g.alpha_yearly / 252, g.beta], xlabel: `${g.x} daily return → (up: ${g.y})` })) : '',
            d.errors.length ? h('p', { class: 'small muted' }, 'Not loaded: ' + d.errors.join(' · ')) : '',
            h('p', { class: 'small muted' }, d.note));
        }).catch(e => body.replaceChildren(h('div', { class: 'err' }, e.message)));
      };
      root.append(h('h1', {}, 'Quant tools'), h('p', { class: 'lede' }, 'Correlations, volatility, beta, Sharpe ratio, drawdowns and a regression, worked out from daily prices. Works for stocks, ETFs, crypto (BTC-USD) and more.'),
        h('div', { class: 'row' }, searchBox(it => { if (!st.t.includes(it.ticker) && st.t.length < 12) { st.t.push(it.ticker); draw(); } }, { placeholder: 'Add a ticker (up to 12)' }),
          tabs([{ id: '1', label: '1Y' }, { id: '3', label: '3Y' }, { id: '5', label: '5Y' }, { id: '10', label: '10Y' }], v => { if (v !== st.years) { st.years = v; draw(); } }, st.years)),
        chips, body);
      draw();
    },
  });
})();
