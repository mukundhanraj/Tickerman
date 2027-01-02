/* One stock: /stock/LLY/overview, /score, /financials, /holdings, /shorts, /events, /dcf */
(function () {
  const G = Tickerman;
  const { h, fmt, api, load, starBtn, table, tabs, barChart, multiLine, scatter, lineChart, scoreHistory, bandBar, rating, verdictBar, go, icon, term, subnav } = G;
  const TABS = [['overview', 'Overview'], ['score', 'Score'], ['financials', 'Financials'], ['holdings', 'Holdings'],
    ['analysts', 'Analysts'], ['technicals', 'Technicals'], ['news', 'News'], ['shorts', 'Shorts'], ['events', 'Events'], ['dcf', 'DCF']];
  const cache = {};
  const once = (path, params) => { const k = path + JSON.stringify(params); return cache[k] || (cache[k] = api(path, params).catch(e => { delete cache[k]; throw e; })); };
  const x = v => v == null || isNaN(v) ? '—' : `${fmt.num(v, v >= 100 ? 0 : 1)}×`;
  const pct = v => fmt.pct(v, 1);
  const money = v => fmt.usd(v);
  const cls = v => v == null ? 'neutral' : v >= 3.5 ? 'good' : v >= 2.5 ? 'watch' : 'bad';

  // watchlist shared with the rest of the site
  const WL = 'gains.watchlist';
  const watchlist = () => { try { return JSON.parse(localStorage.getItem(WL) || '[]'); } catch { return []; } };
  const setWatchlist = l => { try { localStorage.setItem(WL, JSON.stringify(l)); } catch { } };

  function asyncBlock(promise, fn, loadingText) {
    const box = h('div', { class: 'spin' }, loadingText || 'Loading…');
    const t0 = Date.now();
    const slow = setInterval(() => { box.textContent = `${loadingText || 'Loading'}… ${Math.round((Date.now() - t0) / 1000)}s. The first time, the SEC filings are downloaded; after that it's instant.`; }, 4000);
    promise.then(d => { clearInterval(slow); box.replaceWith(fn(d) || h('span')); })
      .catch(e => { clearInterval(slow); box.replaceWith(e.snapshot ? G.offline() : h('div', { class: 'err' }, e.message)); });
    return box;
  }

  const panel = (title, more, ...kids) => h('section', { class: 'panel' }, title ? h('h2', { class: 'panel-h' }, title, more || '') : '', ...kids);
  const sec = (root, title) => { const p = panel(title, ''); root.append(p); return p; };
  const moreLink = (href, text) => h('a', { class: 'more', href }, text + ' ›');
  const LABEL = s => s == null ? 'Not rated' : s >= 4.5 ? 'Excellent' : s >= 3.5 ? 'Good' : s >= 2.5 ? 'Fair' : s >= 1.5 ? 'Weak' : 'Poor';
  const ICONS = { valuation: 'tag', profitability: 'percent', growth: 'trending', management: 'users', health: 'heart', dividends: 'hand' };

  function header(t, ov, tab) {
    const q = ov.quote || {};
    const wl = watchlist();
    const wlBtn = h('button', { class: 'btn sm' + (wl.includes(t) ? ' on' : ''), type: 'button' }, wl.includes(t) ? '✓ Watchlist' : '+ Watchlist');
    wlBtn.addEventListener('click', () => { const l = watchlist(); const i = l.indexOf(t); i >= 0 ? l.splice(i, 1) : l.push(t); setWatchlist(l); wlBtn.classList.toggle('on', i < 0); wlBtn.textContent = i < 0 ? '✓ Watchlist' : '+ Watchlist'; });
    const chg = q.change_pct;
    return h('div', {},
      h('div', { class: 'stock-head' },
        h('div', { class: 'sh-name' }, h('h1', {}, ov.name, ' ', h('span', { class: 'tk' }, t)),
          h('div', { class: 'muted small' }, [ov.industry, ov.exchange, ov.sic && `SIC ${ov.sic}`].filter(Boolean).join(' · '))),
        h('div', { class: 'sh-price' },
          h('div', { class: 'big' }, q.price != null ? `$${fmt.num(q.price, 2)}` : '—'),
          chg != null ? h('div', { class: chg >= 0 ? 'good' : 'bad' }, `${chg >= 0 ? '▲ +' : '▼ '}${chg.toFixed(2)}% today`) : h('div', { class: 'small muted' }, ov.price_error ? 'Price unavailable' : ''),
          q.as_of ? h('div', { class: 'small muted' }, `Close ${fmt.date(q.as_of)} · ${ov.price_source || ''}`) : ''),
        h('div', { class: 'row sh-act' }, wlBtn,
          h('a', { class: 'btn sm', href: `/portfolio?add=${encodeURIComponent(t)}` }, '+ Portfolio'),
          h('a', { class: 'btn sm', href: `/compare?t=${encodeURIComponent(t)}` }, icon('compare'), 'Compare'),
          h('a', { class: 'btn sm', href: `/supply/${encodeURIComponent(t)}` }, icon('network'), 'Supply chain'),
          starBtn({ id: `stock:${t}`, type: 'Stock', title: `${ov.name} (${t})`, url: `/stock/${t}` }))));
  }

  // ---------- overview ----------
  function priceChart(t, ov) {
    const chartBox = h('div');
    const chg = h('span', { class: 'small' });
    const ranges = [['1d', '1D'], ['5d', '5D'], ['1m', '1M'], ['6m', '6M'], ['ytd', 'YTD'], ['1y', '1Y'], ['5y', '5Y'], ['max', 'All']];
    const picker = tabs(ranges.map(([id, label]) => ({ id, label })), r => {
      chartBox.replaceChildren(asyncBlock(once('prices/history', { ticker: t, range: r }), d => {
        const p = d.points; const up = p.length > 1 && p[p.length - 1].c >= p[0].c;
        const ch = p.length > 1 ? (p[p.length - 1].c / p[0].c - 1) * 100 : null;
        chg.className = 'small ' + (up ? 'good' : 'bad'); chg.textContent = ch == null ? '' : `${ch >= 0 ? '+' : ''}${ch.toFixed(1)}% over this range`;
        return lineChart(p.map(q => ({ x: q.d, y: q.c })), { area: true, color: up ? 'var(--good)' : 'var(--bad)', format: v => '$' + fmt.num(v, 2), label: `${t} price` });
      }, 'Loading prices'));
    }, '1y');
    return panel('Price', chg, picker, chartBox, range52(ov));
  }

  function range52(ov) {
    const m = ov.multiples || {}, price = (ov.quote || {}).price;
    if (m.low_52w == null || m.high_52w == null || price == null) return '';
    const p = Math.max(0, Math.min(100, (price - m.low_52w) / ((m.high_52w - m.low_52w) || 1) * 100));
    return h('div', { class: 'range' }, h('div', { class: 'lbl' }, '52-week range: ', h('b', {}, `${fmt.num(p, 0)}% of the way from low to high`)),
      h('div', { class: 'track' }, h('i', { style: `width:${p}%` }), h('b', { style: `left:${p}%`, title: `$${fmt.num(price, 2)}` })),
      h('div', { class: 'ends' }, h('span', {}, `Low $${fmt.num(m.low_52w, 2)}`), h('span', {}, `High $${fmt.num(m.high_52w, 2)}`)));
  }

  function multiplesPanel(ov) {
    const m = ov.multiples || {};
    const groups = [
      ['Size & earnings', [['Market cap', money(m.market_cap)], ['EPS (TTM)', m.eps_ttm == null ? '—' : '$' + fmt.num(m.eps_ttm, 2)], ['Next earnings', ov.next_earnings ? fmt.date(ov.next_earnings) : '—']]],
      ['Is it cheap?', [['P/E (TTM)', x(m.pe)], ['P/E 5-yr median', x(m.pe_median_5y)], ['PEG (3-yr)', fmt.num(m.peg_3y, 2)], ['PEG (5-yr)', fmt.num(m.peg_5y, 2)],
        ['EV / EBITDA', x(m.ev_ebitda)], ['P / FCF', x(m.pfcf)], ['P / OCF', x(m.pocf)], ['P / S', x(m.ps)], ['P / B', x(m.pb)], ['FCF yield', pct(m.fcf_yield)]]],
      ['Is it growing?', [['Revenue growth', pct(m.revenue_growth)], ['Revenue CAGR 3y', pct(m.revenue_cagr_3y)], ['EPS CAGR 3y', pct(m.eps_cagr_3y)], ['FCF growth', pct(m.fcf_growth)]]],
      ['Is it profitable?', [['Gross margin', pct(m.gross_margin)], ['Net margin', pct(m.net_margin)], ['FCF margin', pct(m.fcf_margin)]]],
      ['Does it pay me?', [['Dividend yield', pct(m.dividend_yield)], ['Dividend / share', m.dps == null ? '—' : '$' + fmt.num(m.dps, 2)], ['Dividend growth', pct(m.dividend_growth)], ['FCF payout', pct(m.fcf_payout)]]],
    ];
    const block = ([title, rows]) => h('div', {}, h('h3', {}, title), h('dl', {}, rows.map(([k, v]) => [h('dt', {}, term(k)), h('dd', {}, v)])));
    return panel('Key numbers', h('span', { class: 'small muted' }, 'Hover or tap an underlined term to see what it means'),
      h('div', { class: 'mult-g' }, block(groups[1]), h('div', {}, block(groups[0]), h('div', { style: 'height:1.2rem' }), block(groups[3])), h('div', {}, block(groups[2]), h('div', { style: 'height:1.2rem' }), block(groups[4]))),
      h('p', { class: 'small muted' }, `Trailing twelve months to ${fmt.date(m.ttm_end)}. Forward P/E needs analyst estimates, which have no free source.`));
  }

  function bandsBlock(ov) {
    const ok = (ov.bands || []).filter(b => b.enough);
    if (!ok.length) return h('p', { class: 'muted' }, ov.price_error ? 'Needs share prices, which could not be loaded.' : 'Not enough history for 5-year bands.');
    return h('div', {}, h('div', { class: 'bands' }, ok.map(bandBar)),
      h('p', { class: 'small muted' }, 'Each bar is the stock\'s own 5-year range of that multiple (monthly), with ticks at the 25th, 50th and 75th percentiles. Below the 33rd percentile = undervalued against its own history; above the 67th = overvalued.'));
  }

  function scoreRows(s, t) {
    return h('div', { class: 'sc-rows' }, Object.entries(s.categories).map(([id, c]) => h('a', { class: 'sc-cat', href: `/stock/${t}/score#${id}` },
      icon(ICONS[id]), h('span', {}, c.label), rating(c.score),
      h('b', { class: cls(c.score) }, c.score ?? 'n/a'), h('span', { class: `badge ${cls(c.score) === 'neutral' ? '' : cls(c.score)}` }, LABEL(c.score)), h('span', { class: 'chev' }, icon('chevron')))));
  }
  function scoreSummary(ov, t) {
    const s = ov.score;
    if (!s) return panel('Score card', '', h('p', { class: 'muted' }, 'No score yet.'));
    return h('section', { class: 'panel scorecard' }, h('h2', { class: 'panel-h' }, 'Score card', moreLink(`/stock/${t}/score`, 'View score tab')),
      h('div', { class: 'sc-top' }, h('div', { class: `big ${cls(s.overall)}` }, s.overall ?? '—', h('span', { class: 'of' }, ' / 5')),
        h('div', {}, h('span', { class: `badge ${cls(s.overall) === 'neutral' ? '' : cls(s.overall)}` }, s.label), h('div', { class: 'small muted' }, `Compared with ${s.peers}`))),
      scoreRows(s, t),
      !ov.market_ready ? h('p', { class: 'small muted' }, 'Peer comparison is still being prepared (the market table builds in the background the first time). Valuation is rated against the stock\'s own history until then.') : '');
  }

  function insiderVerdict(d) {
    const since = new Date(Date.now() - 183 * 864e5).toISOString().slice(0, 10);
    const recent = d.trades.filter(r => r.filed >= since);
    const buys = recent.filter(r => r.bought > 0).length, sells = recent.filter(r => r.sold > 0).length;
    const tone = buys > sells ? 'good' : sells > buys ? 'bad' : 'neutral';
    return { label: buys > sells ? 'Bullish' : sells > buys ? 'Bearish' : buys ? 'Mixed' : 'No open-market trades', tone, buys, sells,
      sold: recent.reduce((a, r) => a + r.sold, 0), bought: recent.reduce((a, r) => a + r.bought, 0), recent };
  }
  const typeBadge = (txt, code) => h('span', { class: 'badge ' + (code === 'buy' ? 'good' : code === 'sell' ? 'bad' : '') }, txt);
  const short = d => d ? fmt.date(d).replace(/,? \d{4}$/, '') : '';

  function activity(t) {
    const box = h('div', { class: 'panels three' });
    const card = (title, href, promise, fn) => box.append(panel(title, moreLink(href, 'Details'), asyncBlock(promise, fn)));
    card('Insider activity', `/stock/${t}/holdings`, once('sec/insiders', { q: t, count: '40', buys_only: '0' }), d => {
      const v = insiderVerdict(d);
      const list = v.recent.filter(r => r.bought > 0 || r.sold > 0).slice(0, 4);
      return h('div', {}, verdictBar(v, { period: '6 months', left: `${money(v.bought)} bought`, right: `${money(v.sold)} sold` }),
        list.length ? h('ul', { class: 'mini-list' }, list.map(r => h('li', {}, h('span', { class: 'd' }, short(r.filed)), h('span', {}, r.insider), typeBadge(r.bought > 0 ? 'Buy' : 'Sell', r.bought > 0 ? 'buy' : 'sell'), h('b', {}, money(r.bought || r.sold))))) : '');
    });
    card('Famous investors', `/stock/${t}/holdings`, once('stock/investors', { ticker: t }), d => d.ready === false
      ? h('p', { class: 'small muted' }, `Reading about 40 famous investors' 13F filings in the background${d.progress ? ` (${d.progress})` : ''}. Check back in a few minutes.`)
      : h('div', {}, verdictBar(d.verdict, { period: 'last quarter' }),
        h('div', { class: 'stats' }, h('div', {}, h('div', { class: 'lbl' }, 'Held by'), h('b', {}, `${d.held_by}`), h('span', { class: 'small muted' }, ` of ${d.of}`)),
          h('div', {}, h('div', { class: 'lbl' }, 'Rank'), h('b', {}, d.rank ? `#${d.rank}` : '—')),
          h('div', {}, h('div', { class: 'lbl' }, 'Top holder'), h('b', { class: 'small' }, (d.rows[0] || {}).investor || '—')))));
    card('Congress activity', `/stock/${t}/holdings`, once('stock/politicians', { ticker: t, scan: '60' }), d => h('div', {}, verdictBar(d.verdict, { period: `newest ${d.scanned} House reports` }),
      d.rows.length ? h('ul', { class: 'mini-list' }, d.rows.slice(0, 4).map(r => h('li', {}, h('span', { class: 'd' }, short(r.traded)), h('span', {}, Tickerman.politicianLink(r.member)), typeBadge(r.type, r.type === 'Buy' ? 'buy' : 'sell'), h('span', { class: 'small muted' }, r.amount)))) : ''));
    return box;
  }

  function overview(root, t, ov) {
    root.append(
      h('div', { class: 'ov-top' }, priceChart(t, ov), scoreSummary(ov, t)), multiplesPanel(ov),
      panel('5-year valuation', moreLink(`/stock/${t}/dcf`, 'DCF calculator'), bandsBlock(ov)),
      panel('Trailing twelve months, by quarter', moreLink(`/stock/${t}/financials`, 'View financials'),
        h('div', { class: 'minis' }, [['revenue', 'Revenue'], ['operating_cash_flow', 'Operating cash flow'], ['free_cash_flow', 'Free cash flow'], ['net_income', 'Net income']]
          .map(([k, l]) => h('div', {}, h('div', { class: 'lbl' }, l), barChart((ov.ttm || []).map(r => ({ x: r.end, y: r[k] })), { label: l, height: 130 }))))),
      h('h2', {}, 'Smart money'), activity(t),
      h('div', { style: 'height:16px' }),
      panel('Recent events', moreLink(`/stock/${t}/events`, 'View events tab'), asyncBlock(once('stock/events', { ticker: t, count: '6' }), d => eventsList(d.events.slice(0, 6)))));
  }

  // ---------- score ----------
  function scoreTab(root, t, ov) {
    const s = ov.score;
    if (!s) { root.append(h('p', { class: 'muted' }, 'Not enough data for a score.')); return; }
    const histBox = h('div');
    const keys = [['overall', 'Overall'], ['valuation', 'Valuation'], ['profitability', 'Profitability'], ['growth', 'Growth'], ['management', 'Management'], ['health', 'Financial health'], ['dividends', 'Dividends']];
    root.append(h('div', { class: 'panels' },
      h('section', { class: 'panel scorecard' }, h('h2', { class: 'panel-h' }, 'Scorecard'),
        h('div', { class: 'sc-top' }, h('div', { class: `big ${cls(s.overall)}` }, s.overall ?? '—', h('span', { class: 'of' }, ' / 5')),
          h('div', {}, h('span', { class: `badge ${cls(s.overall) === 'neutral' ? '' : cls(s.overall)}` }, s.label), h('div', { class: 'small muted' }, `Peers: ${s.peers}`))),
        scoreRows(s, t), h('p', { class: 'small muted' }, s.peer_note || '')),
      panel('Score history', '', tabs(keys.map(([id, label]) => ({ id, label })), k => histBox.replaceChildren(scoreHistory(ov.score_history || [], k, { label: 'Price coloured by score', empty: ov.market_ready ? 'This company has too few peers with data to rate past quarters, so the line is grey.' : undefined }))), histBox,
        h('p', { class: 'small muted' }, 'The line is the share price at each quarter end, green when the score was 3.5 or more, amber from 2.5, red below. Past quarters are rated against today\'s peer group, so this shows how the company has changed rather than how it ranked at the time.'))),
      h('div', { style: 'height:16px' }));
    for (const [id, c] of Object.entries(s.categories)) {
      root.append(h('section', { class: 'panel', id }, h('h2', { class: 'panel-h' }, icon(ICONS[id]), c.label, rating(c.score), h('b', { class: cls(c.score) }, c.score == null ? 'not rated' : `${c.score} / 5`), h('span', { class: `badge ${cls(c.score) === 'neutral' ? '' : cls(c.score)}` }, LABEL(c.score))),
        table([
          { label: 'Metric', get: m => term(m.label) },
          { label: 'Company', n: 1, get: m => m.unit === '%' ? pct(m.value) : x(m.value) },
          { label: 'Peer median', n: 1, get: m => m.unit === '%' ? pct(m.peer_median) : x(m.peer_median) },
          { label: 'vs peers', n: 1, get: m => { if (m.value == null || m.peer_median == null) return '—'; const d = m.value - m.peer_median; const good = (d > 0) === m.higher_is_better; return h('span', { class: d === 0 ? '' : good ? 'good' : 'bad' }, m.unit === '%' ? `${d > 0 ? '+' : ''}${d.toFixed(1)}pp` : `${d > 0 ? '+' : ''}${d.toFixed(2)}×`); } },
          { label: 'Rating', get: m => rating(m.rating) },
        ], c.metrics)));
    }
  }

  // ---------- financials ----------
  function finTab(root, t) {
    sec(root, 'Financials').append(asyncBlock(once('stock/financials', { ticker: t }), f => {
      const box = h('div');
      let view = 'charts', period = 'quarterly', span = 20;
      const draw = () => {
        const rows = (period === 'annual' ? f.annual : period === 'ttm' ? f.ttm : f.quarterly);
        const per = period === 'annual' ? 1 : 4;
        const cut = span === 0 ? rows : rows.slice(-Math.max(2, Math.round(span / 4 * per)));
        body.replaceChildren(view === 'charts' ? finCharts(f, cut) : view === 'statements' ? statements(f, cut) : ratiosTable(cut));
      };
      const body = h('div');
      box.append(h('div', { class: 'row' },
        tabs([{ id: 'charts', label: 'Charts' }, { id: 'statements', label: 'Statements' }, { id: 'ratios', label: 'Ratios' }], v => { view = v; draw(); }, 'charts'),
        tabs([{ id: 'quarterly', label: 'Quarterly' }, { id: 'annual', label: 'Annual' }, { id: 'ttm', label: 'TTM' }], v => { period = v; draw(); }, 'quarterly'),
        tabs([{ id: '8', label: '2Y' }, { id: '20', label: '5Y' }, { id: '40', label: '10Y' }, { id: '0', label: 'All' }], v => { span = +v; draw(); }, '20')), body,
        h('p', { class: 'small muted' }, 'From the company\'s 10-K and 10-Q XBRL data at the SEC. Quarters not filed on their own (Q4, and most cash-flow quarters) are worked out from year-to-date totals.'));
      return box;
    }, 'Loading financial statements'));
  }

  const CHARTS = [['revenue', 'Revenue'], ['gross_profit', 'Gross profit'], ['operating_income', 'Operating income'], ['net_income', 'Net income'],
    ['cost_of_revenue', 'Cost of revenue'], ['operating_cash_flow', 'Operating cash flow'], ['free_cash_flow', 'Free cash flow'], ['ebitda', 'EBITDA'],
    ['rnd', 'Research & development'], ['sbc', 'Stock-based compensation'], ['buybacks', 'Buybacks'], ['dividends_paid', 'Dividends paid'],
    ['cash', 'Cash'], ['total_debt', 'Total debt'], ['equity', "Shareholders' equity"], ['shares_diluted', 'Diluted shares'], ['eps_diluted', 'EPS (diluted)']];
  function finCharts(f, rows) {
    return h('div', { class: 'minis' }, CHARTS.map(([k, l]) => h('div', {}, h('div', { class: 'lbl' }, l),
      barChart(rows.map(r => ({ x: r.end, y: r[k] })), { label: l, height: 140, format: k === 'eps_diluted' ? v => '$' + fmt.num(v, 2) : k === 'shares_diluted' ? v => fmt.num(v / 1e6, 0) + 'M' : fmt.usd }))));
  }
  function statements(f, rows) {
    const cols = rows.slice().reverse();
    const out = h('div');
    for (const [st, title] of [['income', 'Income statement'], ['balance', 'Balance sheet'], ['cashflow', 'Cash flow']]) {
      out.append(h('h3', { class: 'cat-h' }, title), h('div', { class: 'scroll', tabindex: 0, role: 'region', 'aria-label': 'Statement, scrolls sideways' }, h('table', { class: 'fin' },
        h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, h('span', { class: 'sr' }, 'Item')), cols.map(r => h('th', { class: 'n' }, r.period.replace('TTM ', ''))))),
        h('tbody', {}, f.statements[st].map(k => h('tr', {}, h('th', { scope: 'row' }, f.labels[k] || k), cols.map(r => h('td', { class: 'n' },
          r[k] == null ? '—' : k.startsWith('eps') || k === 'dividends_per_share' ? '$' + fmt.num(r[k], 2) : k.startsWith('shares') ? fmt.num(r[k] / 1e6, 1) + 'M' : fmt.usd(r[k])))))))));
    }
    return out;
  }
  const RATIO_GROUPS = [
    ['Profitability', [['gross_margin', 'Gross margin', '%'], ['operating_margin', 'Operating margin', '%'], ['net_margin', 'Net margin', '%'], ['ocf_margin', 'OCF margin', '%'], ['fcf_margin', 'FCF margin', '%'], ['ebitda_margin', 'EBITDA margin', '%'], ['roe', 'ROE', '%'], ['roa', 'ROA', '%'], ['roic', 'ROIC', '%'], ['roce', 'ROCE', '%'], ['cash_conversion', 'Cash conversion', 'x']]],
    ['Growth (year on year)', [['revenue_growth', 'Revenue', '%'], ['gross_profit_growth', 'Gross profit', '%'], ['operating_income_growth', 'Operating income', '%'], ['net_income_growth', 'Net income', '%'], ['eps_growth', 'EPS', '%'], ['ocf_growth', 'Operating cash flow', '%'], ['fcf_growth', 'Free cash flow', '%'], ['book_value_growth', 'Book value', '%'], ['dividend_growth', 'Dividend per share', '%'], ['share_change', 'Share count change', '%'], ['revenue_cagr_3y', 'Revenue CAGR 3y', '%'], ['revenue_cagr_5y', 'Revenue CAGR 5y', '%'], ['revenue_cagr_10y', 'Revenue CAGR 10y', '%'], ['eps_cagr_3y', 'EPS CAGR 3y', '%'], ['eps_cagr_5y', 'EPS CAGR 5y', '%'], ['fcf_cagr_3y', 'FCF CAGR 3y', '%'], ['fcf_cagr_5y', 'FCF CAGR 5y', '%']]],
    ['Efficiency', [['asset_turnover', 'Asset turnover', 'x'], ['receivables_turnover', 'Receivables turnover', 'x'], ['inventory_turnover', 'Inventory turnover', 'x'], ['capex_to_revenue', 'Capex / revenue', '%'], ['sbc_to_revenue', 'Stock pay / revenue', '%'], ['rnd_to_revenue', 'R&D / revenue', '%']]],
    ['Financial health', [['current_ratio', 'Current ratio', 'x'], ['quick_ratio', 'Quick ratio', 'x'], ['cash_ratio', 'Cash ratio', 'x'], ['equity_ratio', 'Equity ratio', 'x'], ['debt_to_equity', 'Debt / equity', 'x'], ['liabilities_to_equity', 'Liabilities / equity', 'x'], ['debt_to_ebitda', 'Debt / EBITDA', 'x'], ['net_debt_to_ebitda', 'Net debt / EBITDA', 'x'], ['interest_coverage', 'Interest coverage', 'x']]],
    ['Dividends & per share', [['dps', 'Dividend per share', '$'], ['payout_ratio', 'Payout (net income)', '%'], ['fcf_payout', 'Payout (FCF)', '%'], ['shareholder_payout', 'Dividends + buybacks / FCF', '%'], ['fcf_per_share', 'FCF per share', '$'], ['book_per_share', 'Book value per share', '$'], ['revenue_per_share', 'Revenue per share', '$']]],
  ];
  function ratiosTable(rows) {
    const cols = rows.slice().reverse();
    const f = (v, u) => v == null ? '—' : u === '%' ? pct(v) : u === '$' ? '$' + fmt.num(v, 2) : fmt.num(v, 2);
    return h('div', {}, RATIO_GROUPS.map(([title, items]) => [h('h3', { class: 'cat-h' }, title), h('div', { class: 'scroll', tabindex: 0, role: 'region', 'aria-label': 'Statement, scrolls sideways' }, h('table', { class: 'fin' },
      h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, h('span', { class: 'sr' }, 'Item')), cols.map(r => h('th', { class: 'n' }, r.period.replace('TTM ', ''))))),
      h('tbody', {}, items.map(([k, l, u]) => h('tr', {}, h('th', { scope: 'row' }, l), cols.map(r => h('td', { class: 'n' }, f((r.ratios || {})[k], u))))))))]));
  }

  // ---------- holdings ----------
  const k = v => v == null ? '—' : v >= 1e9 ? fmt.usd(v) : v >= 1e6 ? `$${fmt.num(v / 1e6, 1)}M` : v >= 1e3 ? `$${fmt.num(v / 1e3, 1)}K` : `$${fmt.num(v, 0)}`;
  const size = a => a ? a.replace(/\$([\d,]+)/g, (_, n) => { const v = +n.replace(/,/g, ''); return v >= 1e6 ? `${+(v / 1e6).toFixed(1)}M` : v >= 1e3 ? `${Math.round(v / 1e3)}K` : String(v); }).replace(/\s*-\s*/, '–') : '—';
  const sumCard = (label, value, count, tone) => h('div', { class: 'cell' }, h('div', { class: 'lbl' }, label),
    h('div', { class: 'big' }, value, ' ', h('span', { class: `small ${tone}` }, `(${count} trade${count === 1 ? '' : 's'})`)));
  // one block with buy/sell totals on top and Trades / Buys / Sells tabs over a table
  function tradeBlock(cards, rows, isBuy, isSell, cols, empty) {
    const body = h('div');
    const pick = id => {
      const sel = id === 'buys' ? rows.filter(isBuy) : id === 'sells' ? rows.filter(isSell) : rows;
      body.replaceChildren(sel.length ? table(cols, sel.slice(0, 100)) : h('p', { class: 'muted' }, empty));
    };
    return h('div', {}, h('div', { class: 'grid', style: 'margin-bottom:14px' }, cards),
      tabs([{ id: 'trades', label: 'All trades' }, { id: 'buys', label: 'Buys' }, { id: 'sells', label: 'Sells' }], pick, 'trades'), body);
  }
  const act = (txt, kind) => h('span', { class: 'badge ' + (kind === 'buy' ? 'good' : kind === 'sell' ? 'bad' : '') }, txt);

  function holdingsTab(root, t) {
    const since = new Date(Date.now() - 183 * 864e5).toISOString().slice(0, 10);
    sec(root, 'Insider activity (Form 4)').append(asyncBlock(once('sec/insiders', { q: t, count: '60', buys_only: '0' }), d => {
      const rows = d.trades.flatMap(tr => tr.transactions.map(x => ({ ...x, insider: tr.insider, roles: tr.roles, url: tr.url, filed: tr.filed })));
      const recent = rows.filter(r => (r.date || r.filed) >= since);
      const sum = code => recent.filter(r => r.code === code).reduce((a, r) => a + (r.value || 0), 0);
      const cnt = code => recent.filter(r => r.code === code).length;
      return tradeBlock([sumCard('Insider buys · last 2Q', k(sum('P')), cnt('P'), 'good'), sumCard('Insider sells · last 2Q', k(sum('S')), cnt('S'), 'bad')],
        rows, r => r.code === 'P', r => r.code === 'S', [
          { label: 'Insider', get: r => h('span', {}, r.insider, h('div', { class: 'small muted' }, r.roles.join(', '))) },
          { label: 'Published', get: r => fmt.date(r.filed) }, { label: 'Traded', get: r => fmt.date(r.date || r.filed) },
          { label: 'Activity', get: r => act(r.code === 'P' ? 'Buy' : r.code === 'S' ? 'Sell' : r.type, r.code === 'P' ? 'buy' : r.code === 'S' ? 'sell' : '') },
          { label: 'Shares', n: 1, get: r => fmt.num(r.shares, 0) }, { label: 'Price', n: 1, get: r => r.price ? '$' + fmt.num(r.price, 2) : '—' },
          { label: 'Value', n: 1, get: r => r.value ? k(r.value) : '—' }, { label: 'Details', get: r => h('a', { href: r.url }, 'Form 4') }],
        'No trades of this kind in the newest Form 4 filings. Buys and sells here are open-market trades; grants, option exercises and tax withholding show under Trades.');
    }));
    sec(root, 'Companies and VC firms holding it').append(asyncBlock(once('stakes/company', { ticker: t }), d => d.holders.length ? table([
      { label: 'Holder', get: r => h('a', { href: `/owners/investor/${encodeURIComponent(r.holder)}` }, h('b', {}, r.holder)) },
      { label: 'How we know', get: r => r.how }, { label: 'Details', get: r => h('span', { class: 'small' }, r.detail) },
      { label: 'Value', n: 1, get: r => r.value ? k(r.value) : '—' }, { label: 'Confidence', get: r => h('span', { class: 'small muted' }, r.confidence) }], d.holders) :
      h('p', { class: 'muted' }, 'None of the tracked big companies or VC firms report holding it. ', h('a', { href: '/owners' }, 'See who they do hold ›')), 'Checking company and VC holdings'));
    sec(root, 'Politician activity').append(asyncBlock(once('stock/politicians', { ticker: t, scan: '120' }), d => {
      const b = d.buys_2q || {}, s2 = d.sells_2q || {};
      const range = x => x.trades ? `${k(x.low)}–${k(x.high)}` : '$0';
      return h('div', {}, tradeBlock([sumCard('Politician buys · last 2Q', range(b), b.trades || 0, 'good'), sumCard('Politician sells · last 2Q', range(s2), s2.trades || 0, 'bad')],
        d.rows, r => r.type === 'Buy', r => r.type.startsWith('Sell'), [
          { label: 'Politician', get: r => h('span', {}, h('b', {}, Tickerman.politicianLink(r.member)), h('div', { class: 'small muted' }, r.district)) },
          { label: 'Published', get: r => fmt.date(r.filed) }, { label: 'Traded', get: r => fmt.date(r.traded) },
          { label: 'Activity', get: r => act(r.type, r.type === 'Buy' ? 'buy' : r.type.startsWith('Sell') ? 'sell' : '') },
          { label: 'Size', n: 1, get: r => size(r.amount) }, { label: 'Price', n: 1, get: r => r.price ? '$' + fmt.num(r.price, 2) : '—' },
          { label: 'Details', get: r => h('a', { href: r.url }, 'Report') }],
        d.from_prebuilt ? 'No politician reported trading this stock in the reports we read (House, President and Vice President).' : `No trades found in the newest ${d.scanned} House reports. The full two-year list fills in after the nightly data run.`),
        h('p', { class: 'small muted' }, 'House members must report trades over $1,000 within 45 days, as a range. Price is the closing price on the trade date. Senate reports: ', h('a', { href: d.senate }, 'Senate eFD search'), '.'));
    }, 'Reading House trade reports'));
    sec(root, 'Famous investors (13F, last quarter)').append(asyncBlock(once('stock/investors', { ticker: t }), d => {
      if (d.ready === false) return h('p', { class: 'muted' }, `Reading famous investors' 13F filings in the background${d.progress ? ` (${d.progress})` : ''}. This takes a few minutes the first time.`);
      const isB = r => /New|Added/.test(r.action), isS = r => /Sold|Reduced/.test(r.action);
      const val = f => d.rows.filter(f).reduce((a, r) => a + (r.value || 0), 0);
      return h('div', {}, h('p', { class: 'small muted' }, `Held by ${d.held_by} of ${d.of} famous investors${d.rank ? `, rank #${d.rank} by number of holders` : ''}.`),
        tradeBlock([sumCard('Investors buying · last Q', k(val(isB)), d.rows.filter(isB).length, 'good'), sumCard('Investors selling · last Q', k(val(isS)), d.rows.filter(isS).length, 'bad')],
          d.rows, isB, isS, [
            { label: 'Investor', get: r => h('span', {}, h('b', {}, r.investor), h('div', { class: 'small muted' }, r.firm)) }, { label: 'Quarter', get: r => fmt.date(r.period) },
            { label: 'Activity', get: r => act(r.action, isB(r) ? 'buy' : isS(r) ? 'sell' : '') },
            { label: 'Share change', n: 1, get: r => r.share_change_pct == null ? '—' : fmt.signed(r.share_change_pct, 1, '%') },
            { label: 'Value', n: 1, get: r => k(r.value) }, { label: '% of portfolio', n: 1, get: r => fmt.pct(r.pct_of_portfolio, 2) }],
          'None of the famous investors did this last quarter.'));
    }));
    sec(root, '5%+ owners and stakes (13D / 13G)').append(asyncBlock(once('stock/stakes', { ticker: t }), d => h('div', { class: 'cols' },
      h('div', {}, h('h3', {}, 'Big owners of this company'), d.holders.length ? table([{ label: 'Owner', get: r => r.owner }, { label: 'Type', get: r => r.activist ? h('span', { class: 'badge info' }, 'Activist (13D)') : 'Passive (13G)' },
        { label: '% of class', n: 1, get: r => fmt.pct(r.percent, 1) }, { label: 'Filed', get: r => h('a', { href: r.url }, fmt.date(r.filed)) }], d.holders) : h('p', { class: 'muted' }, 'None in recent filings.')),
      h('div', {}, h('h3', {}, 'Company investments (stakes it holds)'), d.investments.length ? table([{ label: 'Company', get: r => r.company }, { label: 'Type', get: r => r.activist ? 'Activist (13D)' : 'Passive (13G)' },
        { label: '% of class', n: 1, get: r => fmt.pct(r.percent, 1) }, { label: 'Shares', n: 1, get: r => fmt.num(r.shares, 0) }, { label: 'Filed', get: r => h('a', { href: r.url }, fmt.date(r.filed)) }], d.investments) : h('p', { class: 'muted' }, 'None.')))));
  }

  // ---------- shorts ----------
  function shortsTab(root, t) {
    sec(root, 'Short interest and fails to deliver').append(asyncBlock(once('stock/shorts', { ticker: t }), d => {
      const l = d.latest;
      return h('div', {},
        l ? h('div', { class: 'grid' },
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Shares sold short'), h('div', { class: 'big' }, fmt.num(l.short / 1e6, 1) + 'M'), h('div', { class: 'small muted' }, `as of ${fmt.date(l.date)}`)),
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Share of stock shorted'), h('div', { class: 'big' }, fmt.pct(l.pct_of_shares, 2))),
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Days to cover'), h('div', { class: 'big' }, fmt.num(l.days_to_cover, 1))),
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Change since last report'), h('div', { class: 'big' }, fmt.signed(l.change_pct, 1, '%')))) : null,
        l ? h('p', {}, h('b', {}, l.label)) : null,
        (d.errors || []).map(e => h('div', { class: 'err' }, e)),
        h('h3', {}, 'Short interest (twice a month)'), barChart(d.short_interest.map(r => ({ x: r.date, y: r.short })), { format: v => fmt.num(v / 1e6, 1) + 'M', label: 'Short interest' }),
        h('h3', {}, 'Fails to deliver (daily)'), d.fails.length ? barChart(d.fails.map(r => ({ x: r.date, y: r.fails })), { format: v => fmt.num(v / 1e3, 0) + 'K', label: 'Fails to deliver', xlen: 10 }) : h('p', { class: 'muted' }, 'None reported in the last six months.'),
        h('p', { class: 'small muted' }, d.note));
    }, 'Loading short interest'));
  }

  // ---------- events ----------
  function eventsList(evts) {
    return h('ul', { class: 'list' }, evts.map(e => {
      const more = h('div');
      const btn = h('button', { class: 'btn sm', type: 'button' }, 'Read the opening');
      btn.addEventListener('click', () => { btn.remove(); more.append(asyncBlock(api('stock/event-text', { url: e.url }), d => h('div', { class: 'excerpt' }, d.paragraphs.length ? d.paragraphs.map(p => h('p', {}, p)) : h('p', { class: 'muted' }, 'This filing is mostly exhibits: open it to read.')))); });
      return h('li', {}, h('div', {},
        h('div', { class: 't' }, fmt.date(e.filed), ' · ', e.tags.map(tg => h('span', { class: 'pill' + (e.important ? ' red' : '') }, tg.label))),
        h('ul', { class: 'small' }, e.tags.filter(tg => tg.explain).map(tg => h('li', {}, tg.explain))),
        h('div', { class: 'row' }, btn, h('a', { class: 'small', href: e.url }, 'View filing')), more),
        starBtn({ id: `filing:${e.accession}`, type: 'Filing', title: `8-K ${e.filed} ${e.tags.map(x => x.label).join(', ')}`, url: e.url, date: e.filed }));
    }));
  }
  function eventsTab(root, t) { sec(root, '8-K events').append(asyncBlock(once('stock/events', { ticker: t, count: '40' }), d => eventsList(d.events))); }

  // ---------- DCF ----------
  function cagr(a, b, years) { return a > 0 && b > 0 ? ((a / b) ** (1 / years) - 1) * 100 : null; }
  function dcfTab(root, t, ov) {
    root.append(asyncBlock(once('stock/financials', { ticker: t }), f => {
      const q = new URLSearchParams(location.search);
      const ttm = f.ttm, last = ttm[ttm.length - 1] || {};
      const back = (n) => ttm[ttm.length - 1 - n] || {};
      const METRICS = { free_cash_flow: ['Free cash flow', 'pfcf'], operating_cash_flow: ['Operating cash flow', 'pocf'], net_income: ['Net income', 'pe'] };
      const band = k => (ov.bands || []).find(b => b.key === k && b.enough);
      const defaults = m => {
        const g = cagr(last[m], back(16)[m], 4) ?? cagr(last[m], back(12)[m], 3);
        const sh = cagr(last.shares_diluted, back(20).shares_diluted, 5);
        return { m, y: 10, base: last[m], g: g == null ? 8 : Math.max(-10, Math.min(30, +g.toFixed(1))), d: 5,
          mult: band(METRICS[m][1]) ? +band(METRICS[m][1]).p50.toFixed(1) : 20, s: sh == null ? 0 : +sh.toFixed(2), r: 10 };
      };
      let st = defaults(q.get('m') in METRICS ? q.get('m') : 'free_cash_flow');
      for (const k of ['y', 'g', 'd', 'mult', 's', 'r']) if (q.get(k) != null && !isNaN(+q.get(k))) st[k] = +q.get(k);
      if (q.get('base') != null && !isNaN(+q.get('base'))) st.base = +q.get('base');
      const price = (ov.quote || {}).price, shares0 = (ov.multiples || {}).shares || last.shares_diluted;
      const out = h('div'), form = h('div', { class: 'dcf-form' });
      const field = (k, label, hint, step) => {
        const i = h('input', { type: 'number', step: step || 'any', value: st[k], 'aria-label': label });
        i.addEventListener('input', () => { st[k] = +i.value; calc(); });
        return h('label', {}, h('span', { class: 'lbl' }, label), i, h('span', { class: 'small muted' }, hint));
      };
      const sel = h('select', { 'aria-label': 'Cash measure' }, Object.entries(METRICS).map(([k, [l]]) => h('option', { value: k, selected: k === st.m }, l)));
      sel.addEventListener('change', () => { st = defaults(sel.value); drawForm(); calc(); });
      const drawForm = () => form.replaceChildren(
        h('label', {}, h('span', { class: 'lbl' }, 'Cash measure'), sel, h('span', { class: 'small muted' }, 'What the business earns each year')),
        field('base', 'Starting value ($)', `Latest TTM: ${money(last[st.m])}`), field('y', 'Years to project', '1 to 20', 1),
        field('g', 'Growth rate (%/yr)', 'Pre-filled with the 4-year history'), field('d', 'Growth decay (%/yr)', 'Growth shrinks by this share each year'),
        field('mult', 'Exit multiple (×)', 'Pre-filled with the 5-year median price multiple'), field('s', 'Share count change (%/yr)', 'Negative = buybacks. Pre-filled with 5-year history'),
        field('r', 'Target return (%/yr)', 'The yearly return you want'));
      const calc = () => {
        const n = Math.max(1, Math.min(20, Math.round(st.y)));
        let v = st.base, g = st.g / 100; const proj = [];
        for (let i = 1; i <= n; i++) { v *= 1 + g; proj.push({ x: `Year ${i}`, y: v, f: true }); g *= 1 - st.d / 100; }
        const sharesN = shares0 * (1 + st.s / 100) ** n;
        const future = sharesN ? v * st.mult / sharesN : null;
        const fair = future == null ? null : future / (1 + st.r / 100) ** n;
        const ret = future && price ? ((future / price) ** (1 / n) - 1) * 100 : null;
        const hist = (f.annual || []).slice(-8).map(r => ({ x: r.end.slice(0, 4), y: r[st.m] }));
        const p = new URLSearchParams({ m: st.m, base: Math.round(st.base), y: n, g: st.g, d: st.d, mult: st.mult, s: st.s, r: st.r });
        history.replaceState(null, '', `${location.pathname}?${p}`);
        out.replaceChildren(h('div', { class: 'grid' },
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Fair value today'), h('div', { class: 'big ' + (fair && price ? (fair >= price ? 'good' : 'bad') : '') }, fair ? '$' + fmt.num(fair, 2) : '—'),
            h('div', { class: 'small muted' }, fair && price ? `${fmt.signed((fair / price - 1) * 100, 0, '%')} vs the price of $${fmt.num(price, 2)}` : '')),
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, `Price in ${n} years`), h('div', { class: 'big' }, future ? '$' + fmt.num(future, 2) : '—')),
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Yearly return from today'), h('div', { class: 'big ' + (ret != null ? (ret >= st.r ? 'good' : 'bad') : '') }, ret == null ? '—' : fmt.pct(ret, 1))),
          h('div', { class: 'cell' }, h('div', { class: 'lbl' }, 'Buy at or below'), h('div', { class: 'big' }, fair ? '$' + fmt.num(fair, 2) : '—'), h('div', { class: 'small muted' }, `for a ${st.r}% yearly return`))),
          h('h3', {}, `${METRICS[st.m][0]}: history and projection`), barChart(hist.concat(proj), { label: 'History and projection' }),
          h('p', { class: 'small muted' }, 'How it works: the cash measure grows at your rate (slowing by the decay each year). In the final year the company is valued at the exit multiple, divided by the projected share count. That future price, discounted at your target return, is the fair value. The link in the address bar keeps these settings.'));
      };
      drawForm(); calc();
      return h('div', { class: 'dcf' }, h('section', { class: 'panel' }, h('h2', { class: 'panel-h' }, 'Your assumptions'), form), h('section', { class: 'panel' }, h('h2', { class: 'panel-h' }, 'Result'), out));
    }, 'Loading financials'));
  }


  // ---------- technicals ----------
  function technicalsTab(root, t) {
    root.append(asyncBlock(once('stock/technicals', { ticker: t, days: '1500' }), d => {
      const wrap = h('div');
      const sig = panel('Signals today', h('span', { class: 'small muted' }, d.points.length ? fmt.date(d.points[d.points.length - 1].d) : ''),
        h('div', { class: 'stats' }, d.signals.map(s => h('div', {}, h('div', { class: 'lbl' }, s.name), h('b', { class: s.tone }, String(s.value)), h('div', { class: 'small ' + (s.tone || 'muted') }, s.reading)))),
        h('p', { class: 'small muted' }, d.note));
      const body = h('div');
      let span = 250;
      const draw = () => {
        const pts = d.points.slice(-span);
        const ser = (k, name, color, extra) => ({ name, color, points: pts.map(p => ({ x: p.d, y: p[k] })), ...(extra || {}) });
        const f$ = v => '$' + fmt.num(v, v >= 100 ? 0 : 2);
        body.replaceChildren(
          panel('Price, moving averages & Bollinger Bands', h('span', { class: 'small muted' }, 'grey dashed = Bollinger 20-day ±2σ'),
            multiLine([ser('bb_up', 'Bollinger upper', 'var(--mute)', { dash: '3 3', width: 1 }), ser('bb_dn', 'Bollinger lower', 'var(--mute)', { dash: '3 3', width: 1 }),
              ser('c', 'Price', 'var(--ink)'), ser('sma20', '20-day', 'var(--c4)', { width: 1.4 }), ser('sma50', '50-day', 'var(--c2)', { width: 1.6 }), ser('sma200', '200-day', 'var(--c3)', { width: 1.8 })],
            { label: 'Price with moving averages', height: 300, format: f$ }),
            h('div', { class: 'legend small' }, [['var(--ink)', 'Price'], ['var(--c4)', '20-day'], ['var(--c2)', '50-day'], ['var(--c3)', '200-day']].map(([c, l]) => h('span', {}, h('i', { style: `background:${c}` }), l)))),
          h('div', { class: 'panels' },
            panel('RSI (14)', h('span', { class: 'small muted' }, 'above 70 overbought · below 30 oversold'),
              multiLine([ser('rsi', 'RSI', 'var(--c4)')], { label: 'RSI', height: 180, lo: 0, hi: 100, guides: [{ y: 70, color: 'var(--bad)' }, { y: 30, color: 'var(--good)' }], format: v => fmt.num(v, 0) })),
            panel('MACD (12, 26, 9)', h('span', { class: 'small muted' }, 'MACD crossing above the signal line = rising momentum'),
              multiLine([ser('macd', 'MACD', 'var(--c2)'), ser('signal', 'Signal', 'var(--c3)', { width: 1.4 })], { label: 'MACD', height: 130, format: v => fmt.num(v, 2) }),
              barChart(pts.map(p => ({ x: p.d, y: p.hist })), { label: 'MACD histogram', height: 80, axis: false, format: v => fmt.num(v, 2) }))));
      };
      wrap.append(sig, h('div', { class: 'row' }, tabs([{ id: '66', label: '3M' }, { id: '130', label: '6M' }, { id: '250', label: '1Y' }, { id: '750', label: '3Y' }, { id: '1500', label: 'Max' }], v => { span = +v; draw(); }, '250')), body);
      return wrap;
    }, 'Working out indicators'));
  }

  // ---------- analysts ----------
  function analystsTab(root, t) {
    root.append(asyncBlock(once('stock/analyst', { ticker: t }), d => {
      const wrap = h('div');
      if (d.setup) {
        wrap.append(panel('Analyst data is off', '', h('p', {}, d.setup),
          h('ol', { class: 'small' }, h('li', {}, 'Get a free key at ', h('a', { href: 'https://www.alphavantage.co/support/#api-key' }, 'alphavantage.co'), ' (takes a minute). Add it in Vercel as ', h('code', {}, 'ALPHAVANTAGE_API_KEY'), '. It covers price targets, ratings, forward P/E and EPS estimates for any US stock (25 look-ups a day, each kept for 6 hours).'),
            h('li', {}, 'Optional: a free key from ', h('a', { href: 'https://finnhub.io/register' }, 'finnhub.io'), ' as ', h('code', {}, 'FINNHUB_API_KEY'), ' (monthly rating trend and more news).'),
            h('li', {}, 'Redeploy in Vercel. This tab then shows price targets, ratings, forward EPS and forward P/E.'))));
        return wrap;
      }
      const tg = d.target, r = d.ratings;
      const cards = h('div', { class: 'stats' },
        h('div', {}, h('div', { class: 'lbl' }, 'Consensus rating'), h('b', { class: r && r.score >= 3.5 ? 'good' : r && r.score < 2.5 ? 'bad' : 'watch' }, r?.consensus || '—'), h('div', { class: 'small muted' }, r?.score ? `${r.score} of 5` : '')),
        h('div', {}, h('div', { class: 'lbl' }, 'Price target (average)'), h('b', {}, tg?.targetConsensus ? '$' + fmt.num(tg.targetConsensus, 2) : '—'),
          h('div', { class: 'small ' + (tg?.upside > 0 ? 'good' : 'bad') }, tg?.upside != null ? `${fmt.signed(tg.upside, 1, '%')} from $${fmt.num(d.price, 2)}` : ''),
          tg?.analysts ? h('div', { class: 'small muted' }, `${tg.analysts} analysts${tg.as_of ? ', updated ' + fmt.date(tg.as_of) : ''}`) : ''),
        h('div', {}, h('div', { class: 'lbl' }, `Forward EPS${d.forward_year ? ' (FY' + d.forward_year + ')' : ''}`), h('b', {}, d.forward_eps != null ? '$' + fmt.num(d.forward_eps, 2) : '—')),
        h('div', {}, h('div', { class: 'lbl' }, 'Forward P/E'), h('b', {}, d.forward_pe != null ? x(d.forward_pe) : '—'), h('div', { class: 'small muted' }, 'price ÷ next year\'s expected EPS')));
      wrap.append(panel('What analysts expect', '', cards,
        !r ? h('p', { class: 'small muted' }, 'Ratings: add a free ', h('a', { href: 'https://finnhub.io/register' }, 'Finnhub key'), ' (FINNHUB_API_KEY in Vercel) to see buy/hold/sell counts.') : '',
        !tg && !d.keys?.sentisense ? h('p', { class: 'small muted' }, 'Price targets: add a free ', h('a', { href: 'https://sentisense.ai/' }, 'SentiSense key'), ' (SENTISENSE_API_KEY in Vercel). It covers about 1,500 US stocks.')
          : !tg && !d.target_failed ? h('p', { class: 'small muted' }, `SentiSense, the free source for price targets, doesn't have one for ${t}.`) : ''));
      const row = h('div', { class: 'panels' });
      if (tg && tg.targetLow && tg.targetHigh) {
        const lo = Math.min(tg.targetLow, d.price || tg.targetLow), hi = Math.max(tg.targetHigh, d.price || tg.targetHigh), pos = v => ((v - lo) / ((hi - lo) || 1) * 100).toFixed(1) + '%';
        row.append(panel('Price target range', '', h('div', { class: 'trange' }, h('div', { class: 'bar' }, h('i', { class: 'span', style: `left:${pos(tg.targetLow)};right:calc(100% - ${pos(tg.targetHigh)})` }),
          d.price ? h('i', { class: 'now', style: `left:${pos(d.price)}`, title: 'Price now' }) : '', h('i', { class: 'avg', style: `left:${pos(tg.targetConsensus)}`, title: 'Average target' })),
          h('div', { class: 'band-q' }, h('span', {}, h('b', {}, '$' + fmt.num(tg.targetLow, 0)), 'Low'), h('span', {}, h('b', {}, '$' + fmt.num(d.price, 0)), 'Now'), h('span', {}, h('b', {}, '$' + fmt.num(tg.targetConsensus, 0)), 'Average'), h('span', {}, h('b', {}, '$' + fmt.num(tg.targetHigh, 0)), 'High')))));
      }
      if (r) {
        const parts = [['strongBuy', 'Strong buy', 'good'], ['buy', 'Buy', 'good'], ['hold', 'Hold', 'watch'], ['sell', 'Sell', 'bad'], ['strongSell', 'Strong sell', 'bad']];
        const n = parts.reduce((a, [k]) => a + (r[k] || 0), 0) || 1;
        row.append(panel('Ratings', h('span', { class: 'small muted' }, `${n} analysts`), G.bars(parts.map(([k, l, c]) => ({ label: l, value: (r[k] || 0) / n * 100, text: String(r[k] || 0) })), { max: 100 })));
      }
      if (row.children.length) wrap.append(row);
      if (d.trend && d.trend.length) {
        wrap.append(panel('Rating trend (Finnhub)', '', table([{ label: 'Month', get: r2 => r2.period }, ...[['strongBuy', 'Strong buy'], ['buy', 'Buy'], ['hold', 'Hold'], ['sell', 'Sell'], ['strongSell', 'Strong sell']].map(([k, l]) => ({ label: l, n: 1, get: r2 => r2[k] }))], d.trend)));
      }
      if (d.estimates && d.estimates.length) {
        wrap.append(panel('Yearly estimates', h('span', { class: 'small muted' }, 'average of analysts (low – high)'),
          barChart(d.estimates.map(e => ({ x: e.date.slice(0, 4), y: e.eps, f: e.date >= new Date().toISOString().slice(0, 10) })), { label: 'EPS estimates', height: 150, format: v => '$' + fmt.num(v, 2), xlen: 4 }),
          table([{ label: 'Fiscal year', get: e => e.date.slice(0, 4) }, { label: 'EPS', n: 1, get: e => e.eps != null ? '$' + fmt.num(e.eps, 2) : '—' },
            { label: 'EPS range', n: 1, get: e => e.eps_low != null ? `$${fmt.num(e.eps_low, 2)} – $${fmt.num(e.eps_high, 2)}` : '—' },
            { label: 'Revenue', n: 1, get: e => money(e.revenue) }, { label: 'EPS 90 days ago', n: 1, get: e => e.eps_90d != null ? h('span', { class: e.eps > e.eps_90d ? 'good' : e.eps < e.eps_90d ? 'bad' : '' }, '$' + fmt.num(e.eps_90d, 2)) : '—' }, { label: 'P/E at today\'s price', n: 1, get: e => d.price && e.eps > 0 ? x(d.price / e.eps) : '—' }, { label: 'Analysts', n: 1, get: e => e.analysts ?? '—' }], d.estimates)));
      }
      if (d.errors && d.errors.length) wrap.append(h('p', { class: 'small muted' }, 'Some parts did not load: ' + d.errors.join(' · '), !d.keys?.alphavantage ? h('span', {}, ' Tip: a free ', h('a', { href: 'https://www.alphavantage.co/support/#api-key' }, 'Alpha Vantage key'), ' (ALPHAVANTAGE_API_KEY in Vercel) covers every US stock.') : ''));
      if (d.sources && d.sources.length) wrap.append(h('p', { class: 'small muted' }, 'Analyst data from ' + d.sources.join(', ') + '.',
        d.sources.includes('SentiSense') ? ' Sentiment data and analytics provided by SentiSense are for informational purposes only and do not constitute financial advice.' : ''));
      return wrap;
    }, 'Loading analyst views'));
  }

  // ---------- news ----------
  function newsTab(root, t) {
    root.append(asyncBlock(once('stock/news', { ticker: t }), d => {
      const list = h('ul', { class: 'news' }, d.items.map(it => h('li', {},
        h('a', { href: it.url }, it.title),
        h('div', { class: 'small muted' }, [it.source, it.date ? fmt.date(it.date) + ' ' + new Date(it.date).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' }) : ''].filter(Boolean).join(' · ')),
        it.summary && it.summary !== it.title ? h('p', { class: 'small' }, it.summary) : '')));
      return h('div', {},
        panel('Latest news', h('span', { class: 'small muted' }, `from ${d.sources.join(', ') || '—'}`), d.items.length ? list : h('p', { class: 'muted' }, 'No headlines found.'),
          d.errors.length ? h('p', { class: 'small muted' }, 'Some feeds did not answer: ' + d.errors.join(' · ')) : ''),
        panel('Earnings call transcripts', '', h('p', { class: 'small' }, d.transcripts_note, ' ', h('a', { href: d.ir_search }, `Find ${t}'s investor-relations page ›`)),
          h('p', { class: 'small' }, 'The written results themselves are on the ', h('a', { href: `/stock/${t}/events` }, 'Events tab'), ' (8-K press releases from the SEC).')));
    }, 'Loading news'));
  }

  // ---------- page ----------
  G.page({
    path: '/stock/:ticker/:tab?', nav: 'stock', title: p => p.ticker.toUpperCase(),
    render(root, p) {
      const t = p.ticker.toUpperCase(), here = location.pathname;
      const tab = TABS.some(([id]) => id === p.tab) ? p.tab : 'overview';
      root.append(asyncBlock(once('stock/overview', { ticker: t }), ov => {
        // A company name or old spelling in the address (/stock/ROCKET LAB, /stock/BRK.B): move to the real ticker, which prices need.
        if (ov.ticker && ov.ticker.toUpperCase() !== t) { setTimeout(() => location.pathname === here && go(`/stock/${encodeURIComponent(ov.ticker)}${p.tab ? '/' + p.tab : ''}${location.search}`, true)); return null; }
        const wrap = h('div', { class: 'stock' });
        wrap.append(header(ov.ticker || t, ov, tab),
          subnav('Stock pages', TABS.map(([id, label]) => [id, label, `/stock/${t}${id === 'overview' ? '' : '/' + id}`]), tab),
          ov.price_error ? h('p', { class: 'note' }, h('b', {}, 'No share price. '), `Valuation needs a price and none of the free price sources answered (${ov.price_error}).`) : '');
        const body = h('div');
        wrap.append(body);
        ({ overview, score: scoreTab, financials: finTab, holdings: holdingsTab, analysts: analystsTab, technicals: technicalsTab, news: newsTab, shorts: shortsTab, events: eventsTab, dcf: dcfTab })[tab](body, t, ov);
        if (location.hash) setTimeout(() => document.getElementById(location.hash.slice(1))?.scrollIntoView(), 50);
        return wrap;
      }, `Loading ${t}`));
    },
  });
})();
