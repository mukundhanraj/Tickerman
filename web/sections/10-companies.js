/* Companies: new SEC filings, IPO pipeline, company look-up with health score, AI summaries, watchlist. */
(function () {
  const { h, fmt, api, load, starBtn, lineChart, bars, table, tabs } = Tickerman;
  const WL = 'gains.watchlist';
  const watchlist = () => { try { return JSON.parse(localStorage.getItem(WL) || '["AAPL","MSFT","NVDA"]'); } catch { return []; } };
  const setWatchlist = l => { try { localStorage.setItem(WL, JSON.stringify(l)); } catch { } };

  // Minimal Markdown to DOM (headings, bullets, bold), text-only so nothing in a summary can run.
  function md(text) {
    const box = h('div', { class: 'md' }); let ul = null;
    const inline = s => s.split(/(\*\*[^*]+\*\*)/).map(p => p.startsWith('**') ? h('b', {}, p.slice(2, -2)) : p);
    for (const line of String(text).split('\n')) {
      const t = line.trim();
      if (!t) { ul = null; continue; }
      if (/^#{1,4} /.test(t)) { ul = null; box.append(h('h2', {}, t.replace(/^#+ /, ''))); }
      else if (/^[-*] /.test(t)) { if (!ul) box.append(ul = h('ul')); ul.append(h('li', {}, inline(t.slice(2)))); }
      else { ul = null; box.append(h('p', {}, inline(t))); }
    }
    return box;
  }

  function summaryButton(f) {
    const holder = h('div');
    const btn = h('button', { class: 'btn sm', type: 'button' }, 'AI summary');
    btn.addEventListener('click', () => {
      btn.disabled = true; btn.textContent = 'Reading the filing… (up to a minute)';
      api('ai/summary', { cik: f.cik, accession: f.accession }).then(s => {
        btn.remove();
        holder.append(h('div', { class: 'card' }, md(s.summary),
          h('p', { class: 'small muted' }, `Written by Claude (${s.model})${s.truncated ? ' from the first part of a very long filing' : ''}. Check the filing before acting.`)));
      }).catch(e => { btn.disabled = false; btn.textContent = 'AI summary'; holder.append(h('div', { class: 'err' }, e.message)); });
    });
    return h('div', {}, btn, holder);
  }

  function filingRow(f, onLookup) {
    const title = `${f.company || f.name || ''} · ${f.form}`;
    return h('li', {},
      h('div', {},
        h('div', { class: 't' }, h('a', { href: f.url || f.index }, title)),
        h('div', { class: 'small muted' }, `Filed ${fmt.date(f.filed)}`, f.stage ? ` · ${f.stage}` : ''),
        (f.item_labels || []).length ? h('div', {}, f.item_labels.map(l => h('span', { class: 'pill' + (f.important ? ' red' : '') }, l))) : null,
        h('div', { class: 'row', style: 'margin-top:6px' },
          onLookup && f.cik ? h('button', { class: 'btn sm', type: 'button', on: { click: () => onLookup(f.cik) } }, 'Company profile') : null,
          f.cik && f.accession ? summaryButton(f) : null)),
      starBtn({ id: `filing:${f.accession || f.url}`, type: 'Filing', title, url: f.url || f.index, date: f.filed }));
  }

  function healthCard(d) {
    const hs = d.health || {};
    const y = d.years || [];
    const cls = hs.score == null ? 'neutral' : hs.score >= 70 ? 'good' : hs.score >= 45 ? 'watch' : 'bad';
    return h('div', { class: 'cols' },
      h('div', {},
        h('div', { class: 'lbl' }, `Health score (fiscal year to ${fmt.date(hs.year)})`),
        h('div', { class: `big ${cls}` }, hs.score == null ? '—' : `${hs.score}/100`),
        bars((hs.parts || []).map(p => ({ label: p.name, value: p.points / p.max * 100, text: `${p.points}/${p.max}` })), { max: 100 }),
        h('ul', { class: 'small' }, (hs.parts || []).map(p => h('li', {}, `${p.name}: ${p.value == null ? 'n/a' : p.name === 'Cash runway' ? `${fmt.num(p.value)} years` : p.name === 'Debt / equity' ? fmt.num(p.value, 2) : fmt.pct(p.value)} (${p.why})`))),
        (hs.flags || []).map(f => h('div', { class: 'pill bad' }, f))),
      h('div', {},
        h('div', { class: 'lbl' }, 'Revenue by year'),
        lineChart(y.map(r => ({ x: r.end, y: r.revenue })), { format: fmt.usd, label: 'Revenue by year' }),
        h('div', { class: 'lbl' }, 'Free cash flow by year'),
        lineChart(y.map(r => ({ x: r.end, y: r.free_cash_flow })), { format: fmt.usd, zero: true, label: 'Free cash flow by year' })));
  }

  function insidersBlock(trades) {
    if (!trades.trades.length) return h('p', { class: 'muted' }, 'No open-market insider buys in the recent Form 4 filings.');
    return table([
      { label: 'Insider', get: r => h('span', {}, r.insider, h('div', { class: 'small muted' }, r.roles.join(', '))) },
      { label: 'Filed', get: r => fmt.date(r.filed) },
      { label: 'Bought', n: 1, get: r => fmt.usd(r.bought) },
      { label: 'Sold', n: 1, get: r => fmt.usd(r.sold) },
      { label: '', get: r => h('a', { href: r.url }, 'Form 4') },
    ], trades.trades);
  }

  function profile(box, q) {
    box.replaceChildren();
    load(box, 'sec/company', { q }, c => {
      const wl = watchlist();
      const inWl = wl.includes(c.ticker);
      const out = h('div', {},
        h('div', { class: 'row' }, h('h2', { style: 'flex:1;border:0;margin:0' }, `${c.name} ${c.ticker ? `(${c.ticker})` : ''}`),
          c.ticker ? h('a', { class: 'btn sm red', href: `/stock/${encodeURIComponent(c.ticker)}` }, 'Open stock page') : null,
          starBtn({ id: `company:${c.ticker || c.cik}`, type: 'Company', title: c.name, url: `https://www.sec.gov/edgar/browse/?CIK=${c.cik}` }),
          c.ticker ? h('button', { class: 'btn sm' + (inWl ? ' on' : ''), type: 'button', on: { click: e => { const l = watchlist(); const i = l.indexOf(c.ticker); i >= 0 ? l.splice(i, 1) : l.push(c.ticker); setWatchlist(l); e.target.classList.toggle('on'); e.target.textContent = i >= 0 ? 'Add to watchlist' : 'On watchlist'; } } }, inWl ? 'On watchlist' : 'Add to watchlist') : null),
        h('p', { class: 'muted' }, [c.industry, c.exchange, c.state && `Incorporated in ${c.state}`].filter(Boolean).join(' · ')));
      const health = h('div'); load(health, 'sec/fundamentals', { q: c.cik }, healthCard);
      const ins = h('div'); load(ins, 'sec/insiders', { q: c.cik, count: '30' }, insidersBlock);
      const owners = h('div');
      const ownBtn = h('button', { class: 'btn sm', type: 'button' }, 'Check which big funds own it (slow the first time)');
      ownBtn.addEventListener('click', () => { ownBtn.remove(); load(owners, 'funds/who-owns', { q: c.name.split(' ')[0] }, rows => rows.length ? table([
        { label: 'Fund', get: r => r.fund }, { label: 'Quarter', get: r => fmt.date(r.period) },
        { label: 'Value', n: 1, get: r => fmt.usd(r.value) }, { label: '% of fund', n: 1, get: r => fmt.pct(r.pct, 2) }], rows) : h('p', { class: 'muted' }, 'None of the preset funds list it.')); });
      out.append(h('h3', {}, 'Financial health'), health,
        h('h2', {}, 'Recent filings'), h('ul', { class: 'list' }, c.filings.filter(f => f.form !== '4').slice(0, 20).map(f => filingRow({ ...f, company: c.name }))),
        h('h2', {}, 'Insider buying (Form 4)'), ins,
        h('h2', {}, 'Big-fund owners (13F)'), ownBtn, owners);
      return out;
    });
  }

  Tickerman.section({
    id: 'companies', title: 'New filings', order: 10, refreshMinutes: 15,
    render(root) {
      const prof = h('div');
      const lookup = q => { prof.scrollIntoView({ behavior: 'smooth' }); profile(prof, q); };
      const input = h('input', { type: 'search', placeholder: 'Ticker or company name, e.g. NVDA', 'aria-label': 'Company', style: 'flex:1;min-width:12em' });
      const form = h('form', { class: 'row', on: { submit: e => { e.preventDefault(); if (input.value.trim()) lookup(input.value.trim()); } } },
        input, h('button', { class: 'btn red', type: 'submit' }, 'Look up'));

      const wlBox = h('div');
      const drawWatchlist = () => {
        wlBox.replaceChildren();
        const l = watchlist();
        if (!l.length) { wlBox.append(h('p', { class: 'muted' }, 'Add companies with "Add to watchlist".')); return; }
        const grid = h('div', { class: 'grid' });
        for (const t of l) {
          const cell = h('div', { class: 'cell' }, h('a', { class: 'lbl', href: `/stock/${encodeURIComponent(t)}` }, t));
          load(cell, 'sec/fundamentals', { q: t }, d => {
            const s = d.health.score;
            return h('div', {}, h('div', { class: 'big ' + (s == null ? 'neutral' : s >= 70 ? 'good' : s >= 45 ? 'watch' : 'bad') }, s ?? '—'),
              h('div', { class: 'small muted' }, d.name), lineChart(d.years.map(r => ({ x: r.end, y: r.revenue })), { small: true, format: fmt.usd, label: `${t} revenue` }));
          });
          grid.append(cell);
        }
        wlBox.append(grid);
      };

      const feed = h('div');
      const showFeed = id => {
        feed.replaceChildren();
        if (id === 'ipos') {
          load(feed, 'sec/ipos', {}, d => h('div', {}, h('p', { class: 'small muted' }, d.note),
            h('div', { class: 'cols' },
              h('div', {}, h('h3', {}, 'Filed to go public (S-1 / F-1)'), h('ul', { class: 'list' }, d.registrations.map(f => filingRow(f, lookup)))),
              h('div', {}, h('h3', {}, 'Just priced (424B4)'), h('ul', { class: 'list' }, d.priced.map(f => filingRow(f, lookup)))))));
        } else {
          load(feed, 'sec/latest', { form: id }, d => {
            const rows = id === '8-K' ? [...d.filings].sort((a, b) => b.important - a.important) : d.filings;
            return h('div', {}, id === '8-K' ? h('p', { class: 'small muted' }, 'Red tags are the 8-K events that usually move a stock: earnings, deals, new debt, layoffs, executive changes, auditor problems.') : null,
              h('ul', { class: 'list' }, rows.map(f => filingRow(f, lookup))));
          });
        }
      };

      root.append(
        h('h1', {}, 'New filings'),
        h('p', { class: 'lede' }, 'New SEC filings as they land, companies heading for an IPO, and a health check for any US-listed company built from its own filings.'),
        form, prof,
        h('h2', {}, 'Your watchlist'), wlBox,
        h('h2', {}, 'Newest filings'),
        tabs([{ id: '8-K', label: '8-K events' }, { id: '10-Q', label: '10-Q quarterly' }, { id: '10-K', label: '10-K annual' }, { id: 'ipos', label: 'IPOs' }], showFeed),
        feed);
      drawWatchlist();
    },
  });
})();
