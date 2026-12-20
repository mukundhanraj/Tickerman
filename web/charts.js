/* Extra charts for the stock pages: bars, price with ranges, score history, valuation band, rating dots,
   multi-line compare. All plain SVG, redrawn on resize. Adds to window.Gains. */
(function () {
  const { h, fmt } = Gains;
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
    return svgBox('bars-c', opts.label, opts.height || 150, (svg, el, W, H) => {
      if (!pts.length) { const t = el('text', { x: 8, y: 20 }); t.textContent = 'No data'; return; }
      const padL = opts.axis === false ? 4 : 52, padB = 18, padT = 6;
      let lo = Math.min(0, ...pts.map(p => p.y)), hi = Math.max(0, ...pts.map(p => p.y));
      if (lo === hi) hi = lo + 1;
      const Y = v => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
      const bw = (W - padL - 4) / pts.length;
      if (opts.axis !== false) for (const v of [hi, lo < 0 ? lo : (hi + lo) / 2]) { el('line', { x1: padL, x2: W, y1: Y(v), y2: Y(v), stroke: 'var(--line)' }); const t = el('text', { x: padL - 4, y: Y(v) + 4, 'text-anchor': 'end' }); t.textContent = (opts.format || fmt.usd)(v); }
      el('line', { x1: padL, x2: W, y1: Y(0), y2: Y(0), stroke: 'var(--mute)' });
      pts.forEach((p, i) => {
        const x = padL + i * bw + bw * 0.12, w = Math.max(1, bw * 0.76);
        const y0 = Y(Math.max(0, p.y)), y1 = Y(Math.min(0, p.y));
        const r = el('rect', { x, y: y0, width: w, height: Math.max(1, y1 - y0), fill: p.f ? 'transparent' : (p.y < 0 ? 'var(--red)' : (opts.color || 'var(--ink)')), stroke: p.f ? 'var(--ink)' : 'none', 'stroke-dasharray': p.f ? '3 2' : '' });
        r.addEventListener('pointermove', ev => showTip(ev, `${p.x}${p.f ? ' (projected)' : ''}: ${(opts.format || fmt.usd)(p.y)}`));
        r.addEventListener('pointerleave', hideTip);
      });
      const step = Math.ceil(pts.length / Math.max(1, Math.floor((W - padL) / 54)));
      pts.forEach((p, i) => { if (i % step === 0 || i === pts.length - 1) { const t = el('text', { x: padL + i * bw + bw / 2, y: H - 4, 'text-anchor': 'middle' }); t.textContent = String(p.x).slice(0, opts.xlen || 7); } });
    });
  }

  // series: [{name, color, points:[{x, y}]}] on a shared x axis (dates as strings)
  function multiLine(series, opts = {}) {
    return svgBox('', opts.label, opts.height || 260, (svg, el, W, H) => {
      const all = series.flatMap(s => s.points.filter(p => p.y != null && !isNaN(p.y)));
      if (all.length < 2) { const t = el('text', { x: 8, y: 20 }); t.textContent = 'Not enough data'; return; }
      const xs = [...new Set(all.map(p => p.x))].sort();
      const padL = 60, padR = 10, padT = 8, padB = 22;
      let lo = Math.min(...all.map(p => p.y)), hi = Math.max(...all.map(p => p.y));
      if (opts.zero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
      if (lo === hi) { lo -= 1; hi += 1; }
      const X = x => padL + (xs.indexOf(x) / Math.max(1, xs.length - 1)) * (W - padL - padR);
      const Y = v => padT + (1 - (v - lo) / (hi - lo)) * (H - padT - padB);
      for (const v of [lo, (lo + hi) / 2, hi]) { el('line', { x1: padL, x2: W - padR, y1: Y(v), y2: Y(v), stroke: 'var(--line)' }); const t = el('text', { x: padL - 6, y: Y(v) + 4, 'text-anchor': 'end' }); t.textContent = (opts.format || fmt.num)(v); }
      const a = el('text', { x: padL, y: H - 4 }); a.textContent = xs[0].slice(0, 7);
      const b = el('text', { x: W - padR, y: H - 4, 'text-anchor': 'end' }); b.textContent = xs[xs.length - 1].slice(0, 7);
      for (const s of series) {
        const p = s.points.filter(q => q.y != null && !isNaN(q.y));
        if (!p.length) continue;
        el('path', { d: p.map((q, i) => `${i ? 'L' : 'M'}${X(q.x).toFixed(1)},${Y(q.y).toFixed(1)}`).join(''), fill: 'none', stroke: s.color, 'stroke-width': 2 });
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
    return svgBox('', opts.label || 'Score history', 240, (svg, el, W, H) => {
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
  }

  // 5-year band: where the current value sits between min and max, with quartile ticks
  function bandBar(b) {
    const span = b.p100 - b.p0 || 1, pos = v => Math.max(0, Math.min(100, (v - b.p0) / span * 100));
    const cls = b.tag === 'Undervalued' ? 'good' : b.tag === 'Overvalued' ? 'bad' : 'watch';
    return h('div', { class: 'band' },
      h('div', { class: 'band-top' }, h('b', {}, b.label), h('span', { class: 'band-cur' }, fmt.num(b.current, 1) + '×'), h('span', { class: `pill ${cls}` }, b.tag)),
      h('div', { class: 'band-bar' },
        h('i', { class: 'q', style: `left:${pos(b.p25)}%;width:${pos(b.p75) - pos(b.p25)}%` }),
        h('i', { class: 'med', style: `left:${pos(b.p50)}%` }),
        h('i', { class: `now ${cls}`, style: `left:${pos(b.current)}%`, title: `Now ${fmt.num(b.current, 1)}×` })),
      h('div', { class: 'band-lbl small muted' }, h('span', {}, `low ${fmt.num(b.p0, 1)}`), h('span', {}, `median ${fmt.num(b.p50, 1)}`), h('span', {}, `high ${fmt.num(b.p100, 1)}`)));
  }

  // 0-5 rating as five segments
  function rating(v) {
    const cls = v == null ? 'neutral' : v >= 3.5 ? 'good' : v >= 2.5 ? 'watch' : 'bad';
    return h('span', { class: `rate ${cls}`, title: v == null ? 'Not rated' : `${v} of 5` }, [0, 1, 2, 3, 4].map(i => h('i', { class: v != null && v >= i + 0.5 ? 'on' : '' })));
  }

  // verdict bar: buys vs sells
  function verdictBar(v) {
    const total = (v.buys || 0) + (v.sells || 0) || 1;
    return h('div', { class: 'verdict' }, h('div', { class: `v-l ${v.tone}` }, v.label),
      h('div', { class: 'v-bar' }, h('i', { class: 'b', style: `width:${(v.buys || 0) / total * 100}%` }), h('i', { class: 's', style: `width:${(v.sells || 0) / total * 100}%` })),
      h('div', { class: 'small muted' }, `${v.buys || 0} buys · ${v.sells || 0} sells`));
  }

  Object.assign(Gains, { barChart, multiLine, scoreHistory, scoreColor, bandBar, rating, verdictBar });
})();
