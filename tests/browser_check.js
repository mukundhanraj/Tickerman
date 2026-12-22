// node tests/browser_check.js [shots_dir]   (with `python3 tests/test_app.py --serve` running)
// Opens every page of the site against fixture data and fails on script errors, broken text or phone overflow.
const { chromium } = require('playwright');
(async () => {
  const shots = process.argv[2];
  const b = await chromium.launch();
  const page = await b.newPage({ viewport: { width: 1280, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push('pageerror: ' + e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  const B = 'http://127.0.0.1:8765';
  const shot = async name => { if (shots) await page.screenshot({ path: `${shots}/${name}.png`, fullPage: true }); };
  async function visit(path, name, wait = 1800, act) {
    await page.goto(B + path); await page.waitForTimeout(wait);
    if (act) await act();
    const text = await page.innerText('main');
    for (const bad of ['failed to draw', 'No fixture', 'Traceback', 'undefined', 'NaN', '[object']) if (text.includes(bad)) { const i = text.indexOf(bad); errors.push(`${name}: shows "${bad}": ` + text.slice(Math.max(0, i - 100), i + 80).replace(/\n/g, ' ')); }
    if (/(^|\n)null(\n|$)/.test(text)) errors.push(`${name}: shows a stray "null"`);
    await shot(name);
  }
  await visit('/', 'home', 2000, async () => {
    await page.fill('.hero input.q', 'app'); await page.waitForTimeout(700);
    await page.keyboard.press('ArrowDown'); await page.keyboard.press('Enter'); await page.waitForTimeout(3000);
    if (!page.url().includes('/stock/AAPL')) errors.push('search did not open the stock page: ' + page.url());
    await page.click('text=+ Watchlist'); await page.goBack(); await page.waitForTimeout(2500);
  });
  // Enter on a company name opens its ticker, even before the suggestions arrive
  for (const pause of [900, 0]) {
    await page.goto(B + '/'); await page.waitForTimeout(1200);
    await page.fill('.hero input.q', 'nvidia'); await page.waitForTimeout(pause);
    await page.keyboard.press('Enter'); await page.waitForTimeout(1500);
    if (!page.url().endsWith('/stock/NVDA')) errors.push(`Enter on a name (after ${pause}ms) opened ${page.url()}`);
  }
  // a slow answer to an older search must not replace the newer one
  await page.goto(B + '/'); await page.waitForTimeout(1200);
  await page.route('**/api/sec/search?*q=mic*', async r => { await new Promise(ok => setTimeout(ok, 1500)); await r.continue(); });
  await page.fill('.hero input.q', 'mic'); await page.waitForTimeout(400);
  await page.fill('.hero input.q', 'nvidia'); await page.waitForTimeout(2200);
  const sugg = await page.innerText('.hero .ac');
  if (!sugg.includes('NVDA') || sugg.includes('MSFT')) errors.push('older search replaced the newer one: ' + sugg);
  await page.unroute('**/api/sec/search?*q=mic*');
  await page.fill('.hero input.q', 'zzzz'); await page.waitForTimeout(900);
  if (!/no .*match/i.test(await page.innerText('.hero .ac'))) errors.push('search says nothing when there is no match');
  await page.keyboard.press('Enter'); await page.waitForTimeout(400);
  if (page.url().includes('/stock/')) errors.push('Enter with no match left the page: ' + page.url());
  await page.route('**/api/sec/search?*', r => r.fulfill({ status: 502, contentType: 'application/json', body: '{"error":"x"}' }));
  await page.fill('.hero input.q', 'appl'); await page.waitForTimeout(900);
  if (!/could not/i.test(await page.innerText('.hero .ac'))) errors.push('search hides a failed lookup');
  await page.unroute('**/api/sec/search?*');
  for (let i = errors.length - 1; i >= 0; i--) if (errors[i].includes('502')) errors.splice(i, 1);   // the browser logs the failure we just faked
  await page.goto(B + '/stock/APPLE/technicals?x=1'); await page.waitForTimeout(3500);
  if (!page.url().endsWith('/stock/AAPL/technicals?x=1')) errors.push('a name in the address was not turned into its ticker: ' + page.url());
  // the screener's default filters hide most stocks, so looking one up by name must search all of them
  await page.goto(B + '/screener'); await page.waitForTimeout(3000);
  for (const [q, want] of [['AAPL', 'AAPL'], ['zzzz', 'Search all SEC']]) {
    await page.fill("input[aria-label='Filter by name']", q); await page.waitForTimeout(400);
    if (!(await page.innerText('main')).includes(want)) errors.push(`screener lookup of ${q} does not show ${want}`);
  }
  await page.fill("input[aria-label='Filter by name']", ''); await page.waitForTimeout(300);
  await visit('/stock/AAPL', 'stock-overview', 4000);
  for (const tab of ['score', 'financials', 'holdings', 'analysts', 'technicals', 'news', 'shorts', 'events', 'dcf']) await visit(`/stock/AAPL/${tab}`, `stock-${tab}`, 3500);
  await page.goto(B + '/stock/AAPL/events'); await page.waitForTimeout(2500);
  await page.click("button:text-is('Read the opening') >> nth=0"); await page.waitForTimeout(1200);
  if (!(await page.innerText('main')).includes('press release')) errors.push('8-K opening paragraph missing');
  await page.goto(B + '/stock/AAPL/financials'); await page.waitForTimeout(2500);
  await page.click("button:text-is('Statements')"); await page.click("button:text-is('Annual')"); await page.waitForTimeout(600);
  if (!(await page.innerText('main')).includes('Income statement')) errors.push('statements view missing');
  await shot('stock-statements');
  await page.click("button:text-is('Ratios')"); await page.waitForTimeout(600); await shot('stock-ratios');
  await page.goto(B + '/stock/AAPL/dcf'); await page.waitForTimeout(2500);
  const dcf = await page.innerText('main');
  if (!/fair value today/i.test(dcf) || !/\$\d/.test(await page.innerText('.dcf .grid'))) errors.push('DCF shows no result');
  if (!page.url().includes('?m=')) errors.push('DCF settings not in the address');
  await visit('/screener', 'screener', 3000, async () => { await page.click('text=Cash machines'); await page.waitForTimeout(400); await page.click("text=Quality at a fair price"); await page.waitForTimeout(400); });
  await visit('/compare?t=AAPL,MSFT', 'compare', 3500);
  await visit('/supply/AAPL', 'supply', 4000);
  if (!(await page.innerText('main')).includes('MSFT')) errors.push('supply chain shows no customer');
  await visit('/account', 'account', 1500);
  await visit('/markets', 'markets', 4000);
  if (!(await page.innerText('main')).includes('Bitcoin')) errors.push('markets page shows no crypto');
  await visit('/markets/curve', 'markets-curve', 3000);
  if (!(await page.innerText('main')).includes('10-year yield')) errors.push('yield curve missing');
  await visit('/quant?t=AAPL,MSFT,NVDA', 'quant', 4000);
  if (!(await page.innerText('main')).includes('Regression')) errors.push('quant regression missing');
  await visit('/politicians', 'politicians', 2500);
  const polHref = await page.getAttribute('main a[href^="/politician/"]', 'href').catch(() => null);
  if (!polHref) errors.push('politician list has no links'); else await visit(polHref, 'politician', 3500);
  if (polHref) for (const tb of ['Trades', 'Activity']) { await page.click(`main button:text-is("${tb}")`); await page.waitForTimeout(500); }
  await visit('/owners', 'owners', 2500);
  if (!(await page.innerText('main')).includes('Anthropic')) errors.push('owners page missing private stakes');
  for (const [name, path] of [['SPACE EXPLORATION TECHN CORP', '/stock/SPCX'], ['CME GROUP INC', '/stock/CME'], ['PLANET LABS PBC', '/stock/PL']]) {
    const href = await page.getAttribute(`.cell li a:text-is("${name}")`, 'href');
    if (href !== path) errors.push(`owners card: ${name} links to ${href}`);
  }
  if (await page.locator('.cell li:not(:has(a))').count()) errors.push('owners card has a holding without a link');
  const before = errors.length;
  await page.click('.cell li a:text-is("SPACE EXPLORATION TECHN CORP")'); await page.waitForTimeout(500);
  if (!page.url().endsWith('/stock/SPCX')) errors.push('clicking a holding opened ' + page.url());
  for (let i = errors.length - 1; i >= before; i--) if (/console:.*(404|502|400)/.test(errors[i])) errors.splice(i, 1);  // SPCX has no fixture data
  await visit('/owners/company/Anthropic', 'owners-company', 2000);
  if (!(await page.innerText('main')).includes('Amazon')) errors.push('who-owns page missing Amazon');
  await visit('/owners/investor/Microsoft', 'owners-investor', 2000);
  await visit('/owners/ipos', 'owners-ipos', 2500);
  await visit('/markets/crypto', 'markets-crypto', 3500);
  if (!(await page.innerText('main')).includes('Litecoin')) errors.push('crypto tab missing coins');
  await visit('/asset/BTC-USD', 'asset-btc', 3500);
  await visit('/calendar/economy', 'calendar-economy', 2500);
  if (!(await page.innerText('main')).includes('CPI inflation')) errors.push('economic calendar missing CPI');
  await visit('/calendar?week=2026-12-14', 'calendar', 2500);
  for (const tab of ['congress', 'investors', 'insiders']) await visit(`/smart/${tab}`, `smart-${tab}`, 3000);
  await page.goto(B + '/smart/investors'); await page.waitForTimeout(1500);
  await page.click('.cell.pick .muted >> nth=0'); await page.waitForTimeout(1500);
  if (!page.url().endsWith('/smart/investors/0000102909')) errors.push('investor card opened ' + page.url());
  if (!(await page.innerText('main')).includes('OLDCO INC')) errors.push('investor view missing sold-out positions');
  await page.click("button:has-text('Load 2 years')"); await page.waitForTimeout(1500);
  await visit('/smart/investors/0000102909', 'smart-investor', 2000);
  await page.click('.bars a:text-is("AAPL")'); await page.waitForTimeout(1500);
  if (!page.url().endsWith('/stock/AAPL')) errors.push('investor holding opened ' + page.url());
  await visit('/portfolio?add=AAPL', 'portfolio', 1500, async () => {
    await page.fill('input[aria-label=Shares]', '10'); await page.fill("input[aria-label='Cost per share']", '150');
    await page.click("button:text-is('Add')"); await page.waitForTimeout(2500);
  });
  if (!(await page.innerText('main')).includes('Allocation')) errors.push('portfolio did not add the holding');
  await shot('portfolio');
  await visit('/', 'home-after', 3500);
  await visit('/companies', 'companies', 2000, async () => { await page.fill('main input[type=search]', 'AAPL'); await page.click('button[type=submit]'); await page.waitForTimeout(2000); });
  await visit('/funds', 'funds', 1500, async () => { await page.click('text=Vanguard Group'); await page.waitForTimeout(2500);
    await page.fill("input[aria-label='Search fund managers']", 'steven cohen'); await page.click("button:text-is('Search')"); await page.waitForTimeout(1000); });
  if ((await page.locator("button:has-text('Steve Cohen')").count()) < 1) errors.push('fund search does not find Steve Cohen');
  await visit('/etfs', 'etfs', 1500, async () => { await page.click("button:text-is('SPY')"); await page.waitForTimeout(2000); });
  for (const s of ['countries', 'money', 'starred', 'data']) await visit('/' + s, s, 2500);
  await page.goto(B + '/#countries'); await page.waitForTimeout(1500);
  if (!page.url().endsWith('/countries')) errors.push('old #countries bookmark did not redirect: ' + page.url());
  // navigation, keyboard and forms
  const expect = (ok, msg) => { if (!ok) errors.push(msg); };
  await page.goto(B + '/markets/crypto'); await page.waitForTimeout(800);
  expect((await page.locator('#sidenav a[aria-current=page]').allInnerTexts()).join() === 'Crypto', 'the menu does not mark Crypto, and only Crypto, as the current page');
  await page.keyboard.press('/'); expect(await page.evaluate(() => document.activeElement.matches('#searchbox input')), 'the / key does not open search');
  await page.click('#sidenav a:has-text("Compare")'); await page.waitForTimeout(600);
  expect(await page.evaluate(() => document.activeElement.id === 'main'), 'focus does not move to the new page');
  await page.click('#sizer button >> nth=1'); expect(await page.evaluate(() => getComputedStyle(document.documentElement).fontSize) === '18px', 'larger text does not work');
  await page.click('#sizer button >> nth=0');
  await page.click('#theme-btn'); expect(await page.evaluate(() => document.documentElement.dataset.theme) === 'light', 'theme button does not work'); await page.click('#theme-btn');
  await page.goto(B + '/stock/AAPL'); await page.waitForTimeout(2500);
  await page.focus('.mult-g .term'); expect(/profit per share/.test(await page.innerText('#tip')), 'a finance term does not explain itself');
  await page.goto(B + '/screener'); await page.waitForTimeout(2000);
  await page.click("button:text-is('Quality at a fair price')");
  await page.fill("input[aria-label='Minimum Market cap']", '500M'); await page.waitForTimeout(300);
  expect(await page.evaluate(() => JSON.parse(localStorage.getItem('gains.screener')).filters[2][1]) === 5e8, 'the screener does not read 500M');
  await page.fill("input[aria-label='Minimum Market cap']", 'lots'); await page.waitForTimeout(200);
  expect(/not applied/i.test(await page.innerText('.filters')), 'a mistyped money filter gives no message');
  await page.click("button:text-is('Clear all filters'), button:text-is('Cash machines') >> nth=0"); await page.waitForTimeout(300);
  await page.fill("input[aria-label='Filter by name']", 'a'); await page.waitForTimeout(300); await page.click('.sortbtn >> nth=2'); await page.waitForTimeout(200);
  expect(await page.evaluate(() => document.activeElement.classList.contains('sortbtn')), 'sorting loses the keyboard position');
  await page.evaluate(() => { localStorage.setItem('gains.watchlist', '["AAPL","NVDA"]'); localStorage.setItem('gains.seen', '{"AAPL":{"score":1}}'); });
  await page.goto(B + '/'); await page.waitForTimeout(3000);
  expect(await page.evaluate(() => !!JSON.parse(localStorage.getItem('gains.seen')).NVDA), 'a stock added later is never tracked for changes');
  await page.evaluate(() => { localStorage.setItem('gains.watchlist', '["AAPL"]'); localStorage.removeItem('gains.screener'); });
  await page.goto(B + '/portfolio?add=MSFT'); await page.waitForTimeout(800); await page.click("button:text-is('Add')");
  expect(/how many shares/i.test(await page.innerText('.form-err')), 'adding a holding without shares gives no message');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(B + '/'); await page.waitForTimeout(800);
  await page.click('#menu-btn'); await page.waitForTimeout(400);
  expect(await page.isVisible('#sidenav a:has-text("ETFs")') && await page.evaluate(() => document.getElementById('maincol').inert), 'phone menu does not open');
  await page.keyboard.press('Escape'); await page.waitForTimeout(400);
  expect(!await page.isVisible('#sidenav a:has-text("ETFs")') && await page.evaluate(() => document.activeElement.id === 'menu-btn'), 'Escape does not close the phone menu');
  for (const p of ['/', '/stock/AAPL', '/stock/AAPL/score', '/stock/AAPL/financials', '/stock/AAPL/dcf', '/screener', '/calendar?week=2026-12-14', '/portfolio', '/countries', '/smart/investors', '/smart/investors/0000102909']) {
    await page.goto(B + p); await page.waitForTimeout(2800);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    if (wide > 2) errors.push(`${p} is ${wide}px wider than a phone`);
  }
  await page.goto(B + '/stock/AAPL'); await page.waitForTimeout(3500); await shot('phone-stock');
  await b.close();
  console.log(errors.length ? errors.join('\n') : 'BROWSER OK');
  process.exit(errors.length ? 1 : 0);
})();
