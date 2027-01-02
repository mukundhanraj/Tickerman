// node tests/contrast_check.js : checks every text/background color pair in web/app.css against WCAG 2.2 AA (4.5:1 text, 3:1 control borders).
const css = require('fs').readFileSync(__dirname + '/../web/app.css', 'utf8');
const vars = block => Object.fromEntries([...block.matchAll(/--([\w-]+):(#[0-9a-f]{3,6})/g)].map(m => [m[1], m[2]]));
const dark = vars(css.match(/:root\{([^}]*)\}/)[1]), light = { ...dark, ...vars(css.match(/:root\[data-theme=light\]\{([^}]*)\}/)[1]) };
const lum = hex => { if (hex.length === 4) hex = '#' + [...hex.slice(1)].map(c => c + c).join(''); const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255).map(c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
const pairs = [];
for (const fg of ['ink', 'mute', 'faint', 'accent-ink', 'good', 'bad', 'watch']) for (const bg of ['bg', 'panel', 'panel2']) pairs.push([fg, bg, 4.5]);
for (const t of ['good', 'bad', 'watch']) pairs.push([t, t + '-bg', 4.5]);
pairs.push(['ink', 'watch-bg', 4.5], ['ink', 'accent-bg', 4.5], ['mute', 'accent-bg', 4.5], ['accent-ink', 'accent-bg', 4.5], ['on-accent', 'accent', 4.5], ['on-accent', 'accent-ink', 4.5], ['bg', 'ink', 4.5]);
for (const bg of ['bg', 'panel']) for (const c of ['field', 'accent', 'c2', 'c3', 'c4', 'c5']) pairs.push([c, bg, 3]);
let bad = 0;
for (const [name, t] of [['dark', dark], ['light', light]]) for (const [f, b, min] of pairs) { const r = ratio(t[f], t[b]); if (!(r >= min)) { bad++; console.log(`${name}: ${f} on ${b} is ${r.toFixed(2)}, needs ${min}`); } }
console.log(bad ? `${bad} FAILED` : `CONTRAST OK (${pairs.length * 2} pairs)`);
process.exit(bad ? 1 : 0);
