/* Funds & insiders: 13F portfolios of big institutions (with quarter-by-quarter history) and Form 4 insider buying. */
(function () {
  const { h, fmt, api, load, starBtn, lineChart, bars, table, tabs } = Tickerman;

  function changeList(title, rows, f) {
    return h('div', {}, h('h3', {}, title), rows.length ? h('ul', { class: 'list' }, rows.slice(0, 10).map(r => h('li', {}, h('span', {}, r.name), h('span', { class: 'small' }, f(r))))) : h('p', { class: 'muted small' }, 'None'));
  }

  function fundHistory(cik) {
    const hist = h('div');
    const histBtn = h('button', { class: 'btn sm', type: 'button' }, 'Load 2 years of history (downloads 8 filings, slow the first time)');
    hist.append(histBtn);
    histBtn.addEventListener('click', () => { histBtn.remove(); load(hist, 'funds/history', { cik, quarters: '8' }, x => {
      const names = [...new Set(x.points.flatMap(p => p.top.slice(0, 6).map(t => t.name)))].slice(0, 10);
      return h('div', {},
        h('div', { class: 'lbl' }, 'Reported 13F value by quarter'),
        lineChart(x.points.map(p => ({ x: p.period, y: p.total_value })), { format: fmt.usd, label: 'Portfolio value by quarter' }),
        h('div', { class: 'lbl', style: 'margin-top:12px' }, 'Biggest positions over time (% of portfolio)'),
        table([{ label: 'Company', get: n => n }, ...x.points.map(p => ({ label: p.period.slice(0, 7), n: 1, get: n => { const t = p.top.find(t => t.name === n); return t ? fmt.pct(t.pct) : '·'; } }))], names));
    }); });
    return hist;
  }
  Tickerman.fundHistory = fundHistory;   // also used by Smart money > Famous investors

  function fundView(box, fund) {
    box.replaceChildren();
    box.style.cssText = 'min-height:80vh;scroll-margin-top:70px';   // the list above is long: bring the fund into view
    box.scrollIntoView({ block: 'start' });
    load(box, 'funds/holdings', { cik: fund.ciks ? fund.ciks[0] : fund.cik }, d => {
      const hist = fundHistory(d.cik);
      const c = d.changes;
      return h('div', {},
        h('div', { class: 'row' }, h('h2', { style: 'flex:1;border:0;margin:0' }, d.name),
          starBtn({ id: `fund:${d.cik}`, type: 'Fund', title: d.name, url: d.url })),
        h('p', { class: 'small muted' }, `Quarter ending ${fmt.date(d.period)}, filed ${fmt.date(d.filed)}. `, h('a', { href: d.url }, 'Original filing'), '. ', d.note),
        fund.about ? h('p', { class: 'note' }, fund.about) : null,
        h('div', { class: 'grid' },
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'US stocks reported'), h('div', { class: 'big' }, fmt.usd(d.total_value)),
            h('div', { class: 'chg' }, d.prev_total_value ? `${fmt.signed((d.total_value / d.prev_total_value - 1) * 100)}% vs previous quarter` : '')),
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Positions'), h('div', { class: 'big' }, fmt.num(d.positions, 0))),
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Top 10 share of portfolio'), h('div', { class: 'big' }, fmt.pct(d.top10_pct)))),
        h('h2', {}, 'Where the money is parked'),
        h('div', { class: 'cols' },
          bars(d.holdings.slice(0, 20).map(r => ({ label: r.name, value: r.pct, text: fmt.pct(r.pct, 2) }))),
          table([
            { label: 'Company', get: r => h('span', {}, r.name, h('div', { class: 'small muted' }, r.class)) },
            { label: 'Value', n: 1, get: r => fmt.usd(r.value) },
            { label: '%', n: 1, get: r => fmt.pct(r.pct, 2) },
            { label: '', get: r => starBtn({ id: `holding:${d.cik}:${r.cusip}`, type: 'Fund holding', title: `${r.name} in ${d.name}`, url: d.url }) },
          ], d.holdings.slice(0, 60))),
        d.options.length ? h('details', {}, h('summary', {}, `Biggest options positions (${d.options.length}), not counted in the totals above`),
          h('p', { class: 'small muted' }, 'Value is the size of the shares the options cover, not what the fund paid. Puts gain when the stock falls.'),
          table([{ label: 'Company', get: r => r.name }, { label: 'Type', get: r => r.put_call }, { label: 'Value', n: 1, get: r => fmt.usd(r.value) }], d.options)) : null,
        h('h2', {}, `What changed since ${d.prev_period ? fmt.date(d.prev_period) : 'last quarter'}`),
        h('div', { class: 'cols' },
          changeList('New positions', c.new, r => fmt.usd(r.value)),
          changeList('Added 10%+ shares', c.added, r => fmt.signed(r.share_change_pct, 0, '%')),
          changeList('Trimmed 10%+ shares', c.trimmed, r => fmt.signed(r.share_change_pct, 0, '%')),
          changeList('Sold out completely', c.sold_out, r => `was ${fmt.usd(r.value)}`)),
        h('h2', {}, 'History'), hist);
    });
  }

  function insiderFeed(box) {
    load(box, 'sec/insiders', { count: '50' }, d => h('div', {},
      h('p', { class: 'small muted' }, d.note),
      d.trades.length ? table([
        { label: 'Company', get: r => h('span', {}, r.issuer, r.ticker ? h('b', {}, ` ${r.ticker}`) : '') },
        { label: 'Insider', get: r => h('span', {}, r.insider, h('div', { class: 'small muted' }, r.roles.join(', '))) },
        { label: 'Filed', get: r => fmt.date(r.filed) },
        { label: 'Bought', n: 1, get: r => fmt.usd(r.bought) },
        { label: '', get: r => h('span', {}, h('a', { href: r.url }, 'Form 4'), starBtn({ id: `insider:${r.accession}`, type: 'Insider buy', title: `${r.insider} bought ${r.issuer}`, url: r.url, date: r.filed })) },
      ], d.trades.sort((a, b) => b.bought - a.bought)) : h('p', { class: 'muted' }, 'No open-market buys among the newest Form 4 filings. Check back later.')));
  }

  Tickerman.section({
    id: 'funds', title: 'Funds & insiders', order: 20, refreshMinutes: 15,
    render(root) {
      const view = h('div');
      const picker = h('div');
      load(picker, 'funds/list', {}, funds => {
        const groups = [...new Set(funds.map(f => f.kind))];
        return h('div', {}, groups.map(g => h('div', { class: 'row', style: 'margin:6px 0' }, h('span', { class: 'small muted', style: 'width:9em' }, g),
          funds.filter(f => f.kind === g).map(f => h('button', { class: 'btn sm', type: 'button', on: { click: () => fundView(view, f) } }, f.name)))));
      });
      const q = h('input', { type: 'search', placeholder: 'Search a person or firm, e.g. Steve Cohen or Tiger Global', 'aria-label': 'Search fund managers', style: 'flex:1;min-width:12em' });
      const results = h('div');
      const search = h('form', { class: 'row', on: { submit: e => { e.preventDefault(); results.replaceChildren(); load(results, 'funds/search', { q: q.value }, rows => h('div', { class: 'row' }, rows.length ? rows.map(r => h('button', { class: 'btn sm', type: 'button', on: { click: () => fundView(view, { ...r, ciks: [r.cik] }) } }, r.name)) : h('span', { class: 'muted' }, 'No match'))); } } },
        q, h('button', { class: 'btn', type: 'submit' }, 'Search'));
      const ins = h('div');
      root.append(h('h1', {}, 'Funds & insiders'),
        h('p', { class: 'lede' }, 'Pick a big institution to see where its money is parked, what it bought and sold last quarter, and how its top positions moved over two years. Below, company insiders buying their own stock.'),
        picker, search, results, view,
        h('h2', {}, 'Insider buying across the market (latest Form 4s)'), ins);
      insiderFeed(ins);
    },
  });
})();
