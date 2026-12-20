/* Data & setup: every free source the app uses, how fresh each is, and how to extend the app. */
(function () {
  const { h, load, table, api } = Tickerman;
  const SOURCES = [
    ['SEC EDGAR filings (10-K, 10-Q, 8-K, S-1, 424B4)', 'Minutes after filing', 'Companies', 'https://www.sec.gov/edgar/search/'],
    ['SEC XBRL company facts', 'Each 10-K / 10-Q', 'Health score and 15-year history', 'https://www.sec.gov/search-filings/edgar-application-programming-interfaces'],
    ['SEC Form 4 (insider trades)', 'Within 2 business days of the trade', 'Funds & insiders', 'https://www.sec.gov/edgar/search/'],
    ['SEC 13F-HR (institutional holdings)', 'Quarterly, up to 45 days after quarter end', 'Funds & insiders', 'https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets'],
    ['SEC N-PORT (fund holdings)', 'Quarterly, published 60 days after quarter end', 'ETFs', 'https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets'],
    ['FRED (St. Louis Fed)', 'Same day as each official release', 'Countries: US', 'https://fred.stlouisfed.org/'],
    ['IMF World Economic Outlook', 'April and October, with 5-year forecasts', 'Countries', 'https://www.imf.org/external/datamapper/'],
    ['World Bank Open Data', 'Yearly, since 1960', 'Countries', 'https://data.worldbank.org/'],
    ['Federal Register', 'Daily', 'Countries: US decisions', 'https://www.federalregister.gov/'],
    ['RBI and PIB press feeds', 'As published', 'Countries: India decisions', 'https://www.rbi.org.in/'],
    ['Census retail sales and BEA spending (via FRED)', 'Monthly', 'Countries: US consumer spending', 'https://www.census.gov/retail/'],
    ['NPCI UPI merchant categories', 'Monthly, added by hand (no public API)', 'Countries: India consumer spending', 'https://www.npci.org.in/what-we-do/upi/upi-ecosystem-statistics'],
    ['USAspending.gov', 'Daily', 'Where money is moving', 'https://www.usaspending.gov/'],
    ['Grants.gov', 'Daily', 'Where money is moving (upcoming money)', 'https://www.grants.gov/'],
  ];

  Tickerman.section({
    id: 'data', title: 'Data & setup', order: 90,
    render(root) {
      const ai = h('div');
      if (Tickerman.live) api('ai/status', {}).then(s => ai.append(h('p', { class: s.available ? 'good' : 'watch' }, s.available ? `AI summaries are on (model ${s.model}).` : `AI summaries are off. ${s.how}`))).catch(() => {});
      root.append(h('h1', {}, 'Data & setup'),
        h('p', { class: 'lede' }, 'Every number comes from a free public source. "Live" means the app re-checks while it is open; how new the data can be depends on when each source publishes.'),
        ai,
        table([{ label: 'Source', get: r => h('a', { href: r[3] }, r[0]) }, { label: 'How fresh', get: r => r[1] }, { label: 'Used in', get: r => r[2] }], SOURCES),
        h('h2', {}, 'Adding to the app'),
        h('ul', {},
          h('li', {}, 'A new data source: copy sources/_template.py, register routes with @route, restart.'),
          h('li', {}, 'A new section: copy any file in web/sections/, change its id and title, add one <script> line to web/index.html.'),
          h('li', {}, 'More funds or ETFs: add a line to data/funds.json or data/etfs.json.'),
          h('li', {}, 'A new technology: add an entry to data/technologies.json.'),
          h('li', {}, 'A new month of UPI data: add a CSV to data/upi_mcc/ (see the README there).')),
        h('p', { class: 'small muted' }, 'Not investment advice. Figures can be revised by their publishers.'));
    },
  });
})();
