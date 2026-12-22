/* Smart money: Congress trades, famous investors, insider buying across the market. */
(function () {
  const { h, fmt, load, page, table, bars, starBtn } = Tickerman;
  const TABS = [['congress', 'Congress & President'], ['investors', 'Famous investors'], ['insiders', 'Insider buying']];

  function congress(root) {
    load(root, 'politicians/recent', { limit: '40' }, d => {
      const trades = d.filings.flatMap(f => f.trades.map(t => ({ ...t, member: f.member, district: f.district, filed: f.filed, url: f.url })));
      const unread = d.filings.filter(f => !f.readable);
      return h('div', {},
        h('p', { class: 'small muted' }, d.note),
        h('h2', {}, `Newest trades (${trades.length} from ${d.filings.length} House reports)`),
        h('p', {}, h('a', { class: 'btn sm', href: '/politicians' }, 'Browse and search all politicians ›')),
        table([{ label: 'Member', get: r => h('span', {}, Tickerman.politicianLink(r.member), h('div', { class: 'small muted' }, r.district)) },
          { label: 'Stock', get: r => h('a', { href: `/stock/${encodeURIComponent(r.ticker)}` }, h('b', {}, r.ticker)) },
          { label: 'Type', get: r => h('span', { class: r.type === 'Buy' ? 'good' : r.type.startsWith('Sell') ? 'bad' : '' }, r.type) },
          { label: 'Traded', get: r => fmt.date(r.traded) }, { label: 'Published', get: r => fmt.date(r.filed) },
          { label: 'Amount', get: r => r.amount }, { label: '', get: r => h('a', { href: r.url }, 'Report') }], trades),
        unread.length ? h('details', {}, h('summary', {}, `${unread.length} reports could not be read automatically (scanned or unusual layout)`),
          h('ul', { class: 'list' }, unread.map(f => h('li', {}, h('a', { href: f.url }, `${f.member} (${f.district}), filed ${fmt.date(f.filed)}`))))) : null,
        h('h2', {}, 'Senate and the President'),
        h('ul', {}, h('li', {}, h('a', { href: d.senate }, 'Senate trade reports (eFD search)'), ': the Senate site makes you accept its terms first, so Tickerman links to it instead of copying it.'),
          h('li', {}, h('a', { href: d.president }, 'President and senior officials (OGE Form 278-T)'), ': published as PDFs by the Office of Government Ethics. Search for "Trump" and open the periodic transaction reports.')));
    });
  }

  const stockLink = r => r.ticker ? h('a', { href: `/stock/${encodeURIComponent(r.ticker)}`, title: r.ticker }, r.name) : h('span', { title: 'No stock page found' }, r.name);
  const investorHref = i => `/smart/investors/${i.cik}`;

  function investorView(root, cik) {
    load(root, 'smart/investor', { cik }, d => {
      const change = r => h('span', { class: r.action === 'New' || r.action === 'Added' ? 'good' : r.action === 'Reduced' ? 'bad' : 'muted' },
        r.action === 'Added' || r.action === 'Reduced' ? fmt.signed(r.change_pct, 0, '%') : r.action || '—');
      const moves = (title, rows, f) => h('div', {}, h('h3', {}, title), rows.length ? h('ul', { class: 'list' }, rows.map(r => h('li', {}, stockLink(r), h('span', { class: 'small' }, f(r))))) : h('p', { class: 'muted small' }, 'None'));
      const cell = (label, value) => h('div', { class: 'cell' }, h('div', { class: 'lbl' }, label), h('div', { class: 'big' }, value));
      return h('div', {},
        h('div', { class: 'row' }, h('h2', { style: 'flex:1;border:0;margin:0' }, d.name === d.firm ? d.name : `${d.name}: ${d.firm}`),
          starBtn({ id: `fund:${d.cik}`, type: 'Fund', title: `${d.name} (${d.firm})`, url: investorHref(d) })),
        h('p', { class: 'small muted' }, `Holdings as of ${fmt.date(d.period)}. `, h('a', { href: d.url, target: '_blank', rel: 'noopener' }, '13F filings on SEC.gov'), '. ', d.note),
        d.about ? h('p', { class: 'note' }, d.about) : null,
        h('div', { class: 'grid' }, cell('US stocks reported', fmt.usd(d.total)), cell('Holdings', fmt.num(d.positions, 0)), cell('Top 10 share', fmt.pct(d.top10_pct))),
        h('h2', {}, 'Biggest holdings'),
        h('div', { class: 'cols' },
          bars(d.holdings.slice(0, 15).map(r => ({ label: stockLink({ ...r, name: r.ticker || r.name }), value: r.pct, text: fmt.pct(r.pct, 2) }))),
          h('div', {}, table([
            { label: 'Holding', get: r => h('span', {}, stockLink(r), r.ticker ? h('b', {}, ` ${r.ticker}`) : '') },
            { label: '% of portfolio', n: 1, get: r => fmt.pct(r.pct, 2) },
            { label: 'Shares vs last quarter', n: 1, get: change },
            { label: 'Value', n: 1, get: r => fmt.usd(r.value) }], d.holdings),
          d.positions > d.holdings.length ? h('p', { class: 'small muted' }, `Showing the biggest ${d.holdings.length} of ${fmt.num(d.positions, 0)} holdings.`) : null)),
        d.prev_period ? h('div', {}, h('h2', {}, `What changed since ${fmt.date(d.prev_period)}`),
          h('div', { class: 'cols' },
            moves('New positions', d.new, r => fmt.usd(r.value)),
            moves('Added shares', d.added, change),
            moves('Reduced shares', d.reduced, change),
            moves(`Sold out completely${d.sold_count > d.sold.length ? ` (${d.sold.length} of ${fmt.num(d.sold_count, 0)})` : ''}`, d.sold, r => `had ${fmt.num(r.shares, 0)} shares`))) : null,
        h('h2', {}, 'History'), Tickerman.fundHistory(d.cik));
    });
  }

  function investors(root, cik) {
    load(root, 'smart/investors', {}, d => {
      if (!d.ready) return h('div', {}, h('p', { class: 'note' }, `Reading about ${d.list.length} famous investors' 13F filings in the background${d.progress ? ` (${d.progress})` : ''}. Come back in a few minutes.`),
        h('ul', {}, d.list.map(i => h('li', {}, `${i.name} (${i.firm})`))));
      const picks = h('div', { class: 'picks' }, h('a', { class: 'btn sm' + (cik ? '' : ' on'), href: '/smart/investors' }, 'All'),
        d.investors.map(i => h('a', { class: 'btn sm' + (i.cik === cik ? ' on' : ''), href: investorHref(i), title: i.firm, 'aria-current': i.cik === cik ? 'true' : null }, i.name)));
      const out = h('div', {}, h('p', { class: 'small muted' }, `Latest 13F filings of ${d.investors.length} well-known investors. Pick one to see everything they hold. Each stock page shows which of them hold it and what they did last quarter.`), picks);
      if (cik) {
        investorView(out, cik);
        requestAnimationFrame(() => { const on = picks.querySelector('.on'); if (on) picks.scrollLeft = on.offsetLeft - picks.offsetLeft - 12; });
        return out;
      }
      out.append(h('div', { class: 'grid' }, d.investors.map(i => h('div', { class: 'cell pick', on: { click: e => { if (!e.target.closest('a') && !String(getSelection())) Tickerman.go(investorHref(i)); } } },
        h('div', { class: 'lbl' }, h('a', { href: investorHref(i) }, i.name)), h('div', { class: 'small muted' }, `${i.firm} · ${fmt.usd(i.total)} in ${i.positions} stocks · ${fmt.date(i.period)}`),
        h('ol', { class: 'small' }, i.top.slice(0, 6).map(t => h('li', {}, stockLink(t), ' ', h('span', { class: 'muted' }, fmt.pct(t.pct, 1))))),
        h('div', { class: 'small' }, h('a', { href: investorHref(i) }, 'See all holdings ›'))))));
      return out;
    });
  }

  function insiders(root) {
    root.append(h('p', { class: 'small muted' }, 'Open-market buys by company insiders across the market, newest first.'));
    load(root, 'sec/insiders', { count: '60' }, d => table([
      { label: 'Company', get: r => r.ticker ? h('a', { href: `/stock/${encodeURIComponent(r.ticker)}` }, h('b', {}, r.ticker), ' ', r.issuer) : r.issuer },
      { label: 'Insider', get: r => h('span', {}, r.insider, h('div', { class: 'small muted' }, r.roles.join(', '))) },
      { label: 'Filed', get: r => fmt.date(r.filed) }, { label: 'Bought', n: 1, get: r => fmt.usd(r.bought) }, { label: '', get: r => h('a', { href: r.url }, 'Form 4') }], d.trades));
  }

  page({
    path: '/smart/:tab?/:id?', nav: 'smart', title: 'Smart money',
    render(root, p) {
      const tab = TABS.some(([id]) => id === p.tab) ? p.tab : 'congress';
      const body = h('div');
      root.append(h('h1', {}, 'Smart money'),
        h('nav', { class: 'subnav' }, TABS.map(([id, l]) => h('a', { href: `/smart/${id}`, 'aria-current': id === tab ? 'page' : null }, l))), body);
      ({ congress, investors, insiders })[tab](body, p.id);
    },
  });
})();
