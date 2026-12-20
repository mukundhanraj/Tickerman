/* Supply chain: who a company buys from, sells to and works with, as named in its own SEC filings, drawn as a flowchart.
   Each box shows the 1-month price move, so you can see where momentum is spreading along the chain. */
(function () {
  const T = Tickerman;
  const { h, fmt, api, page, searchBox } = T;
  const NS = 'http://www.w3.org/2000/svg';
  const COLORS = { supplier: 'var(--info)', customer: 'var(--good)', partner: 'var(--watch)' };
  const mom = {};
  const momCls = m => m == null ? '' : m >= 5 ? 'good' : m <= -5 ? 'bad' : '';
  const momTxt = m => m == null ? '' : `${m >= 0 ? '+' : ''}${m.toFixed(0)}% 1M`;

  function details(box, n, kind) {
    box.replaceChildren(h('section', { class: 'panel' },
      h('div', { class: 'panel-h' }, n.name, n.ticker ? h('span', { class: 'badge' }, n.ticker) : h('span', { class: 'badge' }, 'not US-listed'),
        h('span', { class: 'badge ' + (kind === 'customer' ? 'good' : kind === 'supplier' ? 'info' : 'watch') }, kind)),
      n.ticker ? h('div', { class: 'row', style: 'margin-bottom:10px' }, h('a', { class: 'btn sm red', href: `/supply/${encodeURIComponent(n.ticker)}` }, 'Map this company'),
        h('a', { class: 'btn sm', href: `/stock/${encodeURIComponent(n.ticker)}` }, 'Stock page'),
        mom[n.ticker] && mom[n.ticker].m3 != null ? h('span', { class: 'small muted' }, `3 months: ${fmt.signed(mom[n.ticker].m3, 1, '%')}`) : '') : '',
      h('div', { class: 'small muted' }, `Named ${n.mentions} time${n.mentions === 1 ? '' : 's'}. Where:`),
      h('ul', { class: 'small' }, n.evidence.map(e => h('li', {}, h('span', { class: 'muted' }, `${e.source}: `), `“${e.text}”`)))));
    box.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function flow(d, detailBox) {
    const S = (d.groups.supplier || []).slice(0, 12), C = (d.groups.customer || []).slice(0, 12), P = (d.groups.partner || []).slice(0, 8);
    const wrap = h('div', { class: 'flow' });
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', `Supply chain of ${d.name}`);
    wrap.append(svg);
    const draw = () => {
      const W = Math.max(320, wrap.clientWidth || 900);
      while (svg.firstChild) svg.firstChild.remove();
      const el = (t, a, parent) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); (parent || svg).append(e); return e; };
      const narrow = W < 720;
      const bw = narrow ? Math.min(W - 40, 260) : Math.min(210, W * 0.24), bh = 46, gap = 12;
      const rows = Math.max(S.length, C.length, 1);
      const colH = rows * (bh + gap);
      let nodes = [], H;
      const center = {};
      if (!narrow) {
        const top = 30;
        H = top + colH + (P.length ? bh * 2 + 40 : 20);
        const cx = W / 2 - bw / 2, cy = top + colH / 2 - bh / 2 - gap / 2;
        Object.assign(center, { x: cx, y: cy });
        S.forEach((n, i) => nodes.push({ n, kind: 'supplier', x: 8, y: top + i * (bh + gap) + (colH - S.length * (bh + gap)) / 2 }));
        C.forEach((n, i) => nodes.push({ n, kind: 'customer', x: W - bw - 8, y: top + i * (bh + gap) + (colH - C.length * (bh + gap)) / 2 }));
        const pw = Math.min(bw, (W - 16) / Math.max(1, P.length) - gap);
        P.forEach((n, i) => nodes.push({ n, kind: 'partner', w: pw, x: W / 2 - (P.length * (pw + gap) - gap) / 2 + i * (pw + gap), y: top + colH + 40 }));
        for (const [lbl, x, anchor] of [['Suppliers', 8, 'start'], ['Customers', W - 8, 'end']]) { const t = el('text', { x, y: 16, 'text-anchor': anchor, class: 'flow-h' }); t.textContent = lbl; }
        if (P.length) { const t = el('text', { x: W / 2, y: top + colH + 30, 'text-anchor': 'middle', class: 'flow-h' }); t.textContent = 'Partners'; }
      } else {
        let y = 10; const x = (W - bw) / 2;
        const block = (list, kind, label) => { if (!list.length) return; const t = el('text', { x: W / 2, y: y + 14, 'text-anchor': 'middle', class: 'flow-h' }); t.textContent = label; y += 24; list.forEach(n => { nodes.push({ n, kind, x, y }); y += bh + gap; }); y += 18; };
        block(S, 'supplier', 'Suppliers ↓');
        Object.assign(center, { x, y }); y += bh + 30;
        block(C, 'customer', 'Customers'); block(P, 'partner', 'Partners');
        H = y;
      }
      svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.style.height = H + 'px';
      const defs = el('defs', {});
      for (const [k, c] of Object.entries(COLORS)) { const m = el('marker', { id: `ar-${k}`, viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 6, markerHeight: 6, orient: 'auto-start-reverse' }, defs); el('path', { d: 'M0,0 L10,5 L0,10 z', fill: c }, m); }
      // edges first
      for (const nd of nodes) {
        const w = nd.w || bw; let d1;
        if (narrow) d1 = nd.kind === 'supplier' ? `M${W / 2},${nd.y + bh} L${W / 2},${center.y}` : `M${W / 2},${center.y + bh} L${W / 2},${nd.y}`;
        else if (nd.kind === 'supplier') { const x1 = nd.x + w, y1 = nd.y + bh / 2, x2 = center.x, y2 = center.y + bh / 2; d1 = `M${x1},${y1} C${(x1 + x2) / 2},${y1} ${(x1 + x2) / 2},${y2} ${x2},${y2}`; }
        else if (nd.kind === 'customer') { const x1 = center.x + bw, y1 = center.y + bh / 2, x2 = nd.x, y2 = nd.y + bh / 2; d1 = `M${x1},${y1} C${(x1 + x2) / 2},${y1} ${(x1 + x2) / 2},${y2} ${x2},${y2}`; }
        else { const x1 = W / 2, y1 = center.y + bh, x2 = nd.x + w / 2, y2 = nd.y; d1 = `M${x1},${y1} C${x1},${(y1 + y2) / 2} ${x2},${(y1 + y2) / 2} ${x2},${y2}`; }
        el('path', { d: d1, fill: 'none', stroke: COLORS[nd.kind], 'stroke-width': Math.min(4, 1 + nd.n.mentions / 4), opacity: 0.55, 'marker-end': nd.kind === 'partner' ? '' : `url(#ar-${nd.kind})` });
      }
      const box = (x, y, w, title, sub, cls, onClick, strong) => {
        const g = el('g', { class: 'fnode' + (strong ? ' main' : '') + (cls ? ' ' + cls : ''), transform: `translate(${x},${y})`, tabindex: 0, role: 'button' });
        el('rect', { width: w, height: bh, rx: 10 }, g);
        const t1 = el('text', { x: 10, y: 19, class: 'ft' }, g); t1.textContent = title.length > w / 7.5 ? title.slice(0, Math.floor(w / 7.5) - 1) + '…' : title;
        const t2 = el('text', { x: 10, y: 36, class: 'fs' }, g); t2.textContent = sub.length > w / 6.2 ? sub.slice(0, Math.floor(w / 6.2) - 1) + '…' : sub;
        if (onClick) { g.addEventListener('click', onClick); g.addEventListener('keydown', e => { if (e.key === 'Enter') onClick(); }); }
        return g;
      };
      const cm = mom[d.ticker];
      box(center.x, center.y, bw, `${d.ticker} · ${d.name}`, cm ? momTxt(cm.m1) || d.industry : d.industry || '', momCls(cm && cm.m1), null, true);
      for (const nd of nodes) {
        const m = nd.n.ticker && mom[nd.n.ticker];
        const title = nd.n.ticker ? `${nd.n.ticker} · ${nd.n.name}` : nd.n.name;
        const sub = [m && m.m1 != null ? momTxt(m.m1) : (nd.n.ticker ? '' : 'not US-listed'), `${nd.n.mentions}× named`].filter(Boolean).join(' · ');
        box(nd.x, nd.y, nd.w || bw, title, sub, momCls(m && m.m1), () => details(detailBox, nd.n, nd.kind));
      }
    };
    new ResizeObserver(draw).observe(wrap);
    wrap.redraw = draw;
    return wrap;
  }

  function list(items, kind, detailBox) {
    return h('ul', { class: 'mini-list' }, items.map(n => h('li', { style: 'grid-template-columns:minmax(0,1fr) auto auto' },
      h('a', { href: '#', on: { click: e => { e.preventDefault(); details(detailBox, n, kind); } } }, n.ticker ? h('b', {}, n.ticker + ' ') : '', n.name),
      n.ticker && mom[n.ticker] ? h('span', { class: momCls(mom[n.ticker].m1) }, momTxt(mom[n.ticker].m1)) : h('span'),
      h('span', { class: 'small muted' }, `${n.mentions}×`))));
  }

  page({
    path: '/supply/:ticker?', nav: 'supply', title: p => p.ticker ? `${p.ticker.toUpperCase()} supply chain` : 'Supply chain',
    render(root, p) {
      root.append(h('h1', {}, 'Supply chain'),
        h('p', { class: 'lede' }, 'Pick a company to see who it buys from, who it sells to and who it partners with, as named in its own SEC filings. Each box shows the 1-month price move. Click a box to see the sentence it came from, or to map that company next.'),
        h('div', { style: 'max-width:520px;margin-bottom:16px' }, searchBox(it => T.go(`/supply/${encodeURIComponent(it.ticker)}`), { placeholder: 'Company or ticker, e.g. NVDA' })));
      if (!p.ticker) {
        root.append(h('div', { class: 'row' }, ['NVDA', 'AAPL', 'TSLA', 'ASTS', 'LLY', 'BA'].map(t => h('a', { class: 'chip', href: `/supply/${t}` }, t))));
        return;
      }
      const t = p.ticker.toUpperCase();
      const box = h('div', { class: 'spin' }, `Reading ${t}'s annual report and agreement filings… the first time this takes up to a minute.`);
      root.append(box);
      api('supply/chain', { ticker: t }).then(d => {
        const detailBox = h('div');
        const g = d.groups;
        const chart = flow(d, detailBox);
        const shown = [...(g.supplier || []).slice(0, 12), ...(g.customer || []).slice(0, 12), ...(g.partner || []).slice(0, 8), ...(g.competitor || []).slice(0, 20)];
        const tickers = [...new Set([d.ticker, ...shown.map(n => n.ticker).filter(Boolean)])];
        const extra = ['competitor', 'lender', 'mentioned'].filter(k2 => (g[k2] || []).length);
        const others = h('div', { class: 'panels' }, extra.map(k2 => h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, d.labels[k2], h('span', { class: 'badge' }, String(g[k2].length))), list(g[k2].slice(0, 20), k2, detailBox))));
        const draw = () => others.replaceChildren(...extra.map(k2 => h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, d.labels[k2], h('span', { class: 'badge' }, String(g[k2].length))), list(g[k2].slice(0, 20), k2, detailBox))));
        const empty = !(g.supplier || []).length && !(g.customer || []).length && !(g.partner || []).length;
        box.replaceWith(h('div', {},
          h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, `${d.name} (${d.ticker})`, h('a', { class: 'more', href: `/stock/${d.ticker}` }, 'Stock page ›')),
            h('div', { class: 'legend' }, h('span', {}, h('b', { style: 'color:var(--info)' }, '━ '), 'sells to it (supplier)'), h('span', {}, h('b', { style: 'color:var(--good)' }, '━ '), 'buys from it (customer)'), h('span', {}, h('b', { style: 'color:var(--watch)' }, '━ '), 'partner'),
              h('span', {}, h('b', { class: 'good' }, '▮ '), 'up 5%+ in a month'), h('span', {}, h('b', { class: 'bad' }, '▮ '), 'down 5%+')),
            empty ? h('p', { class: 'muted' }, 'Its filings name no suppliers, customers or partners we could recognise. Many companies don\'t name them; see the lists below.') : chart),
          detailBox, others,
          h('p', { class: 'small muted' }, d.note, ' Read from: ', d.sources.map((s, i) => [i ? ', ' : '', h('a', { href: s.url }, s.label)]))));
        if (tickers.length) api('supply/momentum', { tickers: tickers.join(',') }).then(m => { Object.assign(mom, m); chart.redraw && chart.redraw(); draw(); }).catch(() => { });
      }).catch(e => box.replaceWith(h('div', { class: 'err' }, e.message)));
    },
  });
})();
