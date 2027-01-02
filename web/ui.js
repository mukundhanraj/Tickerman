/* Icons and the plain-English glossary. Loaded before core.js, which exposes them as Tickerman.icon and Tickerman.term.
   Icons are 24x24 outlines drawn with currentColor; they are always decorative, so put text or an aria-label next to them. */
(function () {
  const P = {
    home: 'M3 11l9-7 9 7M5 10v10h5v-6h4v6h5V10',
    briefcase: 'M3 8h18v12H3zM9 8V5h6v3M3 13h18',
    star: 'M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9L3.5 9.7l5.9-.8z',
    chart: 'M3 4v16h18M7 15l4-5 3 3 5-7',
    sliders: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5v5M9 14.5v5',
    compare: 'M4 8h15M15 4l4 4-4 4M20 16H5M9 12l-4 4 4 4',
    network: 'M9 3h6v5H9zM3 16h6v5H3zM15 16h6v5h-6zM12 8v4M6 16v-4h12v4',
    file: 'M6 3h8l5 5v13H6zM14 3v5h5M9 13h7M9 17h5',
    rocket: 'M12 3c4 2.5 5.5 6.5 4.5 11h-9C6.5 9.5 8 5.5 12 3zM7.5 12L4 16l3.5 1M16.5 12l3.5 4-3.5 1M10 18l2 3 2-3M12 8.5v.5',
    trending: 'M3 17l6-6 4 4 8-9M15 6h6v6',
    coin: 'M12 3a9 9 0 100 18 9 9 0 000-18zM9.5 8H13a2 2 0 010 4H9.5zM9.5 12H14a2 2 0 010 4H9.5zM11 6.5V8M11 16v1.5',
    calendar: 'M4 6h16v15H4zM4 10.5h16M8 3v5M16 3v5',
    globe: 'M12 3a9 9 0 100 18 9 9 0 000-18zM3 12h18M12 3c3 2.5 4 5.5 4 9s-1 6.5-4 9c-3-2.5-4-5.5-4-9s1-6.5 4-9',
    money: 'M3 6h18v12H3zM12 9a3 3 0 100 6 3 3 0 000-6M6.5 12h.01M17.5 12h.01',
    users: 'M9 4.5a3.5 3.5 0 100 7 3.5 3.5 0 000-7M2.5 20c0-3.5 3-5.5 6.5-5.5s6.5 2 6.5 5.5M16 5a3.5 3.5 0 010 6.5M18 15c2.2.7 3.5 2.5 3.5 5',
    landmark: 'M3 9.5L12 4l9 5.5zM5 21h14M6 12.5V18M10 12.5V18M14 12.5V18M18 12.5V18',
    building: 'M5 21V4h9v17M14 9h5v12M3 21h18M8 8h3M8 12h3M8 16h3',
    wallet: 'M4 6h14v3M4 6v13h17V9H4M17 14h.01',
    layers: 'M12 3l9 5-9 5-9-5zM3 12.5l9 5 9-5M3 16.5l9 5 9-5',
    flask: 'M9 3h6M10 3v6L4.5 19.5c-.4.9 0 1.5 1 1.5h13c1 0 1.4-.6 1-1.5L14 9V3M7.5 15h9',
    database: 'M12 3c4.5 0 8 1.3 8 3s-3.5 3-8 3-8-1.3-8-3 3.5-3 8-3M4 6v12c0 1.7 3.5 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.5 3 8 3s8-1.3 8-3',
    search: 'M11 4a7 7 0 100 14 7 7 0 000-14M16 16l5 5',
    menu: 'M4 7h16M4 12h16M4 17h16', close: 'M6 6l12 12M18 6L6 18', chevron: 'M9 5l7 7-7 7',
    sun: 'M12 8a4 4 0 100 8 4 4 0 000-8M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M5 5l1.7 1.7M17.3 17.3L19 19M5 19l1.7-1.7M17.3 6.7L19 5',
    moon: 'M20 14.5A8.5 8.5 0 119.5 4a7 7 0 0010.5 10.5z',
    tag: 'M3 4h8l10 10-7 7L3 11zM7.5 8.5h.01', percent: 'M19 5L5 19M7.5 5a2.5 2.5 0 100 5 2.5 2.5 0 000-5M16.5 14a2.5 2.5 0 100 5 2.5 2.5 0 000-5',
    heart: 'M12 20.5C5 16 3 12.5 3 9a4.5 4.5 0 019-1.5A4.5 4.5 0 0121 9c0 3.5-2 7-9 11.5z',
    hand: 'M12 3v18M16.5 7c-1-1.5-2.5-2-4.5-2-2.5 0-4.5 1-4.5 3.3 0 4.7 9.5 2.3 9.5 7.2 0 2.3-2 3.5-5 3.5-2.3 0-4-.8-5-2.5',
  };
  function icon(name) {
    const NS = 'http://www.w3.org/2000/svg', s = document.createElementNS(NS, 'svg'), p = document.createElementNS(NS, 'path');
    s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', 'ico'); s.setAttribute('aria-hidden', 'true'); s.setAttribute('focusable', 'false');
    p.setAttribute('d', P[name] || P.file); s.append(p);
    return s;
  }

  // What each number means, in one or two plain sentences. Looked up by label, ignoring case, spaces and "(TTM)".
  const G = {
    'Market cap': 'What the whole company costs at today\'s share price: price × number of shares.',
    'P/E': 'Price divided by yearly profit per share. 20× means you pay $20 for each $1 of yearly profit. Lower is cheaper.',
    'P/E 5-yr median': 'The middle P/E of the last five years. Compare it with today\'s P/E to see if the stock is dearer than usual.',
    'EV/EBITDA': 'The company\'s full price including debt, divided by profit before interest, tax and write-downs. Lower is cheaper.',
    'P/OCF': 'Price compared with the cash the business brings in from operations. Lower is cheaper.',
    'P/FCF': 'Price compared with free cash flow, the cash left after running and investing in the business. Lower is cheaper.',
    'P/B': 'Price compared with the company\'s net assets on its books. Most useful for banks and insurers.',
    'P/S': 'Price compared with sales. Useful when a company has no profit yet.',
    'EPS': 'Earnings per share: yearly profit divided by the number of shares.',
    'EPS CAGR 3y': 'How fast profit per share grew on average each year over the last three years.',
    'PEG (3-yr)': 'P/E divided by yearly profit growth over three years. Around 1 or below suggests you are not overpaying for growth.',
    'PEG (5-yr)': 'P/E divided by yearly profit growth over five years. Around 1 or below suggests you are not overpaying for growth.',
    'Revenue growth': 'How much sales grew compared with a year earlier.',
    'EPS growth': 'How much profit per share grew compared with a year earlier.',
    'Revenue CAGR 3y': 'Average yearly sales growth over the last three years.',
    'FCF growth': 'How much free cash flow grew compared with a year earlier.',
    'FCF margin': 'The share of each sales dollar that ends up as free cash.',
    'Net margin': 'The share of each sales dollar that ends up as profit, after every cost.',
    'Gross margin': 'The share of each sales dollar left after the direct cost of making the product. High margins often mean pricing power.',
    'Operating margin': 'The share of each sales dollar left after the costs of running the business, before interest and tax.',
    'FCF yield': 'Free cash flow as a percentage of the company\'s price. Higher is cheaper.',
    'Dividend yield': 'Yearly dividends as a percentage of the share price.',
    'Shareholder yield': 'Dividends plus share buybacks, as a percentage of the company\'s price.',
    'Dividend/share': 'Cash paid out per share over the last twelve months.',
    'FCF payout': 'The share of free cash flow paid out as dividends. Above 100% can\'t last.',
    'Payout ratio': 'The share of profit paid out as dividends. Above 100% can\'t last.',
    'Dividend growth': 'How much the yearly dividend grew.',
    'ROE': 'Return on equity: yearly profit compared with the owners\' money in the business. Heavy debt can inflate it.',
    'ROA': 'Return on assets: yearly profit compared with everything the company owns.',
    'ROIC': 'Return on invested capital: profit compared with all the money put in, including debt. Above about 15% is strong.',
    'ROCE': 'Return on capital employed: operating profit compared with long-term money in the business.',
    'Debt/equity': 'Debt compared with the owners\' money. 1× means as much debt as equity. Lower is safer.',
    'Current ratio': 'What the company can turn into cash within a year, compared with bills due within a year. Above 1 is safer.',
    'Interest coverage': 'How many times over operating profit covers the interest bill. Below about 2 is a warning sign.',
    'Stock pay/revenue': 'Pay given to staff in shares, compared with sales. High numbers dilute shareholders.',
    'Operating cash flow margin': 'The share of each sales dollar that turns into cash from running the business.',
    'EBITDA margin': 'Profit before interest, tax and write-downs, as a share of sales.',
    'Book value growth': 'How much the company\'s net assets grew compared with a year earlier.',
    'Asset turnover': 'Sales for each dollar of assets. Higher means the company uses what it owns more fully.',
    'Receivables turnover': 'How many times a year customers pay their bills. Higher means cash comes in faster.',
    'Inventory turnover': 'How many times a year the stock on the shelves is sold. Higher usually means less waste.',
    'Capex/revenue': 'Spending on buildings and equipment, compared with sales. Lower leaves more cash free.',
    'Quick ratio': 'Like the current ratio, but without inventory. Above 1 is safer.',
    'Cash ratio': 'Cash in hand compared with bills due within a year.',
    'Equity ratio': 'The share of the company paid for by its owners instead of by debt. Higher is safer.',
    'Assets/liabilities': 'What the company owns compared with everything it owes. Higher is safer.',
    'Liabilities/equity': 'Everything the company owes compared with the owners\' money. Lower is safer.',
    'Debt/EBITDA': 'Roughly how many years of operating profit it would take to repay the debt. Below about 3 is comfortable.',
    'Buyback yield': 'Shares bought back in a year, as a percentage of the company\'s price.',
    'Cash conversion': 'How much of the reported profit shows up as cash. Around 1 or above is healthy.',
  };
  const norm = s => String(s).toLowerCase().replace(/\(ttm\)/, '').replace(/\s+/g, '');
  const SAME = { 'Free cash flow margin': 'FCF margin', 'Free cash flow growth': 'FCF growth', 'Return on equity': 'ROE', 'Return on assets': 'ROA', 'Return on invested capital': 'ROIC',
    'Return on capital employed': 'ROCE', 'Price / operating cash flow': 'P/OCF', 'Price / free cash flow': 'P/FCF', 'Price / sales': 'P/S', 'Price / book': 'P/B',
    'Payout ratio (net income)': 'Payout ratio', 'Payout ratio (free cash flow)': 'FCF payout', 'Cash conversion (OCF / net income)': 'Cash conversion' };
  for (const [k, v] of Object.entries(SAME)) G[k] = G[v];
  const GN = Object.fromEntries(Object.entries(G).map(([k, v]) => [norm(k), v]));
  window.TickermanUI = { icon, meaning: label => GN[norm(label)] };
})();
