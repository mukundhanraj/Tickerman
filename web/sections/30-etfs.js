/* ETFs: holdings and % of fund for major ETFs (SEC N-PORT), country split, and change since the previous report. */
(function () {
  const { h, fmt, load, starBtn, bars, table } = Tickerman;

  function etfView(box, ticker) {
    box.replaceChildren();
    load(box, 'etfs/holdings', { ticker }, d => {
      const prev = new Map(d.changes.map(c => [c.name, c.prev_pct]));
      return h('div', {},
        h('div', { class: 'row' }, h('h2', { style: 'flex:1;border:0;margin:0' }, `${d.ticker}: ${d.name}`),
          starBtn({ id: `etf:${d.ticker}`, type: 'ETF', title: `${d.ticker} ${d.name}`, url: d.url })),
        h('p', { class: 'small muted' }, `Holdings as of ${fmt.date(d.period)}. `, h('a', { href: d.url }, 'Original N-PORT filing'), '. ', d.note),
        h('div', { class: 'grid' },
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Fund size'), h('div', { class: 'big' }, fmt.usd(d.net_assets))),
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Holdings'), h('div', { class: 'big' }, fmt.num(d.count, 0))),
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Top 10 share'), h('div', { class: 'big' }, fmt.pct(d.top10_pct)))),
        h('h2', {}, 'Biggest holdings'),
        h('div', { class: 'cols' },
          bars(d.holdings.slice(0, 15).map(r => ({ label: r.ticker || r.name, value: r.pct, text: fmt.pct(r.pct, 2) }))),
          table([
            { label: 'Holding', get: r => h('span', {}, r.name, r.ticker ? h('b', {}, ` ${r.ticker}`) : '') },
            { label: '% of fund', n: 1, get: r => fmt.pct(r.pct, 2) },
            { label: 'Change', n: 1, get: r => { const p = prev.get(r.name); return p == null ? (d.prev_period ? 'new' : '—') : fmt.signed(r.pct - p, 2, ' pts'); } },
            { label: 'Value', n: 1, get: r => fmt.usd(r.value) },
          ], d.holdings)),
        h('h2', {}, 'By country'),
        bars(d.countries.map(c => ({ label: c.country, value: c.pct }))),
        d.prev_period ? h('p', { class: 'small muted' }, `"Change" compares with the report for ${fmt.date(d.prev_period)}.`) : null);
    });
  }

  Tickerman.section({
    id: 'etfs', title: 'ETFs', order: 30,
    render(root) {
      const view = h('div');
      const picker = h('div');
      load(picker, 'etfs/list', {}, list => {
        const groups = [...new Set(list.map(e => e.group))];
        return h('div', {}, groups.map(g => h('div', { class: 'row', style: 'margin:6px 0' }, h('span', { class: 'small muted', style: 'width:11em' }, g),
          list.filter(e => e.group === g).map(e => h('button', { class: 'btn sm', type: 'button', title: e.name, on: { click: () => etfView(view, e.ticker) } }, e.ticker)))));
      });
      const q = h('input', { type: 'search', placeholder: 'Any ETF or mutual fund ticker', 'aria-label': 'Fund ticker', style: 'flex:1;min-width:10em' });
      root.append(h('h1', {}, 'ETFs'),
        h('p', { class: 'lede' }, 'What each fund actually owns and how much of the fund each holding is. Pick a preset or type any ticker.'),
        picker,
        h('form', { class: 'row', on: { submit: e => { e.preventDefault(); if (q.value.trim()) etfView(view, q.value.trim().toUpperCase()); } } }, q, h('button', { class: 'btn red', type: 'submit' }, 'Show holdings')),
        view);
    },
  });
})();
