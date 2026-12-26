/* Owners: what big companies and VC firms hold (13F filings, reported private stakes, portfolio pages), who owns a company,
   and new IPO filings matched to their backers. */
(function () {
  const { h, fmt, api, page, table, tabs } = Tickerman;
  const panel = (title, more, ...kids) => h('section', { class: 'panel' }, h('h2', { class: 'panel-h' }, title, more || ''), ...kids);
  const kindBadge = k => h('span', { class: 'badge ' + (k === 'VC' ? 'info' : '') }, k || '');
  const conf = c => h('span', { class: 'small ' + (/^(High|Exact)/.test(c || '') ? 'good' : /^Medium/.test(c || '') ? 'warn' : 'muted') }, c || '');
  const srcLink = s => s.url ? h('a', { href: s.url, target: '_blank', rel: 'noopener' }, s.source || 'Source') : '';
  const invLink = (id, label) => h('a', { href: `/owners/investor/${encodeURIComponent(id)}` }, label || id);
  const ownersHref = name => `/owners/company/${encodeURIComponent(name)}`;
  const holdingLink = r => h('a', { href: r.ticker ? `/stock/${encodeURIComponent(r.ticker)}` : ownersHref(r.name), title: r.ticker || 'No stock page found; shows who owns it' }, r.name);
  const privTable = rows => table([
    { label: 'Company', get: s => h('a', { href: `/owners/company/${encodeURIComponent(s.company)}` }, h('b', {}, s.company)) },
    { label: 'Investor', get: s => invLink(s.investor) },
    { label: 'Stake', get: s => s.stake }, { label: 'Invested', get: s => h('span', { class: 'small' }, s.invested) },
    { label: 'Status', get: s => s.status }, { label: 'As of', get: s => fmt.date(s.as_of) },
    { label: 'Confidence', get: s => conf(s.confidence) }, { label: 'Source', get: srcLink }], rows);

  function overview(body) {
    api('stakes/overview', {}).then(d => {
      const priv = d.investors.flatMap(i => i.private);
      const seen = new Set();
      const uniq = priv.filter(s => { const k = s.investor + s.company; if (seen.has(k)) return false; seen.add(k); return true; });
      body.replaceChildren(
        panel('Reported stakes in private companies', h('span', { class: 'small muted' }, `checked ${fmt.date(d.private_checked)}`),
          h('p', { class: 'small muted' }, d.private_note), privTable(uniq)),
        panel('Big companies and VC firms: listed holdings (13F)', h('span', { class: 'small muted' }, d.built ? `built ${fmt.date(new Date(d.built * 1000).toISOString())}` : 'builds in the nightly job'),
          d.investors.some(i => i.period) ? h('div', { class: 'grid' }, d.investors.filter(i => i.period).map(i => h('div', { class: 'cell' },
            h('div', { class: 'lbl' }, invLink(i.firm, i.name), ' ', kindBadge(i.kind)),
            h('div', { class: 'small muted' }, `${fmt.usd(i.total)} in ${i.positions} stocks · ${fmt.date(i.period)}`),
            h('ol', { class: 'small' }, i.top.map(t => h('li', {}, holdingLink(t), ' ', h('span', { class: 'muted' }, fmt.pct(t.pct, 1)))))))) :
            h('p', { class: 'note' }, 'The 13F holdings appear after the next nightly data run.')),
        panel('VC firms: portfolio companies from their own websites', h('span', { class: 'small muted' }, 'names only, firms don\'t publish amounts'),
          d.vc.length ? table([{ label: 'Firm', get: f => invLink(f.firm) }, { label: 'Companies', n: 1, get: f => f.count },
            { label: 'Public (marked by the firm)', n: 1, get: f => f.public || '—' }, { label: 'Checked', get: f => fmt.date(f.checked) + (f.stale ? ' (page changed, last good list)' : '') },
            { label: 'Source', get: f => h('a', { href: f.url, target: '_blank', rel: 'noopener' }, 'Portfolio page') }], d.vc) :
            h('p', { class: 'note' }, 'Portfolio lists appear after the next nightly data run.'),
          h('p', { class: 'small muted' }, 'Founders Fund and Kleiner Perkins ask automated readers not to copy their pages, so they aren\'t included.')));
    }).catch(e => body.replaceChildren(h('div', { class: 'err' }, e.message)));
  }

  function ipoWatch(body) {
    api('stakes/ipo-watch', {}).then(d => body.replaceChildren(
      h('p', { class: 'small muted' }, d.note),
      d.errors.length ? h('p', { class: 'err' }, d.errors.join('; ')) : '',
      h('h2', {}, `${d.matched} of ${d.filings.length} new IPO filings have a known backer`),
      table([{ label: 'Company', get: r => h('a', { href: `/owners/company/${encodeURIComponent(r.company_clean)}` }, h('b', {}, r.company_clean)) },
        { label: 'Form', get: r => r.form }, { label: 'Filed', get: r => fmt.date(r.filed) },
        { label: 'Known backers', get: r => r.backers.length ? h('span', { class: 'good' }, r.backers.join(', ')) : h('span', { class: 'muted' }, '—') },
        { label: '', get: r => h('a', { href: r.url, target: '_blank', rel: 'noopener' }, 'Filing') }], d.filings)))
      .catch(e => body.replaceChildren(h('div', { class: 'err' }, e.message)));
  }

  function searchBox(body) {
    const input = h('input', { type: 'search', class: 'q', placeholder: 'Who owns… (e.g. Anthropic, SpaceX, Stripe, Rivian)', 'aria-label': 'Company to look up' });
    input.addEventListener('keydown', e => { if (e.key === 'Enter' && input.value.trim()) Tickerman.go(`/owners/company/${encodeURIComponent(input.value.trim())}`); });
    return h('div', { class: 'search' }, Tickerman.icon('search'), input);
  }

  page({
    path: '/owners/:tab?', nav: 'owners', title: 'Who owns what',
    render(root, prm) {
      const body = h('div', { class: 'spin' }, 'Loading…');
      const tab = prm.tab === 'ipos' ? 'ipos' : 'overview';
      root.append(h('h1', {}, 'Who owns what'),
        h('p', { class: 'lede' }, 'What big companies and VC firms hold: listed stocks from 13F filings, reported stakes in private companies, and VC portfolio lists. Every line says where it comes from.'),
        h('div', { class: 'row' }, searchBox(body),
          tabs([{ id: 'overview', label: 'Holdings' }, { id: 'ipos', label: 'IPO watch' }], v => Tickerman.go(v === 'ipos' ? '/owners/ipos' : '/owners'), tab)),
        body);
      (tab === 'ipos' ? ipoWatch : overview)(body);
    },
  });

  page({
    path: '/owners/investor/:id', nav: 'owners', title: p => decodeURIComponent(p.id),
    render(root, prm) {
      const id = decodeURIComponent(prm.id);
      root.append(h('div', { class: 'crumbs' }, h('a', { href: '/owners' }, 'Who owns what'), h('span', {}, '›'), h('b', {}, id)));
      const box = h('div', { class: 'spin' }, 'Loading…');
      root.append(box);
      api('stakes/investor', { id }).then(d => {
        const q = h('input', { type: 'search', class: 'q', placeholder: 'Filter portfolio companies', 'aria-label': 'Filter portfolio' });
        const list = h('div');
        const drawList = () => {
          const f = q.value.trim().toLowerCase();
          const rows = d.portfolio.filter(c => !f || c.name.toLowerCase().includes(f));
          list.replaceChildren(h('div', { class: 'chips' }, rows.map(c => h('a', { class: 'pill' + (c.status === 'Public' ? ' good' : ''), href: c.ticker ? `/stock/${encodeURIComponent(c.ticker)}` : `/owners/company/${encodeURIComponent(c.name)}`, title: c.status || '' }, c.name + (c.ticker ? ` · ${c.ticker}` : '')))));
        };
        q.addEventListener('input', drawList);
        box.replaceWith(h('div', {},
          h('h1', {}, d.firm, ' ', kindBadge(d.kind)),
          d.private.length ? panel('Reported private stakes', '', privTable(d.private)) : '',
          d.holdings.length ? panel(`Listed holdings (13F, ${fmt.date(d.period)})`, h('span', { class: 'small muted' }, `${fmt.usd(d.total)} in ${d.holdings.length} stocks`),
            h('div', { class: 'wbars' }, d.holdings.slice(0, 10).map(r => h('div', { class: 'wb' }, h('b', {}, holdingLink(r)), h('div', { class: 'bar' }, h('i', { style: `width:${Math.max(1, r.pct).toFixed(1)}%` })), h('span', {}, fmt.pct(r.pct, 1))))),
            table([{ label: 'Company', get: holdingLink },
              { label: 'Value', n: 1, get: r => fmt.usd(r.value) }, { label: '% of 13F', n: 1, get: r => fmt.pct(r.pct, 1) },
              { label: 'Last quarter', get: r => h('span', { class: r.action === 'New' || r.action === 'Added' ? 'good' : r.action === 'Reduced' ? 'bad' : 'muted' }, r.action + (r.change_pct != null && r.action !== 'Same' ? ` ${fmt.pct(r.change_pct, 0)}` : '')) },
              { label: '', get: r => h('a', { class: 'small', href: ownersHref(r.name) }, 'Who owns it') }], d.holdings),
            d.sold.length ? h('p', { class: 'small muted' }, 'Sold out last quarter: ' + d.sold.join(', ')) : '') : '',
          d.portfolio.length ? panel(`Portfolio companies (${d.portfolio.length})`, h('a', { class: 'small', href: d.portfolio_url, target: '_blank', rel: 'noopener' }, 'from the firm\'s website'),
            h('div', { class: 'search' }, Tickerman.icon('search'), q), list,
            h('p', { class: 'small muted' }, 'Green = marked public by the firm. Firms list current and past investments; they don\'t publish how much they own.')) : '',
          h('p', { class: 'small muted' }, 'Sources: ', d.sources)));
        drawList();
      }).catch(e => box.replaceWith(h('div', { class: 'err' }, e.message)));
    },
  });

  page({
    path: '/owners/company/:q', nav: 'owners', title: p => 'Who owns ' + decodeURIComponent(p.q),
    render(root, prm) {
      const q = decodeURIComponent(prm.q);
      root.append(h('div', { class: 'crumbs' }, h('a', { href: '/owners' }, 'Who owns what'), h('span', {}, '›'), h('b', {}, q)), h('h1', {}, `Who owns ${q}`));
      const box = h('div', { class: 'spin' }, 'Loading…');
      root.append(box);
      api('stakes/company', { q }).then(d => box.replaceWith(d.holders.length ? table([
        { label: 'Holder', get: r => invLink(r.holder) }, { label: '', get: r => kindBadge(r.kind) },
        { label: 'How we know', get: r => r.how }, { label: 'Details', get: r => h('span', { class: 'small' }, r.detail) },
        { label: 'Value', n: 1, get: r => r.value ? fmt.usd(r.value) : '—' }, { label: 'Confidence', get: r => conf(r.confidence) },
        { label: 'Source', get: r => r.url ? h('a', { href: r.url, target: '_blank', rel: 'noopener' }, r.source || 'Link') : '13F' }], d.holders) :
        h('p', { class: 'note' }, `No tracked company or VC firm shows ${q} in a 13F, a reported stake or its portfolio page.`)))
        .catch(e => box.replaceWith(h('div', { class: 'err' }, e.message)));
    },
  });
})();
