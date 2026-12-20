/* Earnings calendar: Monday-Friday grid of estimated report dates. */
(function () {
  const { h, fmt, api, page } = Tickerman;
  const mine = () => { try { return new Set([...JSON.parse(localStorage.getItem('gains.watchlist') || '[]'), ...JSON.parse(localStorage.getItem('gains.portfolio') || '[]').map(p => p.ticker)]); } catch { return new Set(); } };
  const monday = d => { const x = new Date(d); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x.toISOString().slice(0, 10); };
  const shift = (iso, days) => { const d = new Date(iso + 'T12:00:00'); d.setDate(d.getDate() + days); return d.toISOString().slice(0, 10); };

  page({
    path: '/calendar', title: 'Earnings calendar',
    render(root) {
      const week = new URLSearchParams(location.search).get('week') || monday(new Date());
      root.append(h('h1', {}, 'Earnings calendar'),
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
    },
  });
})();
