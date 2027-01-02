/* Where the money is moving: 20 government-funded technologies, with live US award trends and upcoming grants. */
(function () {
  const { h, fmt, load, starBtn, lineChart, table, tabs } = Tickerman;

  function liveMoney(box, t) {
    const trend = h('div'), awards = h('div'), grants = h('div');
    box.append(h('div', { class: 'cols' },
      h('div', {}, h('h3', {}, 'US federal dollars per year (contracts + grants)'), trend),
      h('div', {}, h('h3', {}, 'Coming up: announced and open federal funding'), grants)),
      h('h3', { style: 'margin-top:16px' }, 'Largest awards in the last 12 months'), awards);
    load(trend, 'money/us-spending-trend', { tech: t.id }, d => h('div', {},
      lineChart(d.points.map(p => ({ x: `FY${p.year}`, y: p.amount })), { format: fmt.usd, label: `${t.name} federal spending by year` }),
      h('p', { class: 'small muted' }, d.note, ' The latest year is still in progress.')));
    load(grants, 'money/upcoming-grants', { tech: t.id }, d => d.opportunities.length ? h('div', {},
      h('ul', { class: 'list' }, d.opportunities.slice(0, 8).map(o => h('li', {},
        h('div', {}, h('a', { class: 't', href: o.url }, o.title), h('div', { class: 'small muted' }, `${o.agency || ''} · ${o.status}${o.closes ? ` · closes ${o.closes}` : ''}`)),
        starBtn({ id: `grant:${o.number}`, type: 'Funding opportunity', title: o.title, url: o.url })))),
      h('p', { class: 'small muted' }, d.note)) : h('p', { class: 'muted' }, 'No open or forecasted opportunities match right now.'));
    load(awards, 'money/us-top-awards', { tech: t.id }, d => table([
      { label: 'Recipient', get: r => h('a', { href: r.url }, r.recipient || '—') },
      { label: 'Agency', get: r => r.agency },
      { label: 'Type', get: r => r.kind },
      { label: 'Amount', n: 1, get: r => fmt.usd(r.amount) },
      { label: 'What for', get: r => h('span', { class: 'small' }, r.description) },
    ], d.awards.slice(0, 12)));
  }

  function card(t) {
    const live = h('div');
    const btn = h('button', { class: 'btn sm', type: 'button' }, 'Show live US money flow');
    btn.addEventListener('click', () => { btn.remove(); liveMoney(live, t); });
    const line = (k, v) => v ? h('p', { style: 'margin:6px 0' }, h('b', {}, k + ' '), v) : null;
    return h('article', { class: 'card', id: `tech-${t.id}` },
      h('div', { class: 'row', style: 'justify-content:space-between' },
        h('h2', { style: 'font-size:1.35rem;margin:0' }, t.name, t.emerging ? h('span', { class: 'pill red', style: 'margin-left:10px;vertical-align:3px' }, 'Emerging') : null),
        starBtn({ id: `tech:${t.id}`, type: 'Technology', title: t.name, url: '/money' })),
      h('p', { class: 'muted', style: 'margin:4px 0 10px' }, t.what),
      line('United States:', t.us), line('India:', t.india), line('China:', t.china), line('Europe (EU):', t.eu), line('Elsewhere:', t.others), line('What to watch:', t.watch),
      h('p', { class: 'small muted' }, 'Sources: ', t.sources.map((s, i) => [i ? ' · ' : '', h('a', { href: s.url }, s.name)])),
      btn, live);
  }

  Tickerman.section({
    id: 'money', title: 'Where money is moving', order: 50,
    render(root) {
      const list = h('div');
      root.append(h('h1', {}, 'Where the money is moving'));
      load(root, 'money/technologies', {}, d => {
        const draw = id => { list.replaceChildren(...d.items.filter(t => id === 'all' || t.emerging).map(card)); };
        const em = d.items.filter(t => t.emerging).length;
        return h('div', {},
          h('p', { class: 'lede' }, d.about),
          h('p', { class: 'small muted' }, `Research checked ${fmt.date(d.as_of)}. ${em} of ${d.items.length} are marked emerging: early money, but named in budgets or strategies.`),
          tabs([{ id: 'all', label: `All ${d.items.length}` }, { id: 'emerging', label: `Emerging only (${em})` }], draw),
          list);
      });
    },
  });
})();
