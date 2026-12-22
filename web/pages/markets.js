/* Markets: indices, crypto, forex, commodities and futures (Yahoo chart data), and the Treasury yield curve (FRED). */
(function () {
  const { h, fmt, api, page, tabs, table, multiLine, lineChart, spark } = Tickerman;
  const GROUPS = ['Indices', 'Crypto', 'Forex', 'Commodities', 'Futures'];
  const chg = v => h('span', { class: v == null ? 'muted' : v >= 0 ? 'good' : 'bad' }, fmt.signed(v, 2, '%'));
  const price = (v, g) => v == null ? '—' : g === 'Forex' ? fmt.num(v, 4) : fmt.num(v, v >= 1000 ? 0 : 2);
  const panel = (title, more, ...kids) => h('section', { class: 'panel' }, h('h2', { class: 'panel-h' }, title, more || ''), ...kids);

  function chartFor(sym, name, holder) {
    holder.replaceChildren(h('div', { class: 'spin' }, `Loading ${name}…`));
    api('stock/technicals', { ticker: sym, days: '1300' }).then(d => {
      let span = 250;
      const body = h('div');
      const draw = () => {
        const pts = d.points.slice(-span);
        body.replaceChildren(multiLine([
          { name, color: 'var(--ink)', points: pts.map(p => ({ x: p.d, y: p.c })) },
          { name: '50-day', color: 'var(--c2)', width: 1.4, points: pts.map(p => ({ x: p.d, y: p.sma50 })) },
          { name: '200-day', color: 'var(--c3)', width: 1.4, points: pts.map(p => ({ x: p.d, y: p.sma200 })) }], { label: name, height: 280 }));
      };
      holder.replaceChildren(panel(`${name} (${sym})`, h('a', { class: 'more', href: `/stock/${encodeURIComponent(sym)}/technicals` }, 'Full technicals ›'),
        h('div', { class: 'row' }, tabs([{ id: '22', label: '1M' }, { id: '66', label: '3M' }, { id: '250', label: '1Y' }, { id: '1300', label: '5Y' }], v => { span = +v; draw(); }, '250')),
        body, h('div', { class: 'stats' }, d.signals.slice(0, 4).map(s => h('div', {}, h('div', { class: 'lbl' }, s.name), h('b', { class: s.tone }, String(s.value)), h('div', { class: 'small muted' }, s.reading))))));
      holder.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }).catch(e => holder.replaceChildren(h('div', { class: 'err' }, e.message)));
  }

  function overview(root, group) {
    const holder = h('div');
    root.append(h('div', { class: 'spin' }, 'Loading markets…'), holder);
    api('markets/overview', group ? { group } : {}).then(d => {
      const grid = h('div', { class: 'panels wide' });
      for (const g of d.groups) {
        grid.append(panel(g.name, '', table([
          { label: 'Name', get: r => h('a', { href: `/asset/${encodeURIComponent(r.symbol)}` }, h('b', {}, r.name), h('div', { class: 'small muted' }, r.symbol)) },
          { label: 'Price', n: 1, get: r => r.error ? h('span', { class: 'small muted', title: r.error }, 'n/a') : price(r.price, g.name) },
          { label: 'Day', n: 1, get: r => chg(r.d1) }, { label: '1M', n: 1, get: r => chg(r.m1) }, { label: 'YTD', n: 1, get: r => chg(r.ytd) }, { label: '1Y', n: 1, get: r => chg(r.y1) },
          { label: '3 months', get: r => r.spark ? spark(r.spark, { label: `${r.name} last 3 months` }) : '' }], g.rows)));
      }
      root.firstElementChild.replaceWith(h('div', {}, h('p', { class: 'small muted' }, d.note + ' Click a name for its chart and indicators.'), grid));
    }).catch(e => root.firstElementChild.replaceWith(h('div', { class: 'err' }, e.message)));
  }

  function curve(root) {
    root.append(h('div', { class: 'spin' }, 'Loading Treasury yields…'));
    api('markets/yield-curve').then(d => {
      if (d.error) { root.firstElementChild.replaceWith(h('div', { class: 'err' }, d.error)); return; }
      const order = d.curves.Today.map(p => p.maturity);
      const colors = { Today: 'var(--c2)', '1 month ago': 'var(--c3)', '1 year ago': 'var(--mute)' };
      const today = Object.fromEntries(d.curves.Today.map(p => [p.maturity, p.yield]));
      root.firstElementChild.replaceWith(h('div', {},
        h('div', { class: 'stats' },
          h('div', {}, h('div', { class: 'lbl' }, '10-year yield'), h('b', {}, fmt.pct(today['10Y'], 2))),
          h('div', {}, h('div', { class: 'lbl' }, '2-year yield'), h('b', {}, fmt.pct(today['2Y'], 2))),
          h('div', {}, h('div', { class: 'lbl' }, '3-month yield'), h('b', {}, fmt.pct(today['3M'], 2))),
          h('div', {}, h('div', { class: 'lbl' }, '10y − 2y spread'), h('b', { class: d.inverted ? 'bad' : 'good' }, fmt.signed(d.spread_now, 2, ' pts')), h('div', { class: 'small ' + (d.inverted ? 'bad' : 'muted') }, d.inverted ? 'Inverted' : 'Normal (upward)'))),
        panel('US Treasury yield curve', h('span', { class: 'small muted' }, `as of ${fmt.date(d.as_of)}`),
          multiLine(Object.entries(d.curves).map(([k, pts]) => ({ name: k, color: colors[k], width: k === 'Today' ? 2.5 : 1.5, dash: k === '1 year ago' ? '4 3' : '', points: pts.map(p => ({ x: p.maturity, y: p.yield })) })),
            { order, label: 'Yield curve', height: 280, format: v => fmt.num(v, 2) + '%', dots: true }),
          h('div', { class: 'legend small' }, Object.entries(colors).map(([k, c]) => h('span', {}, h('i', { style: `background:${c}` }), k))),
          table([{ label: 'Maturity', get: r => r.maturity }, ...Object.keys(d.curves).map(k => ({ label: k, n: 1, get: r => fmt.pct(d.curves[k].find(p => p.maturity === r.maturity)?.yield, 2) }))], d.curves.Today)),
        panel('10-year minus 2-year spread', h('span', { class: 'small muted' }, d.spread.length ? `since ${fmt.date(d.spread[0].date)} · below 0 = inverted` : ''), lineChart(d.spread.map(p => ({ x: p.date, y: p.value })), { zero: true, label: '10y-2y spread', format: v => fmt.num(v, 2) })),
        h('p', { class: 'small muted' }, d.note)));
    }).catch(e => root.firstElementChild.replaceWith(h('div', { class: 'err' }, e.message)));
  }

  page({
    path: '/markets/:tab?', nav: 'markets', title: 'Markets',
    render(root, p) {
      const body = h('div');
      const T = [{ id: 'overview', label: 'Overview' }, { id: 'crypto', label: 'Crypto' }, { id: 'curve', label: 'Bonds & yield curve' }];
      root.append(h('h1', {}, 'Markets'), h('p', { class: 'lede' }, 'Indices, crypto, currencies, commodities, futures and bonds in one place.'),
        tabs(T, id => {
          body.replaceChildren();
          history.replaceState(null, '', id === 'overview' ? '/markets' : '/markets/' + id);
          if (id === 'curve') curve(body); else if (id === 'crypto') overview(body, 'Crypto'); else overview(body);
        }, T.some(t => t.id === p.tab) ? p.tab : 'overview'), body);
    },
  });

  // One non-stock asset (crypto, forex, commodity, index): chart, moving averages and indicator signals.
  page({
    path: '/asset/:sym', nav: 'markets', title: p => decodeURIComponent(p.sym),
    render(root, p) {
      const sym = decodeURIComponent(p.sym).toUpperCase();
      const name = (Tickerman.ASSET_NAMES || {})[sym] || sym;
      const holder = h('div');
      root.append(h('div', { class: 'crumbs' }, h('a', { href: '/markets' }, 'Markets'), h('span', {}, '›'), h('b', {}, name)), h('h1', {}, name, ' ', h('span', { class: 'red' }, sym)), holder);
      chartFor(sym, name, holder);
    },
  });
})();