/* Account: sign in with Google so your portfolio, watchlist, stars and screener settings follow you to any device. */
(function () {
  const T = Tickerman;
  const { h, page } = T;
  const SETUP = [
    ['GOOGLE_CLIENT_ID', 'In Google Cloud Console, create an OAuth client ID of type "Web application" and add your site address under "Authorized JavaScript origins". Put the client ID in Vercel as GOOGLE_CLIENT_ID.'],
    ['ALLOWED_EMAILS', 'In Vercel, add ALLOWED_EMAILS with your Google email. Only these emails can sign in.'],
    ['database (KV_REST_API_URL)', 'In Vercel, open Storage, create an Upstash Redis database on the free plan and connect it to this project. That adds the database settings for you.'],
  ];
  page({
    path: '/account', nav: 'account', title: 'Account',
    render(root) {
      root.append(h('h1', {}, 'Account'), h('p', { class: 'lede' }, 'Sign in with Google and your portfolio, watchlist, stars and screener settings are saved to your own database, so they are there next time on any device.'));
      const box = h('section', { class: 'panel' });
      root.append(box);
      const draw = () => {
        const a = T.account, cfg = a.cfg;
        box.replaceChildren();
        if (!cfg) { box.append(h('div', { class: 'spin' }, 'Checking…')); setTimeout(draw, 600); return; }
        if (a.email) {
          box.append(h('div', { class: 'panel-h' }, 'Signed in'),
            h('p', {}, 'Signed in as ', h('b', {}, a.email), '. ', h('span', { class: 'muted' }, a.status || '')),
            h('p', { class: 'small muted' }, 'Changes save automatically a second after you make them. Saved here: portfolio, watchlist, starred items, screener settings and "what changed" marks.'),
            h('button', { class: 'btn', type: 'button', on: { click: async () => { await T.signOut(); draw(); } } }, 'Sign out'),
            h('p', { class: 'small muted' }, 'Signing out keeps a copy in this browser; your saved copy stays in your database.'));
          return;
        }
        if (cfg.enabled && cfg.storage !== 'none') {
          const btn = h('div', { class: 'gbtn' });
          box.append(h('div', { class: 'panel-h' }, 'Sign in'), btn,
            h('p', { class: 'small muted' }, 'Anything already in this browser is added to your saved data the first time you sign in.'));
          T.googleButton(btn, draw);
          return;
        }
        box.append(h('div', { class: 'panel-h' }, 'Sign-in is not set up yet'),
          h('p', {}, 'Three free settings are needed in your Vercel project (then redeploy):'),
          h('ol', {}, SETUP.map(([k, text]) => h('li', { class: (cfg.missing || []).includes(k) ? '' : 'muted' }, h('b', {}, (cfg.missing || []).includes(k) ? 'Missing: ' : 'Done: '), text))),
          h('p', { class: 'small muted' }, 'Until then, everything is saved in this browser only.'));
      };
      draw();
    },
  });
})();
