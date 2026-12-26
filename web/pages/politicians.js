/* Politicians: searchable list of everyone with reported trades, and a portfolio page per person (laid out like ETF holdings). */
(function () {
  const { h, fmt, api, page, table, tabs, barChart } = Tickerman;
  // a stock link, or the security's name when the report gave no ticker (bonds, private funds, unmatched names)
  const sym = x => x.ticker ? h('a', { href: `/stock/${encodeURIComponent(x.ticker)}`, title: x.asset || '' }, h('b', {}, x.ticker)) : h('span', { class: 'small', title: x.asset || '' }, (x.asset || '?').slice(0, 34));
  const panel = (title, more, ...kids) => h('section', { class: 'panel' }, h('h2', { class: 'panel-h' }, title, more || ''), ...kids);
  const k = v => v == null ? '—' : fmt.usd(v);
  const range = (lo, hi) => lo == null ? '—' : hi && hi !== lo ? `${k(lo)}–${k(hi)}` : k(lo);
  const typeCls = t => t === 'Buy' ? 'good' : String(t).startsWith('Sell') ? 'bad' : '';
  const initials = n => n.split(/\s+/).filter(w => /^[A-Z]/.test(w)).slice(0, 2).map(w => w[0]).join('');
  const badge = p => h('span', { class: 'badge ' + (p.chamber === 'House' ? '' : 'info') }, p.chamber === 'House' ? (p.district || 'House') : (p.role || p.chamber));
  Tickerman.politicianLink = (name, slugId) => h('a', { href: `/politician/${encodeURIComponent(slugId || name.toLowerCase().replace(/^(hon\.?|honorable)\s+/, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''))}` }, name.replace(/^Hon\.?\s+/, ''));

  page({
    path: '/politicians', nav: 'politicians', title: 'Politicians',
    render(root) {
      const qs = new URLSearchParams(location.search);
      const st = { q: qs.get('q') || '', sort: qs.get('sort') || 'recent', chamber: qs.get('chamber') || '' };
      const input = h('input', { type: 'search', class: 'q', placeholder: 'Search a politician (e.g. Pelosi, Trump) or a ticker they traded', 'aria-label': 'Search politicians', value: st.q });
      const body = h('div');
      let timer;
      const draw = () => {
        history.replaceState(null, '', '/politicians?' + new URLSearchParams(Object.entries(st).filter(([, v]) => v)));
        body.replaceChildren(h('div', { class: 'spin' }, 'Loading…'));
        api('politicians/list', st).then(d => {
          body.replaceChildren(
            h('p', { class: 'small muted' }, `${d.count} people · ${d.covers}. Senate reports: `, h('a', { href: d.senate }, 'Senate eFD'), ' (not copied yet).'),
            table([
              { label: 'Politician', get: p => h('span', { class: 'pol' }, h('i', { class: 'av' }, initials(p.name)), h('span', {}, Tickerman.politicianLink(p.name, p.slug), h('div', {}, badge(p)))) },
              { label: 'Last trade', get: p => fmt.date(p.last_trade) },
              { label: 'Trades', n: 1, get: p => p.trades },
              { label: 'Buys / sells', n: 1, get: p => h('span', {}, h('span', { class: 'good' }, p.buys), ' / ', h('span', { class: 'bad' }, p.sells)) },
              { label: 'Volume (range)', n: 1, get: p => range(p.volume_low, p.volume_high) },
              { label: 'Most traded', get: p => h('span', {}, p.top.map(t => h('a', { class: 'pill', href: `/stock/${encodeURIComponent(t)}` }, t))) }], d.people));
        }).catch(e => body.replaceChildren(h('div', { class: 'err' }, e.message)));
      };
      input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => { st.q = input.value.trim(); draw(); }, 250); });
      root.append(h('h1', {}, 'Politicians'), h('p', { class: 'lede' }, 'Everyone with publicly reported stock trades. Click a name for their portfolio.'),
        h('div', { class: 'row' }, h('div', { class: 'search' }, Tickerman.icon('search'), input),
          tabs([{ id: 'recent', label: 'Most recent' }, { id: 'trades', label: 'Most trades' }, { id: 'volume', label: 'Biggest volume' }, { id: 'name', label: 'A–Z' }], v => { if (v !== st.sort) { st.sort = v; draw(); } }, st.sort)),
        body);
      draw();
    },
  });

  page({
    path: '/politician/:id/:tab?', nav: 'politicians', title: p => decodeURIComponent(p.id).replace(/-/g, ' '),
    render(root, prm) {
      root.append(h('div', { class: 'crumbs' }, h('a', { href: '/politicians' }, 'Politicians'), h('span', {}, '›'), h('b', {}, decodeURIComponent(prm.id).replace(/-/g, ' '))));
      const box = h('div', { class: 'spin' }, 'Loading portfolio…');
      root.append(box);
      api('politicians/profile', { slug_id: prm.id }).then(d => {
        const p = d.person;
        const tabBody = h('div');
        const hold = () => tabBody.replaceChildren(
          panel(`Estimated holdings (${d.holdings.length})`, h('span', { class: 'small muted' }, 'from reported trades'),
            d.holdings.length ? h('div', {},
              h('div', { class: 'wbars' }, d.holdings.slice(0, 12).map(b => h('div', { class: 'wb' }, sym(b), h('div', { class: 'bar' }, h('i', { style: `width:${Math.max(1, b.weight).toFixed(1)}%` })), h('span', {}, fmt.pct(b.weight, 1))))),
              table([
                { label: 'Stock', get: b => h('span', {}, sym(b), b.asset_type && b.asset_type !== 'ST' ? h('span', { class: 'small muted' }, ` ${b.asset_type}`) : '') },
                { label: 'Weight', n: 1, get: b => fmt.pct(b.weight, 1) },
                { label: 'Bought (range)', n: 1, get: b => range(b.bought_low, b.bought_high) },
                { label: 'Sold (range)', n: 1, get: b => b.sells ? range(b.sold_low, b.sold_high) : '—' },
                { label: 'Trades', n: 1, get: b => `${b.buys} buy${b.buys === 1 ? '' : 's'}${b.sells ? ` · ${b.sells} sell${b.sells === 1 ? '' : 's'}` : ''}` },
                { label: 'Last', get: b => h('span', {}, h('span', { class: typeCls(b.last_type) }, b.last_type), ' ', h('span', { class: 'small muted' }, fmt.date(b.last))) },
                { label: 'Since 1st buy', n: 1, get: b => b.since_first == null ? '—' : h('span', { class: b.since_first >= 0 ? 'good' : 'bad' }, fmt.signed(b.since_first, 1, '%')) }], d.holdings))
              : h('p', { class: 'muted' }, 'No open positions from the reported trades.'),
            h('p', { class: 'small muted' }, d.note)),
          d.sold.length ? panel(`Sold or reduced (${d.sold.length})`, '', table([
            { label: 'Stock', get: b => sym(b) },
            { label: 'Sold (range)', n: 1, get: b => range(b.sold_low, b.sold_high) }, { label: 'Bought (range)', n: 1, get: b => b.buys ? range(b.bought_low, b.bought_high) : '—' },
            { label: 'Last', get: b => h('span', {}, h('span', { class: typeCls(b.last_type) }, b.last_type), ' ', h('span', { class: 'small muted' }, fmt.date(b.last))) }], d.sold)) : '');
        const trades = () => {
          let kind = 'all';
          const list = h('div');
          const draw = () => list.replaceChildren(table([
            { label: 'Stock', get: t => sym(t) },
            { label: 'Activity', get: t => h('span', { class: 'badge ' + typeCls(t.type) }, t.type) },
            { label: 'Traded', get: t => fmt.date(t.traded) }, { label: 'Published', get: t => fmt.date(t.filed) },
            { label: 'Size', n: 1, get: t => t.amount }, { label: '', get: t => h('a', { href: t.url }, 'Report') }],
            d.trades.filter(t => kind === 'all' || (kind === 'buy' ? t.type === 'Buy' : t.type.startsWith('Sell'))).slice(0, 400)));
          tabBody.replaceChildren(panel(`All trades (${d.trades.length})`, '', tabs([{ id: 'all', label: 'All trades' }, { id: 'buy', label: 'Buys' }, { id: 'sell', label: 'Sells' }], v => { kind = v; draw(); }, 'all'), list));
        };
        const activity = () => tabBody.replaceChildren(panel('Monthly activity', h('span', { class: 'small muted' }, 'middle of reported ranges'),
          barChart(d.months.map(m => ({ x: m.month, y: m.buy })), { label: 'Buys per month', height: 150, color: 'var(--good)' }),
          h('p', { class: 'small muted' }, 'Sells per month'),
          barChart(d.months.map(m => ({ x: m.month, y: -m.sell })), { label: 'Sells per month', height: 150 })),
          panel(`Reports (${d.filings.length})`, '', h('ul', { class: 'list' }, d.filings.map(f => h('li', {}, h('a', { href: f.url }, `Filed ${fmt.date(f.filed)}`), f.readable ? '' : h('span', { class: 'small muted' }, ' · no stock trades read (property, funds, or a scanned page)'))))));
        box.replaceWith(h('div', {},
          h('div', { class: 'pol-head' }, h('i', { class: 'av lg' }, initials(p.name)), h('div', {}, h('h1', {}, p.name), h('div', {}, badge(p), h('span', { class: 'small muted' }, ` · ${p.reports} reports · last trade ${fmt.date(p.last_trade)}`)))),
          h('div', { class: 'stats' },
            h('div', {}, h('div', { class: 'lbl' }, 'Trades reported'), h('b', {}, p.trades)),
            h('div', {}, h('div', { class: 'lbl' }, 'Buys / sells'), h('b', {}, h('span', { class: 'good' }, p.buys), ' / ', h('span', { class: 'bad' }, p.sells))),
            h('div', {}, h('div', { class: 'lbl' }, 'Volume (range)'), h('b', {}, range(p.volume_low, p.volume_high))),
            h('div', {}, h('div', { class: 'lbl' }, 'Last 6 months'), h('b', {}, `${p.recent_trades} trades`))),
          tabs([{ id: 'holdings', label: 'Portfolio' }, { id: 'trades', label: 'Trades' }, { id: 'activity', label: 'Activity' }], id => ({ holdings: hold, trades, activity })[id](), prm.tab || 'holdings'),
          tabBody));
      }).catch(e => box.replaceWith(h('div', { class: 'err' }, e.message)));
    },
  });
})();
