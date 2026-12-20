/* Calendar: earnings (Monday-Friday grid of estimated report dates) and the US economic calendar (Fed, CPI, jobs, GDP...). */
(function () {
  const { h, fmt, api, page, tabs, table } = Tickerman;
  const mine = () => { try { return new Set([...JSON.parse(localStorage.getItem('gains.watchlist') || '[]'), ...JSON.parse(localStorage.getItem('gains.portfolio') || '[]').map(p => p.ticker)]); } catch { return new Set(); } };
  const monday = d => { const x = new Date(d); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x.toISOString().slice(0, 10); };
  const shift = (iso, days) => { const d = new Date(iso + 'T12:00:00'); d.setDate(d.getDate() + days); return d.toISOString().slice(0, 10); };

  page({
    path: '/calendar/:tab?', nav: 'calendar', title: 'Calendar',
    render(root, p) {
      const body = h('div');
      root.append(h('h1', {}, 'Calendar'),
        tabs([{ id: 'earnings', label: 'Earnings' }, { id: 'economy', label: 'Economy (Fed, CPI, jobs)' }], id => {
          body.replaceChildren();
          if (id === 'economy') { history.replaceState(null, '', '/calendar/economy'); economy(body); }
          else { if (p.tab === 'economy') history.replaceState(null, '', '/calendar'); earnings(body); }
        }, p.tab === 'economy' ? 'economy' : 'earnings'), body);
    },
  });

  function economy(root) {
    const box = h('div', { class: 'spin' }, 'Loading economic calendar…');
    root.append(box);
    api('calendar/economy', { days: '90' }).then(d => {
      const imp = n => h('span', { class: 'badge ' + (n >= 3 ? 'bad' : n === 2 ? 'watch' : '') }, n >= 3 ? 'High' : n === 2 ? 'Medium' : 'Low');
      const byWeek = {};
      for (const e of d.events) (byWeek[monday(new Date(e.date + 'T12:00:00'))] ||= []).push(e);
      const nf = d.next_fomc;
      const days = nf ? Math.round((new Date(nf.date + 'T12:00:00') - new Date()) / 864e5) : null;
      box.replaceWith(h('div', {},
        nf ? h('div', { class: 'stats' }, h('div', {}, h('div', { class: 'lbl' }, 'Next Fed rate decision'), h('b', {}, fmt.date(nf.date)), h('div', { class: 'small muted' }, `${days <= 0 ? 'today' : `in ${days} days`}${nf.event.includes('projections') ? ' · with new projections' : ''}`))) : '',
        d.hint ? h('p', { class: 'note' }, d.hint, ' Get one free at ', h('a', { href: 'https://fred.stlouisfed.org/docs/api/api_key.html' }, 'fred.stlouisfed.org'), ' and add it in Vercel as ', h('code', {}, 'FRED_API_KEY'), '.') : '',
        d.events.length ? Object.entries(byWeek).map(([wk, list]) => h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, `Week of ${fmt.date(wk)}`),
          table([{ label: 'Date', get: e => new Date(e.date + 'T12:00:00').toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' }) + (e.time ? ` · ${e.time}` : '') },
            { label: 'Event', get: e => h('span', {}, h('b', {}, e.event), e.note && e.note !== e.event ? h('div', { class: 'small muted' }, e.note) : '') },
            { label: 'Impact', get: e => imp(e.importance) }, { label: 'Source', get: e => h('span', { class: 'small muted' }, e.source) }], list)))
          : h('p', { class: 'muted' }, 'No events found for the next 90 days.'),
        h('p', { class: 'small muted' }, `Sources: ${d.sources.join(', ') || 'none answered'}. Times are US Eastern.`, d.errors.length ? ' Not loaded: ' + d.errors.join(' · ') : '')));
    }).catch(e => box.replaceWith(h('div', { class: 'err' }, e.message)));
  }

  function earnings(root) {
      const week = new URLSearchParams(location.search).get('week') || monday(new Date());
      root.append(
        h('div', { class: 'row' }, h('a', { class: 'btn sm', href: `/calendar?week=${shift(week, -7)}` }, '← Previous week'), h('b', {}, `Week of ${fmt.date(week)}`),
          h('a', { class: 'btn sm', href: `/calendar?week=${shift(week, 7)}` }, 'Next week →'), h('a', { class: 'btn sm', href: '/calendar' }, 'This week')));
      const box = h('div', { class: 'spin' }, 'Loading…');
      root.append(box);
      const tryLoad = () => api('calendar/earnings', { week }).then(d => {
        if (!d.ready) { box.textContent = `Preparing the market table the first time (${d.progress || 'starting'}). This page refreshes itself.`; setTimeout(() => document.body.contains(box) && tryLoad(), 15000); return; }
        const my = mine();
        const total = Object.values(d.days).reduce((a, l) => a + l.length, 0);
        box.replaceWith(h('div', {}, h('p', { class: 'small muted' }, `${total} companies (estimated). ${d.note}`),
          h('div', { class: 'cal' }, Object.entries(d.days).map(([day, list]) => h('div', { class: 'cal-day' },
            h('h3', {}, new Date(day + 'T12:00:00').toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' }), h('span', { class: 'small muted' }, ` · ${list.length}`)),
            list.length ? h('ul', { class: 'cal-list' }, list.slice(0, 60).map(c => h('li', { class: my.has(c.ticker) ? 'mine' : '' },
              h('a', { href: `/stock/${encodeURIComponent(c.ticker)}` }, h('b', {}, c.ticker)), ' ', h('span', { class: 'small muted' }, c.name),
              h('div', { class: 'small' }, `${fmt.usd(c.market_cap)} · EPS last full year ${c.eps_last_year == null ? '—' : '$' + fmt.num(c.eps_last_year, 2)}`)))) : h('p', { class: 'muted small' }, 'None expected'))))));
      }).catch(e => box.replaceWith(h('div', { class: 'err' }, e.message)));
      tryLoad();
  }
})();
