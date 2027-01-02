/* Extra charts for the stock pages: bars, price with ranges, score history, valuation band, rating dots,
   multi-line compare. All plain SVG, redrawn on resize. Adds to window.Tickerman. */
(function () {
  const { h, fmt, chartLabel } = Tickerman;
  const NS = 'http://www.w3.org/2000/svg';
  const tipEl = () => document.getElementById('tip');
  const showTip = (ev, text) => { const t = tipEl(); t.hidden = false; t.textContent = text; t.style.left = Math.min(ev.clientX + 12, innerWidth - 270) + 'px'; t.style.top = (ev.clientY + 14) + 'px'; };
  const hideTip = () => { tipEl().hidden = true; };

  function svgBox(cls, label, height, draw) {
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('class', 'chart ' + (cls || ''));
    svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', label || 'Chart');
    if (height) svg.style.height = height + 'px';
    const el = (t, a, parent) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); (parent || svg).append(e); return e; };
    const redraw = () => { while (svg.firstChild) svg.firstChild.remove(); draw(svg, el, svg.clientWidth || 600, svg.clientHeight || height || 220); };
    new ResizeObserver(redraw).observe(svg);
    return svg;
  }

  // bars: [{x, y, f?}] — f marks projected bars (drawn hollow)
  function barChart(points, opts = {}) {
    const pts = points.filter(p => p.y != null && !isNaN(p.y));
    return svgBox('bars-c', chartLabel(opts.label || 'Bar chart', pts, opts.format || fmt.usd), opts.height || 150, (svg, el, W, H) => {
      if (!pts.length) { const t = el('text', { x: 8, y: 20 }); t.textContent = 'No data'; return; }
      const padL = opts.axis === false ? 4 : 62, padB = 18, padT = 6;
      let lo = Math.min(0, ...pts.map(p => p.y)), hi = Math.max(0, ...pts.map(p => p.y));
      if (lo === hi) hi = lo + 1;
      const Y = v => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
      const bw = (W - padL - 4) / pts.length;
      if (opts.axis !== false) for (const v of [hi, lo < 0 ? lo : (hi + lo) / 2]) { el('line', { x1: padL, x2: W, y1: Y(v), y2: Y(v), stroke: 'var(--line)' }); const t = el('text', { x: padL - 4, y: Y(v) + 4, 'text-anchor': 'end' }); t.textContent = (opts.format || fmt.usd)(v); }
      el('line', { x1: padL, x2: W, y1: Y(0), y2: Y(0), stroke: 'var(--mute)' });
      pts.forEach((p, i) => {
        const x = padL + i * bw + bw * 0.12, w = Math.max(1, bw * 0.76);
        const y0 = Y(Math.max(0, p.y)), y1 = Y(Math.min(0, p.y));
        const r = el('rect', { x, y: y0, width: w, height: Math.max(1, y1 - y0), fill: p.f ? 'transparent' : (p.y < 0 ? 'var(--bad)' : (opts.color || 'var(--accent)')), stroke: p.f ? 'var(--accent)' : 'none', 'stroke-dasharray': p.f ? '3 2' : '' });
        r.addEventListener('pointermove', ev => showTip(ev, `${p.x}${p.f ? ' (projected)' : ''}: ${(opts.format || fmt.usd)(p.y)}`));
        r.addEventListener('pointerleave', hideTip);
      });
      const step = Math.ceil(pts.length / Math.max(1, Math.floor((W - padL) / 66)));
      pts.forEach((p, i) => { if ((pts.length - 1 - i) % step === 0 && (i === pts.length - 1 || padL + i * bw + bw / 2 > 22)) { const t = el('text', { x: i === pts.length - 1 ? W - 2 : padL + i * bw + bw / 2, y: H - 4, 'text-anchor': i === pts.length - 1 ? 'end' : 'middle' }); t.textContent = String(p.x).slice(0, opts.xlen || 7); } });
    });
  }

  // series: [{name, color, points:[{x, y}]}] on a shared x axis (dates as strings)
  function multiLine(series, opts = {}) {
    return svgBox('', opts.label, opts.height || 260, (svg, el, W, H) => {
      const all = series.flatMap(s => s.points.filter(p => p.y != null && !isNaN(p.y)));
      if (all.length < 2) { const t = el('text', { x: 8, y: 20 }); t.textContent = 'Not enough data'; return; }
      const xs = opts.order || [...new Set(all.map(p => p.x))].sort();
      const padL = 60, padR = 10, padT = 8, padB = 22;
      let lo = Math.min(...all.map(p => p.y)), hi = Math.max(...all.map(p => p.y));
      if (opts.zero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
      if (opts.lo != null) lo = opts.lo; if (opts.hi != null) hi = opts.hi;
      if (lo === hi) { lo -= 1; hi += 1; }
      const X = x => padL + (xs.indexOf(x) / Math.max(1, xs.length - 1)) * (W - padL - padR);
      const Y = v => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
      for (const v of [lo, (lo + hi) / 2, hi]) { el('line', { x1: padL, x2: W - padR, y1: Y(v), y2: Y(v), stroke: 'var(--line)' }); const t = el('text', { x: padL - 6, y: Y(v) + 4, 'text-anchor': 'end' }); t.textContent = (opts.format || fmt.num)(v); }
      const a = el('text', { x: padL, y: H - 4 }); a.textContent = xs[0].slice(0, 7);
      const b = el('text', { x: W - padR, y: H - 4, 'text-anchor': 'end' }); b.textContent = xs[xs.length - 1].slice(0, 7);
      for (const g of opts.guides || []) { el('line', { x1: padL, x2: W - padR, y1: Y(g.y), y2: Y(g.y), stroke: g.color || 'var(--mute)', 'stroke-dasharray': '4 4' }); }
      for (const s of series) {
        const p = s.points.filter(q => q.y != null && !isNaN(q.y));
        if (!p.length) continue;
        el('path', { d: p.map((q, i) => `${i ? 'L' : 'M'}${X(q.x).toFixed(1)},${Y(q.y).toFixed(1)}`).join(''), fill: 'none', stroke: s.color, 'stroke-width': s.width || 2, 'stroke-dasharray': s.dash || '' });
        if (opts.dots) p.forEach(q => el('circle', { cx: X(q.x), cy: Y(q.y), r: 3.5, fill: s.color }));
      }
      const hit = el('rect', { x: padL, y: 0, width: Math.max(0, W - padL - padR), height: H, fill: 'transparent' });
      const cur = el('line', { y1: padT, y2: H - padB, stroke: 'var(--mute)', opacity: 0 });
      hit.addEventListener('pointermove', ev => {
        const r = svg.getBoundingClientRect(); const i = Math.max(0, Math.min(xs.length - 1, Math.round((ev.clientX - r.left - padL) / (W - padL - padR) * (xs.length - 1))));
        const x = xs[i]; cur.setAttribute('x1', X(x)); cur.setAttribute('x2', X(x)); cur.setAttribute('opacity', 1);
        showTip(ev, `${x}\n` + series.map(s => { const q = s.points.find(p => p.x === x); return `${s.name}: ${q && q.y != null ? (opts.format || fmt.num)(q.y) : '—'}`; }).join(' · '));
      });
      hit.addEventListener('pointerleave', () => { cur.setAttribute('opacity', 0); hideTip(); });
    });
  }

  // price line coloured by score: points [{x, price, score}]
  const scoreColor = s => s == null ? 'var(--mute)' : s >= 3.5 ? 'var(--good)' : s >= 2.5 ? 'var(--watch)' : 'var(--bad)';
  function scoreHistory(points, key, opts = {}) {
    const pts = points.filter(p => p.price != null);
    const rated = pts.filter(p => p[key] != null).length;
    const note = !pts.length ? '' : !rated ? h('p', { class: 'note' }, h('b', {}, 'No scores yet. '), opts.empty || 'Past quarters are scored against industry peers, and the peer data has not been built yet, so the line is grey. The colours appear once it is ready.')
      : rated < pts.length ? h('p', { class: 'small muted' }, 'Grey points are quarters that could not be rated.') : '';
    const svg = svgBox('', opts.label || 'Score history', 240, (svg, el, W, H) => {
      if (pts.length < 2) { const t = el('text', { x: 8, y: 20 }); t.textContent = 'Not enough history (needs share prices)'; return; }
      const padL = 60, padR = 10, padT = 8, padB = 22;
      let lo = Math.min(...pts.map(p => p.price)), hi = Math.max(...pts.map(p => p.price));
      if (lo === hi) hi = lo + 1;
      const X = i => padL + i / (pts.length - 1) * (W - padL - padR);
      const Y = v => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
      for (const v of [lo, hi]) { el('line', { x1: padL, x2: W - padR, y1: Y(v), y2: Y(v), stroke: 'var(--line)' }); const t = el('text', { x: padL - 6, y: Y(v) + 4, 'text-anchor': 'end' }); t.textContent = '$' + fmt.num(v, 0); }
      for (let i = 1; i < pts.length; i++) el('line', { x1: X(i - 1), y1: Y(pts[i - 1].price), x2: X(i), y2: Y(pts[i].price), stroke: scoreColor(pts[i][key]), 'stroke-width': 3, 'stroke-linecap': 'round' });
      pts.forEach((p, i) => { const c = el('circle', { cx: X(i), cy: Y(p.price), r: 5, fill: scoreColor(p[key]), opacity: 0.9 }); c.addEventListener('pointermove', ev => showTip(ev, `${p.end}: $${fmt.num(p.price, 2)} · score ${p[key] ?? '—'}`)); c.addEventListener('pointerleave', hideTip); });
      const a = el('text', { x: padL, y: H - 4 }); a.textContent = pts[0].end.slice(0, 7);
      const b = el('text', { x: W - padR, y: H - 4, 'text-anchor': 'end' }); b.textContent = pts[pts.length - 1].end.slice(0, 7);
    });
    return note ? h('div', {}, note, svg) : svg;
  }

  // 5-year band: the stock's own range of a multiple, percentile ticks, and where today sits
  function bandBar(b) {
    const span = b.p100 - b.p0 || 1, pos = v => Math.max(0, Math.min(100, (v - b.p0) / span * 100));
    const cls = b.tag === 'Undervalued' ? 'good' : b.tag === 'Overvalued' ? 'bad' : 'watch';
    const tag = b.tag === 'Fair' || b.tag === 'Fairly valued' ? 'Fairly valued' : b.tag;
    const n = v => v == null ? '—' : fmt.num(v, Math.abs(v) >= 100 ? 0 : 1);
    const now = pos(b.current);
    return h('div', { class: 'band' },
      h('div', { class: 'band-top' }, h('b', {}, b.label), h('span', { class: `badge ${cls}` }, tag)),
      h('div', { class: `band-bar ${cls}` },
        h('i', { class: `fill ${cls}`, style: `width:${now}%` }),
        [25, 50, 75].map(q => h('i', { class: 'tick' + (q === 50 ? ' med' : ''), style: `left:${pos(b['p' + q])}%` })),
        h('i', { class: `now ${cls}`, style: `left:${now}%`, title: `Now ${n(b.current)}×` }, h('span', {}, `${n(b.current)}×`))),
      h('div', { class: 'band-q' }, [0, 25, 50, 75, 100].map(q => h('span', {}, h('b', {}, n(b['p' + q])), `${q}th`))));
  }

  // 0-5 rating as five segments
  function rating(v) {
    const cls = v == null ? 'neutral' : v >= 3.5 ? 'good' : v >= 2.5 ? 'watch' : 'bad';
    return h('span', { class: `rate ${cls}`, role: 'img', 'aria-label': v == null ? 'Not rated' : `${v} out of 5`, title: v == null ? 'Not rated' : `${v} of 5` }, [0, 1, 2, 3, 4].map(i => h('i', { class: v != null && v >= i + 0.5 ? 'on' : '' })));
  }

  // verdict: badge, buys-vs-sells bar, optional money totals at each end
  function verdictBar(v, opts = {}) {
    const buys = v.buys || 0, sells = v.sells || 0, total = buys + sells;
    const tone = v.tone === 'good' ? 'good' : v.tone === 'bad' ? 'bad' : '';
    return h('div', { class: 'verdict' },
      h('div', { class: 'vtop' }, h('span', { class: `badge ${tone}` }, v.label), h('span', { class: 'small muted' }, `${buys} buys · ${sells} sells${opts.period ? ` (${opts.period})` : ''}`)),
      total ? h('div', { class: 'v-bar' }, h('i', { class: 'b', style: `width:${buys / total * 100}%` }), h('i', { class: 's', style: `width:${sells / total * 100}%` })) : h('div', { class: 'v-bar' }),
      opts.left != null || opts.right != null ? h('div', { class: 'v-ends' }, h('span', { class: 'good' }, opts.left ?? ''), h('span', { class: 'bad' }, opts.right ?? '')) : '');
  }

  // scatter: points [[x, y]], optional fitted line y = a + b x
  function scatter(points, opts = {}) {
    return svgBox('', opts.label || 'Scatter', opts.height || 300, (svg, el, W, H) => {
      if (points.length < 3) { const t = el('text', { x: 8, y: 20 }); t.textContent = 'Not enough data'; return; }
      const padL = 52, padR = 10, padT = 8, padB = 28;
      const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
      const q = (a, f) => { const s2 = [...a].sort((m, n) => m - n); return s2[Math.floor(f * (s2.length - 1))]; };
      const xlo = q(xs, 0.005), xhi = q(xs, 0.995), ylo = q(ys, 0.005), yhi = q(ys, 0.995);
      const X = v => padL + (Math.max(xlo, Math.min(xhi, v)) - xlo) / ((xhi - xlo) || 1) * (W - padL - padR);
      const Y = v => padT + (1 - (Math.max(ylo, Math.min(yhi, v)) - ylo) / ((yhi - ylo) || 1)) * (H - padT - padB);
      if (xlo < 0 && xhi > 0) el('line', { x1: X(0), x2: X(0), y1: padT, y2: H - padB, stroke: 'var(--line)' });
      if (ylo < 0 && yhi > 0) el('line', { x1: padL, x2: W - padR, y1: Y(0), y2: Y(0), stroke: 'var(--line)' });
      for (const v of [ylo, yhi]) { const t = el('text', { x: padL - 6, y: Y(v) + 4, 'text-anchor': 'end' }); t.textContent = fmt.num(v, 1) + '%'; }
      for (const v of [xlo, xhi]) { const t = el('text', { x: X(v), y: H - 10, 'text-anchor': v === xlo ? 'start' : 'end' }); t.textContent = fmt.num(v, 1) + '%'; }
      if (opts.xlabel) { const t = el('text', { x: (W + padL) / 2, y: H - 10, 'text-anchor': 'middle' }); t.textContent = opts.xlabel; }
      for (const [a, b] of points) el('circle', { cx: X(a), cy: Y(b), r: 2.5, fill: 'var(--accent)', opacity: 0.45 });
      if (opts.fit) { const [a, b] = opts.fit; el('line', { x1: X(xlo), y1: Y(a + b * xlo), x2: X(xhi), y2: Y(a + b * xhi), stroke: 'var(--ink)', 'stroke-width': 2 }); }
    });
  }

  // tiny inline sparkline (no axes)
  function spark(values, opts = {}) {
    const v = values.filter(x => x != null);
    return svgBox('spark', opts.label || 'Trend', opts.height || 28, (svg, el, W, H) => {
      if (v.length < 2) return;
      const lo = Math.min(...v), hi = Math.max(...v), X = i => i / (v.length - 1) * (W - 2) + 1, Y = y => 2 + (1 - (y - lo) / ((hi - lo) || 1)) * (H - 4);
      el('path', { d: v.map((y, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)},${Y(y).toFixed(1)}`).join(''), fill: 'none', stroke: v[v.length - 1] >= v[0] ? 'var(--good)' : 'var(--bad)', 'stroke-width': 1.6 });
    });
  }

  Object.assign(Tickerman, { scatter, spark, barChart, multiLine, scoreHistory, scoreColor, bandBar, rating, verdictBar });
})();
