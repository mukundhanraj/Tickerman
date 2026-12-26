/* Portfolio: holdings kept in this browser, valued at the latest close, with weights, returns and scores.
   Share it as a link (the holdings travel inside the link; nothing is uploaded). */
(function () {
  const { h, fmt, api, page, searchBox, table, bars, multiLine } = Tickerman;
  const KEY = 'gains.portfolio';
  const get = () => { try { return JSON.parse(localStorage.getItem(KEY) || '[]'); } catch { return []; } };
  const set = l => { try { localStorage.setItem(KEY, JSON.stringify(l)); } catch { } };
  const enc = l => btoa(unescape(encodeURIComponent(JSON.stringify(l))));
  const dec = s => JSON.parse(decodeURIComponent(escape(atob(s))));

  const riskCls = r => r <= 3.5 ? 'good' : r <= 5.5 ? 'watch' : 'bad';
  function riskBox(list) {
    const holdings = Object.entries(list.reduce((a, p) => { a[p.ticker] = (a[p.ticker] || 0) + p.shares; return a; }, {})).map(([t, n]) => `${t}:${n}`).join(',');
    const box = h('div', { class: 'spin' }, 'Working out risk and forecast… the first time this reads each company\'s SEC figures, so it can take a minute.');
    api('portfolio/analysis', { holdings }).then(d => {
      if (d.error) { box.replaceWith(h('div', { class: 'err' }, d.error)); return; }
      const c = riskCls(d.risk);
      const f = d.forecast;
      const money = v => v == null ? '—' : Math.abs(v) >= 1e6 ? fmt.usd(v) : '$' + Math.round(v).toLocaleString('en-US');
      const gain = v => h('span', { class: v >= 0 ? 'good' : 'bad' }, `${v >= 0 ? '+' : '−'}${money(Math.abs(v))}`);
      const pts = k => [{ x: '0y', y: d.total }, ...f.map(r => ({ x: `${r.years}y`, y: r[k] }))];
      box.replaceWith(h('div', { class: 'panels' },
        h('section', { class: 'panel' }, h('h2', { class: 'panel-h' }, 'Risk score'),
          h('div', { class: 'sc-top' }, h('div', { class: `big ${c}` }, fmt.num(d.risk, 1), h('span', { class: 'of' }, ' / 10')),
            h('div', {}, h('span', { class: `badge ${c}` }, `${d.risk_label} risk`), h('div', { class: 'small muted' }, '1 = very safe, 10 = very risky'))),
          h('div', { class: 'risk-parts' }, d.parts.map(p => h('div', { class: 'rp' },
            h('div', { class: 'rp-top' }, h('span', {}, p.name), h('b', { class: riskCls(p.score) }, fmt.num(p.score, 1))),
            h('div', { class: 'bar' + (p.score > 5.5 ? ' r' : '') }, h('i', { style: `width:${p.score * 10}%` })),
            h('div', { class: 'small muted' }, p.detail)))),
          h('div', { class: 'stats' },
            h('div', {}, h('div', { class: 'lbl' }, 'Beta vs S&P 500'), h('b', {}, d.beta == null ? '—' : fmt.num(d.beta, 2))),
            h('div', {}, h('div', { class: 'lbl' }, `Past ${Math.round(d.months / 12)}y, per year`), h('b', {}, d.past_yearly == null ? '—' : fmt.pct(d.past_yearly, 1))),
            h('div', {}, h('div', { class: 'lbl' }, 'S&P 500, same period'), h('b', {}, d.bench_yearly == null ? '—' : fmt.pct(d.bench_yearly, 1)))),
          h('p', { class: 'small muted' }, 'Past returns use today\'s weights over the last 5 years of monthly prices.')),
        h('section', { class: 'panel' }, h('h2', { class: 'panel-h' }, 'Forecast: 1, 3 and 5 years'),
          h('div', { class: 'small muted' }, `Expected return ${fmt.pct(d.expected, 1)} a year, from ${money(d.total)} today.`),
          multiLine([{ name: 'Good case', color: 'var(--good)', points: pts('good') }, { name: 'Middle case', color: 'var(--accent)', points: pts('middle') }, { name: 'Bad case', color: 'var(--bad)', points: pts('bad') }], { label: 'Portfolio value scenarios', height: 200, format: money }),
          h('div', { class: 'scroll', tabindex: 0, role: 'region', 'aria-label': 'Forecast by case' }, h('table', { class: 'fin' },
            h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, h('span', { class: 'sr' }, 'Item')), f.map(r => h('th', { class: 'n' }, `${r.years} year${r.years > 1 ? 's' : ''}`)))),
            h('tbody', {},
              [['good', 'Good case (1 in 10 better)'], ['middle', 'Middle case'], ['bad', 'Bad case (1 in 10 worse)']].map(([k, l]) => h('tr', {}, h('th', { scope: 'row' }, l),
                f.map(r => h('td', { class: 'n' }, h('div', {}, money(r[k])), h('div', { class: 'small' }, gain(r[`${k}_gain`]), h('span', { class: 'muted' }, ` · ${fmt.pct(r[`${k}_yearly`], 1)}/yr`)))))),
              h('tr', {}, h('th', { scope: 'row' }, 'Dividends that year'), f.map(r => h('td', { class: 'n' }, r.dividends_that_year ? money(r.dividends_that_year) : '—')))))),
          h('details', {}, h('summary', {}, 'How each stock\'s expected return is worked out'),
            h('ul', { class: 'small' }, d.stocks.map(s => h('li', {}, h('b', {}, s.ticker), ` ${fmt.pct(s.expected, 1)} a year: ${s.expected_how}`)))),
          (d.errors || []).map(e => h('div', { class: 'err small' }, e)),
          h('p', { class: 'small muted' }, d.note))));
    }).catch(e => box.replaceWith(h('div', { class: 'err' }, e.message)));
    return box;
  }

  page({
    path: '/portfolio', title: 'Portfolio',
    render(root) {
      const qs = new URLSearchParams(location.search);
      root.append(h('h1', {}, 'Portfolio'), h('p', { class: 'lede' }, 'Your holdings, valued at the latest close. Saved in this browser only.'));
      const shared = location.hash.startsWith('#share=') ? (() => { try { return dec(location.hash.slice(7)); } catch { return null; } })() : null;
      if (shared) root.append(h('div', { class: 'note' }, `This link holds a shared portfolio of ${shared.length} positions. `,
        h('button', { class: 'btn sm', type: 'button', on: { click: () => { set(shared); history.replaceState(null, '', '/portfolio'); Tickerman.go('/portfolio', true); } } }, 'Replace mine with it')));
      const form = h('section', { class: 'panel' });
      const tBox = searchBox(() => sIn.focus(), { placeholder: 'e.g. AAPL or Apple', label: 'Stock', keep: true, value: (qs.get('add') || '').toUpperCase() }), tIn = tBox.querySelector('input');
      const err = h('p', { class: 'form-err', role: 'alert' });
      const field = (label, el) => h('div', { class: 'field' }, h('span', { class: 'lbl', 'aria-hidden': 'true' }, label), el);
      const sIn = h('input', { type: 'number', step: 'any', min: 0, 'aria-label': 'Shares' });
      const cIn = h('input', { type: 'number', step: 'any', min: 0, 'aria-label': 'Cost per share' });
      const dIn = h('input', { type: 'date', 'aria-label': 'Date bought' });
      form.append(h('h2', { class: 'panel-h' }, 'Add a holding'), h('div', { class: 'add-row' }, field('Stock', tBox), field('Shares', sIn), field('Cost per share ($, optional)', cIn), field('Date bought (optional)', dIn),
        h('button', { class: 'btn red', type: 'button', on: { click: () => {
          const t = tIn.value.trim().toUpperCase(); const bad = !t ? [tIn, 'Pick a stock first.'] : !(+sIn.value > 0) ? [sIn, 'Enter how many shares you own.'] : null;
          for (const el of [tIn, sIn]) el.removeAttribute('aria-invalid');
          if (bad) { err.textContent = bad[1]; bad[0].setAttribute('aria-invalid', 'true'); bad[0].focus(); return; }
          const l = get(); l.push({ ticker: t, shares: +sIn.value, cost: +cIn.value || null, date: dIn.value || null }); set(l);
          history.replaceState(null, '', '/portfolio'); Tickerman.go('/portfolio', true);
        } } }, 'Add')), err);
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
          h('div', { class: 'grid', style: 'margin-bottom:16px' },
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
          h('div', { style: 'height:16px' }), riskBox(list),
          h('section', { class: 'panel' }, h('h2', { class: 'panel-h' }, 'Allocation'), bars(rows.filter(r => r.value).sort((a, b) => b.value - a.value).map(r => ({ label: r.ticker, value: r.value / total * 100 })), { max: 100 })),
          h('div', { class: 'row', style: 'margin-top:16px' }, copy, h('span', { class: 'small muted' }, 'The link contains your holdings; anyone with it can see them.'))));
      }).catch(e => box.replaceWith(h('div', { class: 'err' }, e.message)));
    },
  });
})();
