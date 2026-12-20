/* Smart money: Congress trades, famous investors, insider buying across the market. */
(function () {
  const { h, fmt, api, load, page, table } = Tickerman;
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

  function investors(root) {
    load(root, 'smart/investors', {}, d => {
      if (!d.ready) return h('div', {}, h('p', { class: 'note' }, `Reading about ${d.list.length} famous investors' 13F filings in the background${d.progress ? ` (${d.progress})` : ''}. Come back in a few minutes.`),
        h('ul', {}, d.list.map(i => h('li', {}, `${i.name} (${i.firm})`))));
      return h('div', {}, h('p', { class: 'small muted' }, `Latest 13F filings of ${d.investors.length} well-known investors. Each stock page shows which of them hold it and what they did last quarter.`),
        h('div', { class: 'grid' }, d.investors.map(i => h('div', { class: 'cell' },
          h('div', { class: 'lbl' }, i.name), h('div', { class: 'small muted' }, `${i.firm} · ${fmt.usd(i.total)} in ${i.positions} stocks · ${fmt.date(i.period)}`),
          h('ol', { class: 'small' }, i.top.slice(0, 6).map(t => h('li', {}, `${t.name} `, h('span', { class: 'muted' }, fmt.pct(t.pct, 1))))),
          h('a', { class: 'small', href: `/funds` }, 'Full 13F in Funds & insiders')))));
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
    path: '/smart/:tab?', nav: 'smart', title: 'Smart money',
    render(root, p) {
      const tab = TABS.some(([id]) => id === p.tab) ? p.tab : 'congress';
      const body = h('div');
      root.append(h('h1', {}, 'Smart money'),
        h('nav', { class: 'subnav' }, TABS.map(([id, l]) => h('a', { href: `/smart/${id}`, 'aria-current': id === tab ? 'page' : null }, l))), body);
      ({ congress, investors, insiders })[tab](body);
    },
  });
})();
