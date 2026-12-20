/* Portfolio: holdings kept in this browser, valued at the latest close, with weights, returns and scores.
   Share it as a link (the holdings travel inside the link; nothing is uploaded). */
(function () {
  const { h, fmt, api, page, searchBox, table, bars } = Tickerman;
  const KEY = 'gains.portfolio';
  const get = () => { try { return JSON.parse(localStorage.getItem(KEY) || '[]'); } catch { return []; } };
  const set = l => { try { localStorage.setItem(KEY, JSON.stringify(l)); } catch { } };
  const enc = l => btoa(unescape(encodeURIComponent(JSON.stringify(l))));
  const dec = s => JSON.parse(decodeURIComponent(escape(atob(s))));

  page({
    path: '/portfolio', title: 'Portfolio',
    render(root) {
      const qs = new URLSearchParams(location.search);
      root.append(h('h1', {}, 'Portfolio'), h('p', { class: 'lede' }, 'Your holdings, valued at the latest close. Saved in this browser only.'));
      const shared = location.hash.startsWith('#share=') ? (() => { try { return dec(location.hash.slice(7)); } catch { return null; } })() : null;
      if (shared) root.append(h('div', { class: 'note' }, `This link holds a shared portfolio of ${shared.length} positions. `,
        h('button', { class: 'btn sm', type: 'button', on: { click: () => { set(shared); history.replaceState(null, '', '/portfolio'); Tickerman.go('/portfolio', true); } } }, 'Replace mine with it')));
      const form = h('div', { class: 'card' });
      const tIn = h('input', { type: 'text', placeholder: 'Ticker', value: (qs.get('add') || '').toUpperCase(), 'aria-label': 'Ticker', size: 8 });
      const sIn = h('input', { type: 'number', step: 'any', placeholder: 'Shares', 'aria-label': 'Shares' });
      const cIn = h('input', { type: 'number', step: 'any', placeholder: 'Cost per share ($)', 'aria-label': 'Cost per share' });
      const dIn = h('input', { type: 'date', 'aria-label': 'Date bought' });
      form.append(h('h3', {}, 'Add a holding'), h('div', { class: 'row' }, searchBox(it => { tIn.value = it.ticker; }, { placeholder: 'Find a stock' }), tIn, sIn, cIn, dIn,
        h('button', { class: 'btn red', type: 'button', on: { click: () => {
          const t = tIn.value.trim().toUpperCase(); if (!t || !(+sIn.value > 0)) { tIn.focus(); return; }
          const l = get(); l.push({ ticker: t, shares: +sIn.value, cost: +cIn.value || null, date: dIn.value || null }); set(l);
          history.replaceState(null, '', '/portfolio'); Tickerman.go('/portfolio', true);
        } } }, 'Add')));
      root.append(form);
      const list = get();
      if (!list.length) { root.append(h('div', { class: 'empty' }, 'No holdings yet. Add one above, or press "+ Portfolio" on any stock page.')); return; }
      const box = h('div', { class: 'spin' }, 'Getting prices…');
      root.append(box);
      const tickers = [...new Set(list.map(p => p.ticker))];
      Promise.all([api('prices/quotes', { tickers: tickers.join(',') }), api('screener/table').catch(() => null)]).then(([q, scr]) => {
        const scores = {}; for (const r of (scr && scr.ready ? scr.rows : [])) scores[r.ticker] = r;
        const rows = list.map((p, i) => {
          const quote = q[p.ticker] || {};
          const value = quote.price ? quote.price * p.shares : null;
          const cost = p.cost ? p.cost * p.shares : null;
          return { ...p, i, price: quote.price, chg: quote.change_pct, value, costv: cost, gain: value != null && cost ? value - cost : null,
            gainp: value != null && cost ? (value / cost - 1) * 100 : null, err: quote.error, score: (scores[p.ticker] || {}).score, day: value != null && quote.change_pct != null ? value - value / (1 + quote.change_pct / 100) : null };
        });
        const total = rows.reduce((a, r) => a + (r.value || 0), 0), totalCost = rows.reduce((a, r) => a + (r.costv || 0), 0);
        const day = rows.reduce((a, r) => a + (r.day || 0), 0);
        const wscore = rows.filter(r => r.score != null && r.value).reduce((a, r) => a + r.score * r.value, 0) / (rows.filter(r => r.score != null && r.value).reduce((a, r) => a + r.value, 0) || 1);
        const link = `${location.origin}/portfolio#share=${enc(list)}`;
        const copy = h('button', { class: 'btn sm', type: 'button' }, 'Copy share link');
        copy.addEventListener('click', async () => { try { await navigator.clipboard.writeText(link); copy.textContent = 'Link copied'; } catch { prompt('Copy this link', link); } });
        box.replaceWith(h('div', {},
          h('div', { class: 'grid' },
            h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Value'), h('div', { class: 'big' }, fmt.usd(total))),
            h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Today'), h('div', { class: 'big ' + (day >= 0 ? 'good' : 'bad') }, (day >= 0 ? '+' : '') + fmt.usd(day))),
            h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Gain since bought'), h('div', { class: 'big ' + (total - totalCost >= 0 ? 'good' : 'bad') }, totalCost ? `${fmt.signed((total / totalCost - 1) * 100, 1, '%')}` : '—'), h('div', { class: 'small muted' }, totalCost ? fmt.usd(total - totalCost) : 'Add cost prices to see this')),
            h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Average score (by value)'), h('div', { class: 'big' }, rows.some(r => r.score != null) ? fmt.num(wscore, 1) : '—'))),
          table([
            { label: 'Stock', get: r => h('a', { href: `/stock/${encodeURIComponent(r.ticker)}` }, h('b', {}, r.ticker)) },
            { label: 'Shares', n: 1, get: r => fmt.num(r.shares, 4) }, { label: 'Price', n: 1, get: r => r.err ? h('span', { class: 'bad small' }, 'no price') : '$' + fmt.num(r.price, 2) },
            { label: 'Day', n: 1, get: r => h('span', { class: (r.chg || 0) >= 0 ? 'good' : 'bad' }, fmt.signed(r.chg, 2, '%')) },
            { label: 'Value', n: 1, get: r => fmt.usd(r.value) }, { label: 'Weight', n: 1, get: r => total && r.value ? fmt.pct(r.value / total * 100, 1) : '—' },
            { label: 'Cost', n: 1, get: r => r.cost ? '$' + fmt.num(r.cost, 2) : '—' },
            { label: 'Gain', n: 1, get: r => r.gainp == null ? '—' : h('span', { class: r.gainp >= 0 ? 'good' : 'bad' }, `${fmt.signed(r.gainp, 1, '%')} (${fmt.usd(r.gain)})`) },
            { label: 'Score', n: 1, get: r => fmt.num(r.score, 1) },
            { label: '', get: r => h('button', { class: 'btn sm', type: 'button', on: { click: () => { const l = get(); l.splice(r.i, 1); set(l); Tickerman.go('/portfolio', true); } } }, 'Remove') }], rows),
          h('h2', {}, 'Allocation'), bars(rows.filter(r => r.value).sort((a, b) => b.value - a.value).map(r => ({ label: r.ticker, value: r.value / total * 100 })), { max: 100 }),
          h('div', { class: 'row', style: 'margin-top:16px' }, copy, h('span', { class: 'small muted' }, 'The link contains your holdings; anyone with it can see them.'))));
      }).catch(e => box.replaceWith(h('div', { class: 'err' }, e.message)));
    },
  });
})();
