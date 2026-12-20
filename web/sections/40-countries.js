/* Countries: economic health (headline, IMF outlook with forecasts, FRED for the US, World Bank history),
   government decisions, and where consumers spend (US retail categories, India UPI merchant categories). */
(function () {
  const { h, fmt, api, load, starBtn, lineChart, bars, table, tabs } = Tickerman;
  const ISO = { USA: 'United States', IND: 'India' };

  const val = (v, unit) => v == null ? '—' : unit === '$' ? fmt.usd(v) : unit === '%' ? fmt.pct(v) : unit === 'k' ? `${fmt.num(v, 0)}k` : fmt.num(v, 2);

  function headlines(box, iso) {
    load(box, 'country/headlines', { country: iso }, d => !d.items ? null : h('div', {},
      h('div', { class: 'grid' }, d.items.map(i => h('div', { class: 'cell' },
        h('div', { class: 'lbl' }, i.label), h('div', { class: `big ${i.status}${String(i.value).length > 7 ? ' long' : ''}` }, i.value),
        h('div', { class: 'chg' }, i.change, ' ', h('a', { href: i.url }, 'source'))))),
      h('div', { class: 'legend' }, h('span', { class: 'good' }, '● Healthy'), h('span', { class: 'watch' }, '● Worth watching'), h('span', { class: 'bad' }, '● Warning sign')),
      h('p', { class: 'note' }, h('b', {}, 'Read: '), d.read),
      h('p', { class: 'small muted' }, `Headline figures checked by hand on ${fmt.date(d.as_of)}. Update them in data/headlines.json; everything below is pulled live.`)));
  }

  function imf(box, iso) {
    load(box, 'imf/outlook', { country: iso }, d => h('div', {},
      h('p', {}, 'IMF verdict from its own numbers: ', h('b', { class: d.verdict === 'Healthy' ? 'good' : d.verdict === 'Mixed' ? 'watch' : 'bad' }, d.verdict),
        ` (${d.good} healthy signs, ${d.bad} warning signs). `, h('span', { class: 'small muted' }, d.note)),
      h('div', { class: 'grid' }, d.indicators.filter(i => i.points && i.points.length).map(i => h('div', { class: 'cell' },
        h('div', { class: 'lbl' }, i.label),
        h('div', { class: `big ${i.status}` }, val(i.latest?.value, i.unit)),
        h('div', { class: 'chg' }, `${i.latest?.year ?? ''}`, i.next ? ` · ${i.next.year} forecast ${val(i.next.value, i.unit)}` : '', i.five_year ? ` · ${i.five_year.year}: ${val(i.five_year.value, i.unit)}` : ''),
        lineChart(i.points.map(p => ({ x: String(p.year), y: p.value, f: p.forecast })), { small: true, format: v => val(v, i.unit), label: i.label }))))));
  }

  function usFred(box) {
    load(box, 'country/us', { years: '10' }, d => {
      const groups = [...new Set(d.indicators.map(i => i.group))];
      return h('div', {}, groups.map(g => h('div', {}, h('h3', { style: 'margin-top:18px' }, g),
        h('div', { class: 'grid' }, d.indicators.filter(i => i.group === g && !i.error).map(i => h('div', { class: 'cell' },
          h('div', { class: 'row', style: 'justify-content:space-between' }, h('span', { class: 'lbl' }, i.label),
            starBtn({ id: `fred:${i.id}`, type: 'Indicator', title: `US ${i.label}`, url: `https://fred.stlouisfed.org/series/${i.id}` })),
          h('div', { class: `big ${i.status}` }, val(i.value, i.unit)),
          h('div', { class: 'chg' }, `${fmt.date(i.date)} · year ago ${val(i.year_ago, i.unit)}`),
          i.help ? h('div', { class: 'small muted' }, i.help) : null,
          lineChart(i.history.map(p => ({ x: p.date, y: p.value })), { small: true, format: v => val(v, i.unit), label: i.label })))))),
        h('p', { class: 'small muted' }, 'Ten years shown; FRED has decades more. Source: FRED, Federal Reserve Bank of St. Louis.'));
    });
  }

  function worldBank(box, iso) {
    load(box, 'worldbank/indicators', { country: iso }, d => h('div', { class: 'grid' },
      d.indicators.filter(i => i.points.length).map(i => h('div', { class: 'cell' },
        h('div', { class: 'lbl' }, i.label), h('div', { class: `big ${i.status}` }, val(i.value, i.unit)),
        h('div', { class: 'chg' }, `${i.date} · since ${i.points[0].date}`),
        lineChart(i.points.map(p => ({ x: p.date, y: p.value })), { small: true, format: v => val(v, i.unit), label: i.label })))));
  }

  function docList(items) {
    return h('ul', { class: 'list' }, items.map(d => h('li', {},
      h('div', {}, h('a', { class: 't', href: d.url }, d.title),
        h('div', { class: 'small muted' }, [fmt.date(d.date), d.type, (d.agencies || []).join(', ')].filter(Boolean).join(' · ')),
        d.summary ? h('div', { class: 'small' }, d.summary.slice(0, 320)) : null),
      starBtn({ id: `doc:${d.url}`, type: 'Government decision', title: d.title, url: d.url, date: d.date }))));
  }

  function decisions(box, iso) {
    if (iso === 'USA') {
      const fr = h('div');
      const term = h('input', { type: 'search', placeholder: 'Filter by topic, e.g. semiconductor', 'aria-label': 'Topic', style: 'flex:1;min-width:10em' });
      let kind = 'executive';
      const show = () => { fr.replaceChildren(); load(fr, 'gov/us-decisions', { kind, term: term.value.trim() }, d => docList(d.documents)); };
      box.append(tabs([{ id: 'executive', label: 'Executive orders & proclamations' }, { id: 'rules', label: 'Major final rules' }, { id: 'proposed', label: 'Major proposed rules' }], id => { kind = id; show(); }),
        h('form', { class: 'row', on: { submit: e => { e.preventDefault(); show(); } } }, term, h('button', { class: 'btn', type: 'submit' }, 'Filter')), fr);
    }
    const feeds = h('div');
    load(feeds, 'gov/feeds', { country: iso }, list => list.length ? h('div', { class: 'cols' }, list.map(f => h('div', {},
      h('h3', { style: 'margin-top:16px' }, f.name),
      f.error ? h('p', { class: 'small' }, h('span', { class: 'err' }, `Not available here: ${f.error}. `), f.page ? h('a', { href: f.page }, 'Read the latest releases on the site') : null) : docList(f.items.slice(0, 10))))) : (iso === 'USA' ? null : h('p', { class: 'muted' }, 'No news feed set up for this country yet. Add one in data/feeds.json.')));
    box.append(feeds);
  }

  function consumer(box, iso) {
    if (iso === 'USA') {
      load(box, 'consumer/us', {}, d => h('div', {},
        h('div', { class: 'cols' },
          h('div', {}, h('h3', {}, 'Share of monthly retail spending'),
            bars(d.categories.filter(c => c.share).map(c => ({ label: c.label, value: c.share })))),
          h('div', {}, h('h3', {}, 'Growth vs a year ago'),
            bars(d.categories.filter(c => c.yoy != null).sort((a, b) => b.yoy - a.yoy).map(c => ({ label: c.label, value: c.yoy, text: fmt.signed(c.yoy, 1, '%') })), { red: true }))),
        h('h3', { style: 'margin-top:18px' }, 'All consumer spending, the big picture'),
        h('div', { class: 'grid' }, d.big_picture.map(b => h('div', { class: 'cell' }, h('div', { class: 'lbl' }, b.label),
          h('div', { class: 'big' }, `$${fmt.num(b.value / 1000, 2)}T`), h('div', { class: 'chg' }, `${fmt.signed(b.yoy, 1, '%')} in a year · ${fmt.date(b.date)}`),
          lineChart(b.history.map(p => ({ x: p.date, y: p.value })), { small: true, label: b.label })))),
        h('p', { class: 'small muted' }, d.note, ' ', d.sources.map((s, i) => [i ? ' · ' : '', h('a', { href: s.url }, s.name)]))));
    } else if (iso === 'IND') {
      load(box, 'consumer/india-upi', {}, d => !d.latest ? h('p', { class: 'muted' }, 'No UPI data files yet (see data/upi_mcc/README.md).') : h('div', {},
        h('p', {}, `UPI payments to merchants by category, ${d.latest.month}. `, h('span', { class: 'small muted' }, d.note)),
        h('div', { class: 'cols' },
          h('div', {}, h('h3', {}, 'Where the most money goes (share of value)'),
            bars([...d.latest.rows].sort((a, b) => b.value_cr - a.value_cr).slice(0, 15).map(r => ({ label: r.category, value: r.value_share, text: `₹${fmt.num(r.value_cr / 1000, 1)}k cr` })))),
          h('div', {}, h('h3', {}, 'Where people pay most often (share of transactions)'),
            bars([...d.latest.rows].sort((a, b) => b.volume_mn - a.volume_mn).slice(0, 15).map(r => ({ label: r.category, value: r.volume_share, text: `${fmt.num(r.volume_mn, 0)}m` })), { red: true }))),
        h('h3', { style: 'margin-top:18px' }, 'Average payment size'),
        table([{ label: 'Category', get: r => r.category }, { label: 'Avg ₹ per payment', n: 1, get: r => fmt.num(r.avg_ticket_rs, 0) },
          { label: 'Value ₹ cr', n: 1, get: r => fmt.num(r.value_cr, 0) }, { label: 'Change vs prior month', n: 1, get: r => r.value_change == null ? '—' : fmt.signed(r.value_change, 1, '%') }],
          [...d.latest.rows].sort((a, b) => b.avg_ticket_rs - a.avg_ticket_rs)),
        d.trend.length > 1 ? lineChart(d.trend.map(t => ({ x: t.month, y: t.value_cr })), { label: 'Value over months' }) : h('p', { class: 'small muted' }, `${d.months.length} month saved so far. Each month you add to data/upi_mcc/ builds the history.`),
        h('p', { class: 'small muted' }, d.sources.map((s, i) => [i ? ' · ' : '', h('a', { href: s.url }, s.name)]))));
    } else {
      box.append(h('p', { class: 'muted' }, 'Category-level spending data is set up for the US and India. Most central banks publish payment statistics; tell Claude which country to add next.'));
    }
  }

  function sources(box, iso) {
    load(box, 'country/profile', { country: ISO[iso] ? iso : '_ANY' }, p => h('ul', { class: 'list' }, (p.sources || []).map(s =>
      h('li', {}, h('div', {}, h('a', { class: 't', href: s.url }, s.name), h('div', { class: 'small muted' }, s.what))))));
  }

  function countryView(box, iso, name) {
    box.replaceChildren();
    const part = (title, fn) => { const b = h('div'); box.append(h('h2', {}, title), b); fn(b, iso); };
    box.append(h('h1', { style: 'margin-top:12px' }, name || ISO[iso] || iso));
    if (ISO[iso]) { const hb = h('div'); box.append(hb); headlines(hb, iso); }
    part('Health check and IMF forecasts', imf);
    if (iso === 'USA') part('US economy, live (FRED)', usFred);
    part('Government decisions', decisions);
    part('Where consumers spend', consumer);
    part('Long-run history (World Bank, since 1990)', worldBank);
    part('Free official data sources', sources);
  }

  Tickerman.section({
    id: 'countries', title: 'Countries', order: 40, refreshMinutes: 60,
    render(root) {
      const view = h('div');
      const pick = h('select', { 'aria-label': 'Choose another country' }, h('option', { value: '' }, 'Other country…'));
      api('worldbank/countries', {}).then(list => { for (const c of list) pick.append(h('option', { value: c.code }, c.name)); }).catch(() => {});
      pick.addEventListener('change', () => { if (pick.value) { for (const b of tabBox.querySelectorAll('button')) b.setAttribute('aria-pressed', 'false'); countryView(view, pick.value, pick.selectedOptions[0].textContent); } });
      const tabBox = tabs([{ id: 'USA', label: 'United States' }, { id: 'IND', label: 'India' }], id => { pick.value = ''; countryView(view, id); });
      root.append(h('div', { class: 'row' }, tabBox, pick), view);
    },
  });
})();
