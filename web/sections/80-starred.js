/* Starred: everything marked with ★ anywhere in the app, with a note for each. Saved in this browser. */
(function () {
  const { h, fmt, stars, saveStars } = Tickerman;

  Tickerman.section({
    id: 'starred', title: '★ Starred', order: 80,
    render(root) {
      const box = h('div');
      const draw = () => {
        const list = stars();
        box.replaceChildren();
        if (!list.length) { box.append(h('div', { class: 'empty' }, 'Nothing starred yet. Press ★ next to any filing, fund, holding, ETF, indicator, decision or technology.')); return; }
        const types = [...new Set(list.map(s => s.type))];
        for (const type of types) {
          box.append(h('h2', {}, `${type} (${list.filter(s => s.type === type).length})`),
            h('ul', { class: 'list' }, list.filter(s => s.type === type).map(s => {
              const note = h('input', { type: 'text', value: s.note || '', placeholder: 'Add a note', 'aria-label': `Note for ${s.title}`, style: 'width:100%;margin-top:6px' });
              note.addEventListener('change', () => { const l = stars(); const it = l.find(x => x.id === s.id); if (it) { it.note = note.value; saveStars(l); } });
              return h('li', {},
                h('div', {}, h('a', { class: 't', href: s.url || '#' }, s.title),
                  h('div', { class: 'small muted' }, `Starred ${fmt.date(s.starredAt)}${s.date ? ` · item dated ${fmt.date(s.date)}` : ''}`), note),
                h('button', { class: 'btn sm', type: 'button', on: { click: () => { saveStars(stars().filter(x => x.id !== s.id)); draw(); } } }, 'Remove'));
            })));
        }
      };
      const io = h('textarea', { rows: 4, style: 'width:100%;font-family:monospace;font-size:13px', 'aria-label': 'Starred items as text' });
      const copy = h('button', { class: 'btn sm', type: 'button' }, 'Copy my stars');
      copy.addEventListener('click', async () => { io.value = JSON.stringify(stars()); try { await navigator.clipboard.writeText(io.value); copy.textContent = 'Copied'; } catch { io.select(); copy.textContent = 'Select and copy the text below'; } });
      const restore = h('button', { class: 'btn sm', type: 'button' }, 'Restore from text');
      restore.addEventListener('click', () => { try { const l = JSON.parse(io.value); if (Array.isArray(l)) { saveStars(l); draw(); restore.textContent = 'Restored'; } } catch { restore.textContent = 'That text is not a saved star list'; } });
      root.append(h('h1', {}, 'Starred'),
        h('p', { class: 'lede' }, 'Your shortlist to come back to. Stars are kept in this browser on this computer.'),
        box,
        h('details', {}, h('summary', {}, 'Back up or move your stars'), h('div', { class: 'row', style: 'margin-bottom:8px' }, copy, restore), io));
      draw();
    },
  });
})();
