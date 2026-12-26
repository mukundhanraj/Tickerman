# Tickerman design rules

Version 3.0 (Dec 2026). Based on an audit with the UI UX Pro Max plugin: its "Financial Dashboard" palette, "Financial Trust" type pairing, and its accessibility, touch and navigation checklists.

## Who it is for
One long-term investor who is still learning. Every page should answer a plain question ("Is it cheap?", "Who is buying?") before it shows the detail.

## Rules
- **One menu.** Pages are listed once, in `MENU` in `web/core.js`, grouped by what you want to do. Phones get a bottom bar with four pages plus Menu. Don't add a second row of links to the top bar.
- **Color has one job.** Blue is for links, the current page and the main button. Green and red are only for gain/loss and good/bad. Amber is a warning or a middle score. Never use color alone: keep the sign, number or word next to it.
- **Chart lines** use `--c1` to `--c5`, never raw hex, so they stay apart from each other and from green/red in both themes.
- **Text** is IBM Plex Sans, 16px base, nothing under 12px. Sizes are in `rem`, so the text-size control and the browser setting work. No all-caps labels.
- **Finance terms** go through `Tickerman.term('P/E')`. The meaning lives in `web/ui.js`; write it in one or two plain sentences and say which direction is good.
- **Icons** come from `Tickerman.icon(name)` in `web/ui.js`. No emoji or symbol characters. An icon alone needs an `aria-label` on its button.
- **Inputs** have a visible label or, for search and filter rows, an `aria-label`. Say what is wrong next to the form and move focus there.
- **Empty states** say what happened and offer the next step.
- **Targets** are at least 44px tall for main controls and 36px for small ones.
- **Tables** made with `table()` turn into cards on phones: the first column is the heading.
- **Panel titles** are `h2` with class `panel-h`; go to `h3` inside a panel.

## Checks
- `node tests/contrast_check.js`: every color pair in both themes, WCAG AA.
- `node tests/browser_check.js`: every page, plus the menu, keyboard and phone width.
