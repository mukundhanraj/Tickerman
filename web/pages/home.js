/* Home: search, your watchlist and portfolio at a glance, what changed since your last visit, this week's earnings. */
(function () {
  const { h, fmt, api, page, searchBox, rating } = Tickerman;
  const read = (k, d) => { try { return JSON.parse(localStorage.getItem(k) || d); } catch { return JSON.parse(d); } };
  const SEEN = 'gains.seen';

  function tracked() {
    return [...new Set([...read('gains.watchlist', '[]'), ...read('gains.portfolio', '[]').map(p => p.ticker)])].slice(0, 20);
  }

  function changes(box, list, scores) {
    const seen = read(SEEN, '{}');
    const now = {}, found = [];
    let pending = list.length;
    const done = () => {
      if (--pending > 0) return;
      box.replaceChildren(found.length ? h('ul', { class: 'list' }, found.map(f => h('li', {}, h('div', {}, h('a', { href: f.href }, h('b', {}, f.ticker)), ' ', f.text), h('span', { class: 'small muted' }, f.when || ''))))
        : h('p', { class: 'muted' }, Object.keys(seen).length ? 'Nothing new since your last visit.' : 'Tickerman will list new filings, insider trades and score changes here from your next visit.'),
        h('button', { class: 'btn sm', type: 'button', on: { click: e => { localStorage.setItem(SEEN, JSON.stringify(now)); e.target.textContent = 'Marked as seen'; } } }, 'Mark all as seen'));
      if (!Object.keys(seen).length) localStorage.setItem(SEEN, JSON.stringify(now));
    };
    if (!list.length) { box.replaceChildren(h('p', { class: 'muted' }, 'Add stocks to your watchlist or portfolio to see what changes.')); return; }
    for (const t of list) {
      now[t] = { ...(seen[t] || {}) };
      const s = scores[t];
      if (s != null) {
        if (seen[t] && seen[t].score != null && Math.abs(seen[t].score - s) >= 0.2) found.push({ ticker: t, href: `/stock/${t}/score`, text: `score ${seen[t].score} → ${s}` });
        now[t].score = s;
      }
      Promise.allSettled([api('stock/events', { ticker: t, count: '5' }), api('sec/insiders', { q: t, count: '8', buys_only: '0' })]).then(([ev, ins]) => {
        if (ev.status === 'fulfilled' && ev.value.events.length) {
          const e = ev.value.events[0];
          if (seen[t] && seen[t].event && seen[t].event !== e.accession) found.push({ ticker: t, href: `/stock/${t}/events`, text: `new 8-K: ${e.tags.map(x => x.label).join(', ')}`, when: fmt.date(e.filed) });
          now[t].event = e.accession;
        }
        if (ins.status === 'fulfilled' && ins.value.trades.length) {
          const i = ins.value.trades[0];
          if (seen[t] && seen[t].insider && seen[t].insider !== i.accession) found.push({ ticker: t, href: `/stock/${t}/holdings`, text: `insider ${i.bought ? 'bought ' + fmt.usd(i.bought) : i.sold ? 'sold ' + fmt.usd(i.sold) : 'filed a Form 4'} (${i.insider})`, when: fmt.date(i.filed) });
          now[t].insider = i.accession;
        }
        done();
      });
    }
  }

  page({
    path: '/', nav: 'home', title: '',
    render(root) {
      const list = tracked();
      root.append(h('section', { class: 'hero' }, h('h1', {}, 'Research any US stock'),
        h('p', { class: 'lede' }, 'Price and valuation, full financials, a six-part score against industry peers, smart-money moves, short interest and a DCF, from free official data.'),
        searchBox(null, { placeholder: 'Ticker or company, e.g. LLY or Eli Lilly' }),
        h('div', { class: 'row small' }, ['LLY', 'NVDA', 'MSFT', 'COST', 'BRK.B'].map(t => h('a', { class: 'chip', href: `/stock/${t}` }, t)))));
      const wlBox = h('div', { class: 'spin' }, 'Loading…'), chBox = h('div', { class: 'spin' }, 'Checking for changes…'), calBox = h('div'), statusBox = h('div');
      const pnl = (title, more, body) => h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, title, more || ''), body);
      root.append(statusBox, h('h2', {}, 'Your stocks'), wlBox, h('div', { style: 'height:16px' }),
        h('div', { class: 'panels' }, pnl('What changed since your last visit', '', chBox), pnl('Reporting this week', h('a', { class: 'more', href: '/calendar' }, 'Full calendar ›'), calBox)));
      Promise.all([list.length ? api('prices/quotes', { tickers: list.join(',') }) : Promise.resolve({}), api('screener/table').catch(() => null)]).then(([q, scr]) => {
        const scores = {}; for (const r of (scr && scr.ready ? scr.rows : [])) scores[r.ticker] = r.score;
        wlBox.replaceWith(list.length ? h('div', { class: 'grid' }, list.map(t => { const x = q[t] || {}; return h('a', { class: 'cell tile', href: `/stock/${t}` },
          h('div', { class: 'lbl' }, t), h('div', { class: 'big' }, x.price ? '$' + fmt.num(x.price, 2) : '—'),
          h('div', { class: (x.change_pct || 0) >= 0 ? 'good' : 'bad' }, fmt.signed(x.change_pct, 2, '%')),
          scores[t] != null ? h('div', { class: 'small' }, rating(scores[t]), ` score ${scores[t]}`) : null); }))
          : h('div', { class: 'empty' }, 'Your watchlist is empty. Open any stock and press "+ Watchlist".'));
        changes(chBox, list, scores);
        if (scr && !scr.ready) statusBox.append(h('p', { class: 'note' }, `Preparing the market table for the screener, peer scores and calendar (${scr.progress || 'starting'}). The first time takes 5 to 15 minutes.`));
      }).catch(e => { wlBox.replaceWith(h('div', { class: 'err' }, e.message)); chBox.replaceChildren(); });
      api('calendar/earnings').then(d => {
        if (!d.ready) { calBox.append(h('p', { class: 'muted' }, 'Available once the market table is ready.')); return; }
        const all = Object.entries(d.days).flatMap(([day, l]) => l.slice(0, 6).map(c => ({ ...c, day })));
        calBox.append(all.length ? h('div', { class: 'row' }, all.slice(0, 24).map(c => h('a', { class: 'chip', href: `/stock/${c.ticker}`, title: `${c.name}, ${fmt.date(c.day)}` }, `${c.ticker} · ${new Date(c.day + 'T12:00:00').toLocaleDateString(undefined, { weekday: 'short' })}`))) : h('p', { class: 'muted' }, 'No large companies expected.'));
      }).catch(() => { });
    },
  });
})();
