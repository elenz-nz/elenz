// The site in real browsers (playwright.config.js). They use the data bundled with the build, not the live site, so a
// pull request can still merge while the live site or its data is down (when a fix may be needed most).
//
// Each test comes from a fault that reached the live site on 2 Nov 2026: charts hidden after a click between pages
// (Chrome), then the desktop layout on phones. A refresh hid the first, so these go through the site's own links.
import { test as base, expect } from '@playwright/test';
import { OK_ERRORS, WEBKIT_CANCELLED } from './errors.js';
import { watchCsp } from './csp.js';

// any uncaught error in the page fails the test, but for the cancelled loads in ./errors.js, which aren't faults. The
// analytics scripts are blocked so the tests reach nothing outside the build. Each page gets the Content-Security-Policy
// _headers gives it, and anything that policy blocks fails the test too (./csp.js).
const test = base.extend({
  page: async ({ page, browserName }, use) => {
    const errors = [];
    const ignore = browserName === 'webkit' ? WEBKIT_CANCELLED : OK_ERRORS;
    await page.route(/cloudflareinsights\.com|umami\.is/, (r) => r.fulfill({ status: 200, contentType: 'text/javascript', body: '' }));
    page.on('pageerror', (e) => { if (!ignore.test(e.message)) errors.push(e.message); });
    const blocked = await watchCsp(page);
    await use(page);
    expect(errors, 'uncaught errors in the page').toEqual([]);
    expect(blocked, 'loads the Content-Security-Policy blocked').toEqual([]);
  },
});

const isPhone = (testInfo) => testInfo.project.name.startsWith('phone');
// empty when the page fits the screen; otherwise by how much, and the path down to what causes it, found by hiding each
// element in turn (text and ::before strips have no box of their own to look at)
const sticksOut = () => {
  const root = document.documentElement, over = () => root.scrollWidth - root.clientWidth;
  const before = over();
  if (before <= 0) return '';
  const fitsWithout = (e) => { const d = e.style.getPropertyValue('display'); e.style.setProperty('display', 'none', 'important'); const fits = over() <= 0; e.style.removeProperty('display'); if (d) e.style.setProperty('display', d); return fits; };
  const path = [];
  for (let node = document.body; node;) {
    node = [...node.children].find(fitsWithout);
    if (node) path.push(`${node.tagName.toLowerCase()}${node.id ? '#' + node.id : ''}.${String(node.className.baseVal ?? node.className).split(' ')[0]}`);
  }
  const last = path.length ? document.querySelector(path.at(-1).replace(/\.$/, '')) : null;
  return `${before}px: ${path.join(' > ')} "${(last?.textContent ?? '').trim().slice(0, 60)}"`;
};

// what each page must show once it has loaded; the data-free parts only, so none of this waits on history files
const SHOWS = {
  '/now': ['.kpis', '.below', '.map-panel', '.mix-panel'],
  '/tracker': ['.toolbar', '.layout', '#cv-gen', '.lower'],
  '/tracker/prices': ['.toolbar', '.layout', '.p-row'],
  '/': ['.pages-list .window'],
};
const expectShown = async (page, path) => {
  for (const s of SHOWS[path]) await expect(page.locator(s).first(), `${path} shows ${s}`).toBeVisible();
};
// the rule that hides things with JavaScript off must never apply while JavaScript is on
const expectJsOnlyShown = async (page) => {
  const hidden = await page.locator('.js-only').evaluateAll((els) => els.filter((e) => getComputedStyle(e).display === 'none').map((e) => e.className));
  expect(hidden, 'js-only elements hidden with JavaScript on').toEqual([]);
};

test('clicking between pages shows each page in full', async ({ page }) => {
  await page.goto('/about');
  const go = async (href, path) => {
    await page.locator(`nav.pages a[href="${href}"], nav.pages a[href^="${href}?"]`).first().click();
    await expect(page).toHaveURL(new RegExp(`${path}(\\?|$)`));
    await expectShown(page, path);
    await expectJsOnlyShown(page);
  };
  await go('/now', '/now');
  await go('/tracker', '/tracker');
  await page.locator('a[href^="/tracker/prices"]').first().click();
  await expect(page).toHaveURL(/\/tracker\/prices/);
  await expectShown(page, '/tracker/prices');
  await expectJsOnlyShown(page);
  await go('/now', '/now');
  await page.locator('a.brand svg').first().click();   // the whole logo is the link (SITE-01)
  await expect(page).toHaveURL(/\/$/);
  await expectShown(page, '/');
  await expectJsOnlyShown(page);
});

test('the generation chart draws after a click from another page', async ({ page }) => {
  await page.goto('/about');
  await page.locator('nav.pages a[href^="/tracker"]').first().click();
  await expect(page.locator('#cv-gen')).toBeVisible();
  await expect.poll(() => page.locator('#cv-gen').evaluate((c) => {
    if (!c.width || !c.height) return 0;
    const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
    let n = 0; for (let i = 3; i < d.length; i += 400) if (d[i]) n++;
    return n;
  })).toBeGreaterThan(50);
});

for (const path of Object.keys(SHOWS)) {
  test(`${path} shows in full on a direct visit and a refresh`, async ({ page }) => {
    await page.goto(path);
    await expectShown(page, path);
    await page.reload();
    await expectShown(page, path);
    await expectJsOnlyShown(page);
  });
}

// each page's one heading says what it shows, and the title the page sets once it runs is the one it was built with,
// so search, link previews and the browser tab all read the same (design decision, 3 Dec 2026). The tracker tabs at
// 320 px are covered by "fits a 320 px screen" below.
const HEADINGS = {
  '/': "Elenz: New Zealand's electricity, live",
  '/now': "New Zealand's electricity, right now",
  '/tracker': 'New Zealand electricity generation, live and since 1997',
  '/tracker/prices': 'Live New Zealand wholesale electricity prices',
};
for (const [path, h1] of Object.entries(HEADINGS)) {
  test(`${path} has one h1 that says what it shows, and keeps its title`, async ({ page }) => {
    const res = await page.goto(path);
    const built = (await res.text()).match(/<title>([^<]*)<\/title>/)[1].replaceAll('&#39;', "'");
    await expect(page.locator('h1')).toHaveCount(1);
    await expect(page.locator('h1')).toHaveText(h1);
    await expect(page.locator('h1')).toBeVisible();
    if (path.startsWith('/tracker')) await expect(page.locator('#mix-body tr, .cap-card .empty, .cap-card svg').first()).toBeAttached();
    await page.waitForTimeout(500);
    expect(await page.title()).toBe(built);
  });
}

// the live week's embedded solar with no estimate (null: daylight with no irradiance, design decision 13 Nov 2026): the
// last hour of the bundled tracker.json blanked as the live job writes it; the pages say "No estimate" and draw a gap
const withoutRoof = async (page, n = 12) => {
  await page.route(/\/data\/tracker\.json/, async (r) => {
    const D = await (await r.fetch()).json();
    for (const isl of ['NI', 'SI']) for (const k of ['roof', 'roofU', 'underlying']) if (D[isl][k]) for (let j = D.N - n; j < D.N; j++) D[isl][k][j] = null;
    await r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(D) });
  });
};
test('with no embedded solar estimate, Now says so rather than show zero', async ({ page }) => {
  await withoutRoof(page);
  await page.goto('/now');
  const tile = (name) => page.locator('.kpi', { has: page.locator('.k-lbl', { hasText: name }) });
  await expect(tile('Embedded solar').locator('.k-val')).toHaveText('No estimate');
  await expect(tile('Renewable share').locator('.k-val')).toHaveText('No estimate');
  await expect(tile('Emissions intensity').locator('.k-val')).toHaveText('No estimate');
});
test('with no embedded solar estimate, the tracker draws and says how long it lacks one', async ({ page }) => {
  await withoutRoof(page);
  await page.goto('/tracker');
  await expect(page.locator('#sum-sub')).toContainText('embedded solar missing for 1 h');
  await expect(page.locator('#sys')).toContainText('Renewable share');
});
// "No estimate" in the summary's table mustn't make the page jump as the cursor crosses the gap
test('crossing the gap leaves the page where it was', async ({ page }, testInfo) => {
  test.skip(isPhone(testInfo), 'a mouse hover');
  await withoutRoof(page, 144);   // the last 12 hours
  await page.goto('/tracker');
  await expect(page.locator('#sum-sub')).toContainText('embedded solar missing');
  const cv = page.locator('#cv-gen'), b = await cv.boundingBox();
  const below = async (f) => {
    await page.mouse.move(b.x + b.width * f, b.y + b.height / 2);
    await expect(page.locator('#sum-sub')).toContainText('TP');
    // where the cards below start, and the height of every row in the summary's table
    return page.evaluate(() => [document.querySelector('.lower').getBoundingClientRect().top + scrollY,
      ...[...document.querySelectorAll('#summary tr')].map((r) => Math.round(r.getBoundingClientRect().height))]);
  };
  const out = await below(0.3), gap = await below(0.85);
  await expect(page.locator('#sum-sub')).toContainText('no embedded solar estimate');
  expect(gap).toEqual(out);
});

// a finger that lands on the map and then scrolls the page leaves no pointerleave, so a mouse can't show this fault (a
// real mouse clears the tooltip anyway): the pointer event is sent to the cell directly, with nothing there to leave
test('a heat map tooltip clears when the page scrolls', async ({ page }) => {
  await page.goto('/tracker/prices');
  const cell = page.locator('.hm .c').nth(40);
  await cell.scrollIntoViewIfNeeded();
  await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));   // that scroll has landed
  await cell.dispatchEvent('pointermove', { bubbles: true, clientX: 120, clientY: 200 });
  await expect(page.locator('.hm-tip')).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, window.scrollY > 100 ? 0 : 200));
  await expect(page.locator('.hm-tip')).toHaveCount(0);
});

// SvelteKit's own router can't decode this address and stops there (an uncaught URIError, so `base`, not `test`), which
// leaves the page as prerendered: it must still read properly and its links must still work.
base('a badly encoded address shows the not-found page', async ({ page }) => {
  await page.route(/cloudflareinsights\.com|umami\.is/, (r) => r.fulfill({ status: 200, contentType: 'text/javascript', body: '' }));
  await page.route('**/records/bad%E0%A4%A', (r) => r.fulfill({ path: 'build/404.html', status: 404, contentType: 'text/html' }));
  await page.goto('/records/bad%E0%A4%A');
  await expect(page.getByRole('heading', { name: /can’t find that page/ })).toBeVisible();
  await page.locator('main a[href="/methods"], a[href="/methods"]').first().click();
  await expect(page).toHaveURL(/\/methods$/);
});

// Space is held for what the data fills in (.waiting), so a slow connection doesn't move the page under the reader (seen
// in the analytics, 3 Nov 2026: Prices scored 0.31 to 0.66 on every load). Tablet width, where the Generation tab's list
// sits above the lower charts. Only Chromium reports layout shifts.
test.describe('while the data loads', () => {
  test.use({ viewport: { width: 820, height: 1180 } });
  for (const path of ['/tracker', '/tracker/prices']) {
    test(`${path} stays where it is`, async ({ page }, testInfo) => {
      test.skip(testInfo.project.name !== 'chromium', 'Chromium on a computer only');
      await page.addInitScript(() => {
        window.shifts = 0;
        new PerformanceObserver((l) => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.shifts += e.value; }).observe({ type: 'layout-shift', buffered: true });
      });
      await page.route(/\/data\/tracker\.json/, async (r) => { await new Promise((ok) => setTimeout(ok, 500)); await r.fallback(); });
      await page.goto(path);
      await expect(page.locator('.mix tbody tr').first()).toBeVisible();
      await page.waitForTimeout(700);
      expect(await page.evaluate(() => window.shifts)).toBeLessThan(0.1);
    });
  }
});

test('a method page keeps its calculations behind a button', async ({ page }) => {
  await page.goto('/methods/hvdc');
  const button = page.getByText('Show calculations');
  const formula = page.locator('.calc .formula').first();
  await expect(formula).toBeHidden();
  await button.click();
  await expect(formula).toBeVisible();
  await page.getByText('Hide calculations').click();
  await expect(formula).toBeHidden();
});

test('All offers no daily interval on the Prices tab', async ({ page }) => {
  await page.goto('/tracker/prices');
  await page.locator('[aria-labelledby="p-lb-range"] button', { hasText: 'ALL' }).click();
  await expect(page.locator('[aria-labelledby="p-lb-int"] button')).toHaveText(['Week', 'Month']);
});

test('an ⓘ opens the note it points to, after the page has hydrated', async ({ page }) => {
  await page.goto('/tracker');
  await expectShown(page, '/tracker');
  const tip = page.locator('button.info-tip').first();
  await tip.click();
  await expect(tip).toHaveAttribute('aria-expanded', 'true');
  const id = await tip.getAttribute('aria-controls');
  await expect(page.locator(`[id="${id}"]`)).toBeVisible();
});

for (const path of ['/now', '/tracker', '/tracker/prices']) {
  test(`${path}: the status button is last on its line and opens its panel (TRK-01)`, async ({ page }) => {
    await page.goto(path);
    const pill = page.locator('.status .pill');
    await expect(pill).toBeEnabled();
    const others = page.locator('.status > :is(button, .dl-wrap, .share-wrap):not(.pill)');
    const right = (l) => l.evaluate((e) => e.getBoundingClientRect().right);
    for (const b of await others.all()) if (await b.isVisible()) expect(await right(b)).toBeLessThan(await right(pill));
    const panel = page.locator('.info-pop[aria-label="About this data"]');
    await expect(panel).toBeHidden();
    await pill.click();
    await expect(panel).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(panel).toBeHidden();
  });
}

for (const path of ['/tracker', '/tracker/prices']) {
  test(`${path}: Reset asks first, and Cancel leaves the view alone`, async ({ page }) => {
    await page.goto(`${path}?range=7d`);
    const ask = page.locator('.rs-pop');
    await expect(ask).toBeHidden();
    await page.locator('.status .reset-btn').click();
    await expect(ask).toContainText('Reset all charts?');
    await page.locator('.rs-no').click();
    await expect(ask).toBeHidden();
    await expect(page).toHaveURL(/range=7d/);
    await page.locator('.status .reset-btn').click();
    await page.keyboard.press('Escape');
    await expect(ask).toBeHidden();
    await page.locator('.status .reset-btn').click();
    await page.locator('.rs-yes').click();
    await expect(page).not.toHaveURL(/range=7d/);
  });

  test(`${path}: Reset is out on the tabs line (TRK-01)`, async ({ page }) => {
    await page.goto(path);
    await expect(page.locator('.status .reset-btn')).toBeVisible();
  });
}

// drags a slider part by dx with the mouse, a step at a time
async function slide(page, part, dx) {
  const b = await page.locator(part).first().boundingBox();
  const x = b.x + b.width / 2, y = b.y + b.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  for (let i = 1; i <= 8; i++) await page.mouse.move(x + (dx * i) / 8, y);
  await page.mouse.up();
}

for (const path of ['/tracker?range=3d', '/tracker/prices?range=3d']) {
  test.describe(`${path}: the time slider (TRK-12)`, () => {
    test.beforeEach(({}, testInfo) => test.skip(isPhone(testInfo), 'dragged with a mouse'));

    test('a tap on its window moves nothing', async ({ page }) => {
      await page.goto(path);
      const thumb = page.locator('.ts-thumb');
      await expect(thumb).toHaveAttribute('aria-valuetext', /./);
      await thumb.click();
      await page.waitForTimeout(300);
      await expect(page).not.toHaveURL(/end=|zoom=/);
    });

    test('its window glides, keeps its range, and comes back to the newest data', async ({ page }) => {
      await page.goto(path);
      await expect(page.locator('.ts-thumb')).toHaveAttribute('aria-valuetext', /./);
      await slide(page, '.ts-thumb', -60);
      await expect(page).toHaveURL(/zoom=\d{4}-\d\d-\d\dT\d\d:\d\d/);
      await expect(page).toHaveURL(/range=3d/);
      await expect(page.locator('.zoom-chip:not([hidden]):has-text("Reset zoom")')).toHaveCount(0);   // moved, not zoomed
      await slide(page, '.ts-thumb', 400);   // past the track's end, but inside the window: Firefox here loses a press let go outside it
      await expect(page).not.toHaveURL(/end=|zoom=/);
    });

    test('letting go while the mouse is still moving ends the drag', async ({ page }) => {
      await page.goto(path);
      const thumb = page.locator('.ts-thumb'), slider = page.locator('.tslider');
      await expect(thumb).toHaveAttribute('aria-valuetext', /./);
      const b = await thumb.boundingBox(), x = b.x + b.width / 2, y = b.y + b.height / 2;
      await page.mouse.move(x, y);
      await page.mouse.down();
      for (let i = 1; i <= 6; i++) await page.mouse.move(x - i * 8, y);
      await page.mouse.up();
      for (let i = 7; i <= 12; i++) await page.mouse.move(x - i * 8, y);   // still moving as it lets go
      await expect(slider).not.toHaveClass(/sliding/);
      const where = await thumb.getAttribute('aria-valuetext');
      await page.mouse.move(x - 200, y + 200);   // off the slider, and back on it: it no longer follows
      await page.mouse.move(x - 120, y);
      await page.waitForTimeout(200);
      await expect(thumb).toHaveAttribute('aria-valuetext', where);
    });

    test('its window has a fixed length: no ends to drag', async ({ page }) => {
      await page.goto(path);
      await expect(page.locator('.ts-thumb')).toHaveAttribute('aria-valuetext', /./);
      await expect(page.locator('.ts-thumb')).toHaveCount(1);
      await expect(page.locator('.tslider [role="slider"]')).toHaveCount(1);
    });
  });
}

for (const [path, menu, date] of [['/tracker', '#span-menu', '#in-date'], ['/tracker/prices', '#p-span-menu', '#p-date']]) {
  test(`${path}: the zoom menu starts at 3 hours, and the calendar holds the time`, async ({ page }, info) => {
    test.skip(info.project.name.includes('phone'), 'the same on a phone, with a mouse here');
    await page.goto(path);
    await expect(page.locator(date).locator('.dp-txt')).not.toBeEmpty();
    await page.locator('.span-btn').click();
    await expect(page.locator(`${menu} .span-hd`)).toHaveText('Zoom');
    await expect(page.locator(`${menu} button`).first()).toHaveText('3 hours');
    await page.locator(`${menu} button`).first().click();
    await expect(page).toHaveURL(/zoom=3h/);
    await expect(page.locator('time-pick')).toHaveCount(0);
    await expect(page.locator(date).locator('button')).toHaveAttribute('title', /^Ends at \d+:\d\d [ap]m/);

    await page.locator(date).locator('button').click();
    await page.locator('.dp-time').click();
    const was = page.url();
    await page.locator('.tp-h').nth(1).click();          // an hour only marks itself
    await expect(page.locator('.tp-h.sel')).toHaveText('1 am');
    expect(page.url()).toBe(was);
    await page.locator('.tp-m').nth(6).click();          // the minutes apply it
    await expect(page.locator('.dp-pop')).toHaveCount(0);
    await expect(page).toHaveURL(/zoom=[^&]*T01%3A30|zoom=[^&]*T01:30/);
  });
}

for (const [path, width] of [['/tracker?range=3d', 360], ['/tracker?range=3d', 412], ['/tracker/prices?range=3d', 320], ['/tracker/prices?range=3d', 390]]) {
  test(`${path} at ${width} px: the bar keeps its height and the date stays put through a slide`, async ({ page }, info) => {
    test.skip(info.project.name.includes('phone'), 'set by width, with a mouse here');
    await page.setViewportSize({ width, height: 800 });
    await page.goto(path);
    const thumb = page.locator('.ts-thumb'), bar = page.locator('.toolbar'), date = page.locator('date-pick button');
    await expect(thumb).toHaveAttribute('aria-valuetext', /./);
    const h = (await bar.boundingBox()).height, x0 = (await date.boundingBox()).x;
    const b = await thumb.boundingBox(), x = b.x + b.width / 2, y = b.y + b.height / 2;
    await page.mouse.move(x, y);
    await page.mouse.down();
    for (let i = 1; i <= 8; i++) {
      await page.mouse.move(x - i * 5, y);
      await page.waitForTimeout(60);
      expect((await bar.boundingBox()).height).toBe(h);
      expect((await date.boundingBox()).x).toBe(x0);
    }
    await page.mouse.up();
  });
}

test('on the 3-hour zoom the forward arrow comes back after a step back (ZM-04)', async ({ page }, testInfo) => {
  test.skip(isPhone(testInfo), 'the 1D menu is covered by the zoom tests');
  await page.goto('/tracker?zoom=3h');
  await expect(page.locator('#tb-next')).toBeDisabled();
  await page.locator('#tb-prev').click();
  await expect(page).toHaveURL(/zoom=\d/);
  await expect(page.locator('#tb-next')).toBeEnabled();
  await page.locator('#tb-next').click();
  await expect(page).toHaveURL(/zoom=3h/);
  await expect(page.locator('#tb-next')).toBeDisabled();
});

test('a site picked from far down the list goes back up to the chart (GRP-03)', async ({ page }) => {
  await page.goto('/tracker?by=site');
  await expect(page.locator('#summary .sec-btn').first()).toBeVisible();
  await page.evaluate(() => document.querySelectorAll('#summary tr.sec[aria-expanded="false"] .sec-btn').forEach((b) => b.click()));
  const last = page.locator('#summary tr:not([hidden]) .drill').last();
  await last.scrollIntoViewIfNeeded();
  await last.click();
  await expect.poll(() => page.evaluate(() => document.getElementById('charts').getBoundingClientRect().top)).toBeLessThan(200);
  await expect.poll(() => page.evaluate(() => document.getElementById('charts').getBoundingClientRect().top)).toBeGreaterThan(-5);
});

// plant pages (public since 23 Nov 2026, PLANTS_PUBLIC): the history file comes from the history job, so the tests hand them a small
// one (two years of Manapōuri, the newest month running)
const PLANT_MONTHS = Array.from({ length: 34 }, (_, k) => `${2024 + Math.floor(k / 12)}-${String((k % 12) + 1).padStart(2, '0')}`);
const PLANT_HISTORY = { v: 1, months: PLANT_MONTHS, src: 'm'.repeat(33) + 'd', end: Date.UTC(2026, 9, 15, 11), left: 0,
  plants: { 'Manapōuri': { i: 0, g: PLANT_MONTHS.map((m, k) => 400000 + 5000 * k) } } };

test.describe('plant pages', () => {
  test.beforeEach(async ({ page }) => {
    await page.route('**/data/history/plants.json', (r) => r.fulfill({ contentType: 'application/json', body: JSON.stringify(PLANT_HISTORY) }));
  });

  test('Plants is in the menu, and Now\'s generator list links to the plant index', async ({ page }) => {
    await page.goto('/now');
    const nav = page.getByRole('navigation', { name: 'Pages' });
    await expect(nav.getByRole('link', { name: 'Plants' })).toHaveAttribute('href', '/plants');
    const link = page.locator('.gens a.g-plants');
    await expect(link).toHaveAttribute('href', '/plants');
    await expect(page.locator('.gtab a.g-page')).toHaveCount(0);   // no link beside each plant (test report, 23 Nov 2026: too busy)
    await link.click();
    await expect(page).toHaveURL(/\/plants$/);
    await expect(page.locator('h1')).toHaveText('Plants');
  });

  test('the plant index opens Kawerau (Onepu) with a click (a client-side navigation; its aerial views once shared a key and stopped the page)', async ({ page }) => {
    const errors = [];
    page.on('console', (m) => { if (m.type() === 'error' && /svelte\.dev\/e\//.test(m.text())) errors.push(m.text().slice(0, 200)); });
    await page.goto('/plants?q=onepu');
    await page.locator('.tbl tbody a', { hasText: 'Kawerau (Onepu)' }).click();   // a client-side navigation
    await expect(page.locator('h1')).toHaveText('Kawerau (Onepu)');
    await expect(page.locator('.photo .loc img')).toHaveAttribute('src', '/plants/aerial/kawerau-onepu-close.webp');   // its chosen view (the team, 23 Nov 2026)
    expect(errors).toEqual([]);
  });

  test('a plant page\'s breadcrumb links back to the index, filtered to its fuel, and its sources open in new tabs', async ({ page }) => {
    await page.goto('/plants/manapouri');
    const crumb = page.locator('.crumb');
    await expect(crumb.getByRole('link', { name: 'Plants' })).toHaveAttribute('href', '/plants');
    await expect(crumb.getByRole('link', { name: 'Hydro' })).toHaveAttribute('href', '/plants?fuel=hydro');
    const ext = page.locator('#sources a[href^="http"]');
    expect(await ext.count()).toBeGreaterThan(0);
    for (const a of await ext.all()) { await expect(a).toHaveAttribute('target', '_blank'); await expect(a).toHaveAttribute('rel', /noopener/); }
  });

  test('a plant page shows its live output, history and capacity, and is open to search', async ({ page }) => {
    await page.goto('/plants/manapouri');
    await expect(page.locator('h1')).toHaveText('Manapōuri');
    await expect(page.locator('meta[name="robots"]')).toHaveCount(0);   // no noindex once PLANTS_PUBLIC is true
    await expect(page.locator('.now .big .num')).toHaveText(/^\d/);
    await expect(page.locator('section[aria-labelledby="hist-h"] svg > rect')).toHaveCount(3);   // 2024, 2025, 2026
    await expect(page.locator('section[aria-labelledby="mon-h"] svg > rect')).toHaveCount(24);
    await page.getByRole('button', { name: 'Capacity factor' }).click();
    await expect(page.locator('section[aria-labelledby="hist-h"] .ctx')).toContainText('% of installed capacity');
    await expect(page.locator('#capacity .box svg path')).toHaveCount(4);   // 2 of them dashed: from 1969, before our records
    await expect(page.locator('.stats')).toContainText('October 2025 to September 2026');   // October is still running
  });

  test('a station with no Elenz data has a page of facts only, saying where its output shows up', async ({ page }) => {
    let history = 0;
    page.on('request', (r) => { if (r.url().includes('/data/history/plants.json')) history++; });
    await page.goto('/plants/amethyst');
    await expect(page.locator('h1')).toHaveText('Amethyst');
    await expect(page.locator('.sub')).toHaveText('Hydro station in the South Island');
    await expect(page.locator('.tags')).toContainText('7.6 MW');
    await expect(page.locator('.tags')).not.toContainText('installed');
    await expect(page.locator('.now')).toHaveCount(0);
    await expect(page.locator('section[aria-labelledby="hist-h"]')).toHaveCount(0);
    await expect(page.locator('#capacity')).toHaveCount(0);
    const out = page.locator('section[aria-labelledby="out-h"]');
    await expect(out).toContainText('reaches the grid at Hokitika (HKK0661)');
    await expect(out.getByRole('link')).toHaveAttribute('href', '/methods/other-embedded');
    await expect(page.locator('.facts')).toContainText('Capacity');
    await expect(page.locator('.facts')).not.toContainText('Installed');
    await expect(page.locator('.photo .loc img')).toHaveAttribute('src', '/plants/aerial/amethyst-close.webp');
    await expect(page.locator('#sources')).not.toContainText('Live and history figures');
    expect(history).toBe(0);   // no history to fetch
  });

  test('the Chatham Islands page gives its point west of 180° and draws no island locator', async ({ page }) => {
    await page.goto('/plants/chatham-islands');
    await expect(page.locator('.photo figcaption')).toContainText('176.490° W');
    await expect(page.locator('.photo .locator')).toHaveCount(0);
  });

  test('the index\'s selected plant gives its point, and Find wraps to the left', async ({ page }) => {
    await page.goto('/plants?plant=amethyst');
    await expect(page.locator('#sel-h')).toContainText('Amethyst');
    await expect(page.locator('dt:text-is("Location") + dd')).toHaveText(/^\d+\.\d{3}° S, \d+\.\d{3}° E$/);
    await page.setViewportSize({ width: 900, height: 900 });
    const row = await page.locator('.ctl .row').boundingBox();
    const find = await page.locator('.find').boundingBox();
    const data = await page.locator('.lab', { hasText: 'Output' }).boundingBox();
    // once it wraps below the Data box, it starts at the row's left edge, not centred
    for (const w of [900, 700, 600]) {
      await page.setViewportSize({ width: w, height: 900 });
      const r = await page.locator('.ctl .row').boundingBox();
      const f = await page.locator('.find').boundingBox();
      const d = await page.locator('.lab', { hasText: 'Output' }).boundingBox();
      if (f.y > d.y + d.height / 2) expect(f.x - r.x, `at ${w} px`).toBeLessThan(4);
    }
    expect(row && find && data).toBeTruthy();
  });

  test('the index filters the plants Elenz doesn\'t track, and finds plants by fuel and other names', async ({ page }) => {
    await page.goto('/plants?data=facts&q=amethyst');
    const row = page.locator('.tbl tbody tr');
    await expect(row).toHaveCount(1);
    await expect(row).not.toContainText('Facts only');   // no tag: the Output filter does that job
    await expect(row).toContainText('7.6 MW');
    await expect(page.locator('.lab', { hasText: 'Output' }).locator('select')).toHaveValue('facts');
    await page.goto('/plants?fuel=wind&q=chatham');
    await expect(row).toHaveCount(1);
    await expect(row.locator('.c-name')).toContainText('Chatham Islands');
    await page.goto('/plants?q=tcc');
    await expect(row).toHaveCount(1);
    await expect(row.locator('.c-name')).toContainText('Stratford');
    await expect(row.locator('.aka')).toContainText('Taranaki Combined Cycle');
    await page.goto('/plants?data=facts&closed=only');
    await expect(page.locator('.tbl tbody tr')).toHaveCount(3);   // Ōkere Falls (closed 1939), Meremere and Ravensbourne
    await expect(page.locator('.tbl tbody')).toContainText('Closed 1939');
  });

  test('a closed coal station with no Elenz data is coal-fired, and an embedded one closed since 1997 is told in the past', async ({ page }) => {
    await page.goto('/plants/meremere');
    await expect(page.locator('.sub')).toHaveText('Closed coal-fired station in the North Island');   // not Huntly's "coal and gas"
    await expect(page.getByText('Meremere closed in 1991, before Elenz’s records begin in 1997.')).toBeVisible();
    await page.goto('/plants/ravensbourne');
    await expect(page.getByText(/^Ravensbourne was on a local network.*Until it closed in 2025, what it sent into the network reached the grid at Halfway Bush \(HWB0331\)/)).toBeVisible();
  });

  test('a closed plant has no live panel', async ({ page }) => {
    await page.goto('/plants/otahuhu-b');
    await expect(page.locator('.tags')).toContainText('Closed');
    await expect(page.locator('section[aria-labelledby="hist-h"]')).toBeVisible();
    await expect(page.locator('.now')).toHaveCount(0);
  });

  test('the plant page shows its one chosen aerial view and credits its imagery', async ({ page }) => {
    await page.goto('/plants/aniwhenua');   // no photo, so the views lead the page
    const img = page.locator('.photo .loc img');
    await expect(img).toHaveAttribute('src', '/plants/aerial/aniwhenua-site.webp');
    await expect(img).toHaveJSProperty('complete', true);
    expect(await img.evaluate((el) => el.naturalWidth)).toBe(1000);   // the file is there
    await expect(page.getByRole('button', { name: 'Wide' })).toHaveCount(0);   // one image, no scale switch
    await expect(page.locator('.loc figcaption')).toContainText('Toitū Te Whenua LINZ');
    await expect(page.locator('.loc .locator')).toBeVisible();   // the island locator in the corner
    await expect(page.getByRole('button', { name: 'Photo' })).toHaveCount(0);   // no photo, so no tabs
  });

  test('a plant of several stations steps through its stations\' aerial views with arrows, named', async ({ page }) => {
    await page.goto('/plants/branch-river-arnold');
    if (await page.getByRole('button', { name: 'Location' }).count()) await page.getByRole('button', { name: 'Location' }).click();
    const loc = page.locator('.photo .loc');
    await expect(loc.locator('.sitename')).toHaveText('Argyle');
    await expect(loc.locator('.count')).toHaveText('1 of 2');
    await expect(loc.getByRole('button', { name: 'Previous station' })).toBeDisabled();
    await loc.getByRole('button', { name: 'Next station' }).click();
    await expect(loc.locator('.sitename')).toHaveText('Wairau');
    await expect(loc.locator('.count')).toHaveText('2 of 2');
    await expect(loc.getByRole('button', { name: 'Next station' })).toBeDisabled();
    await expect(loc.locator('figcaption')).toContainText('Aerial view of Wairau');
    const img = loc.locator('.strip img').nth(1);
    await expect(img).toHaveAttribute('src', '/plants/aerial/branch-river-arnold-s2.webp');
    await expect(img).toHaveJSProperty('complete', true);
    expect(await img.evaluate((el) => el.naturalWidth)).toBe(1000);   // the file is there
    await loc.locator('.strip').focus();
    await page.keyboard.press('ArrowLeft');
    await expect(loc.locator('.sitename')).toHaveText('Argyle');
  });

  test('a licensed photo leads, credited, and the Location tab has the aerial views', async ({ page }) => {
    await page.goto('/plants/manapouri');
    const photo = page.locator('.photo .photos img').first();   // a strip: one image per photo
    await expect(photo).toHaveAttribute('src', '/plants/manapouri.webp');
    await expect(photo).toHaveJSProperty('complete', true);
    expect(await photo.evaluate((el) => el.naturalWidth)).toBe(1600);   // the file is there
    const credit = page.locator('.photos figcaption');
    await expect(credit).toContainText('CC BY-SA 3.0');
    for (const a of await credit.locator('a').all()) await expect(a).toHaveAttribute('target', '_blank');
    await page.getByRole('button', { name: 'Location' }).click();
    await expect(page.locator('.photo .loc img')).toHaveAttribute('src', '/plants/aerial/manapouri-close.webp');
    await expect(page.locator('.photo .photos')).toHaveCount(0);
    await expect(page.locator('.loc figcaption')).toContainText('° S');   // the coordinates moved here from the side
  });

  test('coming back from Location keeps the strip on the photo the counter shows', async ({ page }) => {
    await page.goto('/plants/manapouri');
    const strip = page.locator('.photo .strip');
    await strip.focus();
    await page.keyboard.press('ArrowRight');
    await expect(page.locator('.photo .photos')).toContainText('2 of 2');
    await expect.poll(() => strip.evaluate((el) => Math.round(el.scrollLeft / el.clientWidth))).toBe(1);
    await page.getByRole('button', { name: 'Location' }).click();
    await page.getByRole('button', { name: 'Photo' }).click();
    await expect(page.locator('.photo .photos')).toContainText('2 of 2');
    await expect.poll(() => page.locator('.photo .strip').evaluate((el) => Math.round(el.scrollLeft / el.clientWidth))).toBe(1);
  });

  test('a photo opens full size and the gallery steps through, and a photo can anchor its crop', async ({ page }) => {
    await page.goto('/plants/manapouri');
    await page.locator('.photo .photos img').first().click();
    const dlg = page.locator('dialog.lightbox');
    await expect(dlg).toBeVisible();
    await expect(dlg.locator('.stage img')).toHaveAttribute('src', '/plants/manapouri.webp');
    await expect(dlg.locator('.n')).toHaveText('1 of 2');
    await page.keyboard.press('ArrowRight');
    await expect(dlg.locator('.stage img')).toHaveAttribute('src', '/plants/manapouri-2.webp');
    await expect(dlg.locator('.n')).toHaveText('2 of 2');
    await expect(dlg.getByRole('button', { name: 'Next photo' })).toBeDisabled();
    await dlg.getByRole('button', { name: 'Close' }).click();
    await expect(dlg).toBeHidden();
    await expect(page.locator('.photo .photos .count')).toHaveText('2 of 2');   // the page follows the last photo looked at
    await page.goto('/plants/te-rere-hau');
    await expect(page.locator('.photo .photos img').first()).toHaveCSS('object-position', /50% 30%|50% 30/);
  });

  test('facts keep their notes in an info button; related plants and the call to share sit below', async ({ page }) => {
    await page.goto('/plants/benmore');
    const facts = page.locator('section[aria-labelledby="facts-h"]');
    await expect(facts).not.toContainText('construction began');
    const tip = facts.getByRole('button', { name: 'More about commissioned' });
    await tip.scrollIntoViewIfNeeded();   // a scroll closes an open ⓘ, so be there before tapping it
    await page.waitForTimeout(300);
    await tip.click();
    await expect(page.locator('.info-pop-tip:visible')).toContainText('Construction began in 1958');
    const related = page.locator('.cols > .related');
    await expect(related).toContainText('Aviemore');
    // desktop: Related under the charts, left of Facts; phone: Related straight under Facts, the call to share last
    const box = async (sel) => (await page.locator(sel).boundingBox());
    const [rel, fc, main, ask] = [await box('.cols > .related'), await box('.fact-card'), await box('.main'), await box('.ask')];
    if ((page.viewportSize()?.width ?? 0) >= 900) {
      expect(rel.x).toBeLessThan(fc.x);
      expect(rel.y).toBeGreaterThanOrEqual(main.y + main.height);
    } else {
      expect(rel.y).toBeGreaterThan(fc.y + fc.height);
      expect(ask.y).toBeGreaterThan(rel.y + rel.height);
    }
    await page.getByRole('link', { name: 'Share what you know' }).click();
    await expect(page).toHaveURL(/\/plants\/share\?plant=benmore/);
    await expect(page.locator('h1')).toHaveText('Share what you know about Benmore');
    await expect(page.getByRole('link', { name: 'Email us about Benmore' })).toHaveAttribute('href', /^mailto:hello@elenz\.co\.nz\?subject=About%20Benmore/);
  });

  // the Timeline (design decision, 5 Dec 2026): the plant file's checked [[history]] events, oldest first, each citing
  // a numbered source, its note in an info button; a page without checked events has none
  test('the timeline lists the plant\'s events oldest first, with their sources and notes', async ({ page }) => {
    await page.goto('/plants/clyde');
    const tl = page.locator('#timeline');
    await expect(tl.getByRole('heading', { name: 'Timeline' })).toBeVisible();
    const rows = tl.locator('.events li');
    expect(await rows.count()).toBeGreaterThanOrEqual(5);
    await expect(rows.first().locator('.when')).toHaveText('1976');
    await expect(tl).toContainText('ECNZ sells Clyde to Contact Energy');
    const ref = rows.first().locator('.ref a').first();
    const target = (await ref.getAttribute('href')) ?? '';
    await expect(page.locator(target)).toBeAttached();
    const tip = tl.getByRole('button', { name: 'More about this event' }).first();
    await tip.scrollIntoViewIfNeeded();
    await page.waitForTimeout(300);
    await tip.click();
    await expect(page.locator('.info-pop-tip:visible')).toContainText('Te Ara');
    await page.goto('/plants/kowhai-park-solar-farm');
    await expect(page.locator('#timeline')).toHaveCount(0);
  });

  // the capacity chart before the records (design decision, 6 Dec 2026): a plant whose timeline gives its MW starts at
  // its commissioning, dashed up to where the records begin; one without starts with the records
  test('the capacity chart goes back to commissioning where the timeline gives the MW', async ({ page }) => {
    await page.goto('/plants/clyde');
    const cap = page.locator('#capacity');
    await expect(cap.locator('.ctx .chip')).toHaveText(/^May 1992 to /);
    await expect(cap.locator('svg[role="img"] path.pre')).toHaveCount(2);
    await expect(cap.locator('svg[role="img"]')).toHaveAttribute('aria-label', /before our records, 432 MW from May 1992/);
    await page.goto('/plants/kowhai-park-solar-farm');
    await expect(page.locator('#capacity svg[role="img"] path.pre')).toHaveCount(0);
  });

  // a page of facts only draws its timeline's capacity, with no records mark, and pointing at a chart shows its step
  // (design decision, 6 Dec 2026); Amethyst's timeline is empty, so its page has no chart (above)
  test('a page of facts only charts its timeline, and pointing at a capacity chart shows the step', async ({ page }) => {
    await page.goto('/plants/wairere');
    const cap = page.locator('#capacity');
    await expect(cap.locator('h2')).toHaveText('Capacity over time');
    await expect(cap.locator('.ctx .chip')).toHaveText('December 1925 to now');
    await expect(cap.locator('svg[role="img"]')).toHaveAttribute('aria-label', /480 kW from December 1925|0\.48 MW from December 1925/);
    await expect(cap.locator('.rec')).toHaveCount(0);
    await expect(page.locator('.checking')).toHaveCount(0);
    const svg = cap.locator('svg[role="img"]'), box = await svg.boundingBox();
    await svg.hover({ position: { x: box.width - 20, y: box.height / 2 } });
    await expect(cap.locator('.pop')).toContainText('4.2 MW');
    await expect(cap.locator('.pop')).toContainText('to now');
    await page.goto('/plants/clyde');
    const c = page.locator('#capacity svg[role="img"]'), b = await c.boundingBox();
    await c.hover({ position: { x: 60, y: b.height / 2 } });
    await expect(page.locator('#capacity .pop')).toContainText('Before our records');
  });
});

// the plant index (/plants): without a LINZ key (as in checks.yml) the map is the drawn outline
test.describe('plant index', () => {
  // Test report, 24 Nov 2026 (a real phone at 320 px): the island tabs were wider than the card, which stretched the
  // card, the Find box and the page sideways. Firefox and WebKit run this too, since they lay out grid items differently.
  for (const width of [320, 360, 390]) {
    test(`at ${width} px the page doesn't scroll sideways and the filters stay in their card`, async ({ page }, info) => {
      test.skip(isPhone(info), 'set by width, with a mouse here');
      await page.setViewportSize({ width, height: 800 });
      await page.goto('/plants');
      await expect(page.locator('.tbl tbody tr').first()).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth), 'document scrollWidth').toBeLessThanOrEqual(width);
      expect(await page.evaluate(sticksOut), 'what sticks out').toBe('');
      // the island tabs and the Find box lie inside the filter card (its padding included)
      const card = await page.locator('.panel.ctl').boundingBox();
      for (const sel of ['.seg.isl', '.find input']) {
        const b = await page.locator(sel).boundingBox();
        expect(b.x, `${sel} left`).toBeGreaterThanOrEqual(card.x);
        expect(b.x + b.width, `${sel} right`).toBeLessThanOrEqual(card.x + card.width);
      }
      // each tab name is whole: the names wrap rather than being cut off
      for (const tab of await page.locator('.seg.isl button').all()) {
        expect(await tab.evaluate((e) => e.scrollWidth <= e.clientWidth + 1), await tab.textContent()).toBe(true);
      }
    });
  }

  test('the fuel chips scroll in their own row, with a fade while more lie to the right (320 px)', async ({ page }, info) => {
    test.skip(isPhone(info), 'set by width, with a mouse here');
    await page.setViewportSize({ width: 320, height: 800 });
    await page.goto('/plants');
    const wrap = page.locator('.fuelwrap'), row = page.locator('.fuels');
    await expect(wrap).toHaveClass(/fade/);
    expect(await row.evaluate((e) => e.scrollWidth > e.clientWidth), 'the chips overflow their row').toBe(true);
    await row.evaluate((e) => { e.scrollLeft = e.scrollWidth; });
    await expect(wrap).not.toHaveClass(/fade/);
    await row.evaluate((e) => { e.scrollLeft = 0; });
    await expect(wrap).toHaveClass(/fade/);
    // on a wide screen the chips wrap, so there is nothing to hint at
    await page.setViewportSize({ width: 1024, height: 800 });
    await expect(wrap).not.toHaveClass(/fade/);
  });

  test('filters keep to the address, and a dot opens its plant in the panel', async ({ page }) => {
    await page.goto('/plants');
    await expect(page.locator('meta[name="robots"]')).toHaveCount(0);
    // the opening line's counts come from the index's rows, so it keeps up as plants are added
    await expect(page.locator('.intro .sub')).toHaveText(/^\d+ generating stations, .* Elenz tracks \d+ of them \(\d+ operating, \d+ closed\).* The other \d+ don’t show/);
    await expect(page.locator('.tbl tbody tr')).toHaveCount(20);
    await page.getByRole('button', { name: /^Show all \d+$/ }).click();
    await expect(page.locator('.tbl tbody tr')).toHaveCount(179);   // closed plants wait for "Show closed" (101 tracker plants, 78 facts-only pages)
    await page.locator('.fuels').getByRole('button', { name: /^Geothermal/ }).click();
    await page.getByRole('group', { name: 'Island' }).getByRole('button', { name: 'North Island' }).click();
    await expect(page).toHaveURL(/fuel=geo/);
    await expect(page).toHaveURL(/island=NI/);
    await expect(page.locator('.tbl tbody tr').first()).toContainText('Geothermal');
    // the Taupō dots overlap on the outline map, so pick Wairākei's from the keyboard
    await page.locator('.outline .dot[aria-label^="Wairākei,"]').focus();
    await page.keyboard.press('Enter');
    await expect(page.locator('#sel-h')).toHaveText('Wairākei');
    await expect(page.locator('#sel-h a')).toHaveAttribute('href', '/plants/wairakei');   // the name opens the page too
    await expect(page.locator('.side .thumb img')).toHaveAttribute('src', '/plants/wairakei.webp');
    await expect(page.locator('.side .ov')).toHaveText(/^A 136 MW geothermal station on the Wairākei geothermal field/);
    await expect(page.getByRole('link', { name: 'Open Wairākei’s page' })).toHaveAttribute('href', '/plants/wairakei');
    await expect(page).toHaveURL(/plant=wairakei/);
    await page.reload();
    await expect(page.locator('#sel-h')).toHaveText('Wairākei');
    await expect(page.locator('.fuels .fb.alone')).toContainText('Geothermal');
  });

  test('on a phone a dot brings its plant\'s card into view below the map', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 760 });
    await page.goto('/plants?fuel=hydro&island=SI');
    await page.locator('.outline .dot[aria-label^="Manapōuri,"]').click();
    await expect(page.locator('#sel-h')).toHaveText('Manapōuri');
    await expect(page.locator('.selcard')).toBeInViewport({ ratio: 0.3 });
  });

  test('the fuel squares mix fuels, and the dots can show output now', async ({ page }) => {
    await page.goto('/plants');
    // the Installed / Output now switch is as wide as its two buttons, not the whole key card
    const track = await page.locator('.key .seg').boundingBox();
    const btns = await page.locator('.key .seg button').evaluateAll((bs) => bs.reduce((n, b) => n + b.getBoundingClientRect().width, 0));
    expect(track.width, 'size switch track').toBeLessThan(btns + 12);
    await page.getByRole('button', { name: 'Show Wind' }).click();
    await page.getByRole('button', { name: 'Show Hydro' }).click();
    await expect(page).toHaveURL(/fuel=(?!.*hydro)(?!.*wind)[a-z,]+/);
    await page.getByRole('button', { name: /^All fuels/ }).click();
    await page.locator('.fuels .nm', { hasText: 'Wind' }).click();   // the name: wind alone
    await page.getByRole('button', { name: 'Show Solar' }).click();   // then solar with it
    await expect(page).toHaveURL(/fuel=wind,solar|fuel=solar,wind/);
    await expect(page.locator('.tbl tbody tr').first()).toContainText(/Wind|Solar/);
    await page.getByRole('button', { name: 'Output now' }).click();
    await expect(page).toHaveURL(/size=now/);
    await expect(page.locator('.key')).toContainText('Size shows output now');
  });

  test('closed plants show when asked for, with the rest or on their own', async ({ page }) => {
    await page.goto('/plants?closed=1&q=otahuhu');
    await expect(page.locator('.tbl tbody tr')).toHaveCount(2);
    await expect(page.locator('.tbl tbody')).toContainText('Closed 2015');
    await page.goto('/plants?closed=only');
    await expect(page.locator('.tbl tbody tr')).toHaveCount(12);   // 9 tracker plants, and Ōkere Falls, Meremere and Ravensbourne (facts only)
    await expect(page.locator('select').filter({ hasText: 'Closed only' })).toHaveValue('only');
  });
});

// Test report, 29 Nov 2026 (a 42-inch screen): past ~2,600 px a reading page scrolled sideways and its links went off
// the right, because the full-width masthead widened the page's grid column. The masthead must span the window less
// its gutters, with the column still 1,220 px.
for (const width of [2800, 3400]) {
  test(`at ${width} px a reading page doesn't scroll sideways and its links stay on screen`, async ({ page }, info) => {
    test.skip(isPhone(info), 'set by width, with a mouse here');
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/about');
    expect(await page.evaluate(sticksOut), 'what sticks out').toBe('');
    const mast = await page.locator('.mast-wrap').boundingBox();
    const gutter = Math.min(44, width * 0.022);
    expect(mast.x, 'masthead left').toBeCloseTo(gutter, 0);
    expect(mast.x + mast.width, 'masthead right').toBeLessThanOrEqual(width - gutter + 1);
    const links = await page.locator('.mast-r').boundingBox();
    expect(links.x + links.width, 'links right').toBeLessThanOrEqual(width);
  });
}

// the live data feed's section in Using Elenz (/guide#feed, design decision 4 Dec 2026)
test('the feed\'s Home Assistant example copies whole, ready to paste', async ({ page, context, browserName }) => {
  test.skip(browserName !== 'chromium', 'clipboard permissions are Chromium\'s');
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await page.goto('/guide#feed');
  const copy = page.locator('.ha-copy');
  await copy.click();
  await expect(copy).toHaveText('Copied');
  const text = await page.evaluate(() => navigator.clipboard.readText());
  expect(text).toMatch(/^rest:\n  - resource: https:\/\/elenz\.co\.nz\/data\/now\.json\n/);
  expect(text).toContain('value_template: "{{ value_json.nz.renewable_pct }}"');
  expect(text).toBe(await page.locator('#feed ~ .ha pre').innerText());
});

// the feed section's fold-out boxes start closed and open to their steps (/guide#feed-steps, #feed-troubleshooting)
test('the feed\'s step-by-step guide and troubleshooting list open from their summaries', async ({ page }) => {
  await page.goto('/guide#feed');
  for (const [id, text] of [['feed-steps', 'Restart Home Assistant'], ['feed-full', 'Install ApexCharts card'], ['feed-troubleshooting', "'rest' is an invalid option"]]) {
    const box = page.locator(`#${id}`);
    await expect(box).not.toHaveAttribute('open', '');
    await expect(box.getByText(text)).toBeHidden();
    await box.locator('summary').click();
    await expect(box.getByText(text)).toBeVisible();
  }
  // the full example's two files download (served as static files)
  for (const link of await page.locator('#feed-example a[download]').all()) {
    const r = await page.request.get(await link.getAttribute('href'));
    expect(r.status()).toBe(200);
    expect(await r.text()).toMatch(/^# .*Elenz/);
  }
  await expect(page.locator('#feed-example a[download]')).toHaveCount(2);
});

test.describe('on a phone', () => {
  test.beforeEach(({}, testInfo) => test.skip(!isPhone(testInfo), 'phones only'));

  // the tabs line is the widest thing on these pages: Reset took it past the smallest phones' width
  for (const path of ['/tracker', '/tracker/prices']) {
    test(`${path} fits a 320 px screen`, async ({ page }) => {
      await page.setViewportSize({ width: 320, height: 640 });
      await page.goto(path);
      await expect.poll(() => page.evaluate(sticksOut), { message: 'what sticks out past the side of the screen' }).toBe('');
    });
  }

  // /guide: the live data feed's example scrolls inside its box (#feed)
  for (const path of ['/', '/now', '/tracker', '/tracker/prices', '/records', '/articles', '/about', '/guide', '/plants/manapouri', '/plants/chatham-islands', '/plants/clyde']) {
    test(`${path} fits the screen`, async ({ page }) => {
      await page.goto(path);
      await expect.poll(() => page.evaluate(sticksOut), { message: 'what sticks out past the side of the screen' }).toBe('');
    });
  }

  test('the tracker uses the phone layout', async ({ page }) => {
    await page.goto('/tracker');
    await expect(page.locator('.toolbar')).toBeVisible();
    // the control names (Range, Interval) are hidden on phones: a browser that skips the width rules shows them
    expect(await page.locator('.toolbar .ctl > span').first().evaluate((e) => e.getBoundingClientRect().width)).toBeLessThanOrEqual(1);
  });
});

test.describe('with JavaScript off', () => {
  test.use({ javaScriptEnabled: false });
  const PLAIN = {
    '/now': ['.kpis', '.below', '.status'],
    '/tracker': ['.toolbar', '.layout', '.lower', '.status'],
    '/tracker/prices': ['.toolbar', '.layout', '.p-row', '.status'],
  };
  for (const [path, gone] of Object.entries(PLAIN)) {
    test(`${path} shows one plain line`, async ({ page }) => {
      await page.goto(path);
      expect(await page.locator('body').innerText()).toContain('JavaScript turned on');   // Playwright's text finders skip <noscript>
      for (const s of gone) await expect(page.locator(s).first(), `${path} hides ${s}`).toBeHidden();
    });
  }
});

// opting out of the counts (src/app.html, /privacy#opt-out), 16 Nov 2026
test('?exclude-me saves the opt-out, leaves the address and says so; ?include-me undoes it', async ({ page }) => {
  await page.goto('/now?exclude-me');
  await expect(page.locator('#optout-note')).toContainText('left out');
  await expect(page).toHaveURL(/\/now$/);
  expect(await page.evaluate(() => localStorage.getItem('umami.disabled'))).toBe('1');
  await page.goto('/about?include-me');
  await expect(page.locator('#optout-note')).toContainText('counted');
  await expect(page).toHaveURL(/\/about$/);
  expect(await page.evaluate(() => localStorage.getItem('umami.disabled'))).toBeNull();
  // the links on /privacy load the page afresh, so the opt-out runs (a link inside the site wouldn't otherwise)
  await page.goto('/privacy');
  await page.locator('#opt-out').getByRole('link', { name: 'elenz.co.nz/?exclude-me' }).click();
  await expect(page.locator('#optout-note')).toContainText('left out');
  expect(await page.evaluate(() => localStorage.getItem('umami.disabled'))).toBe('1');
});

// the dashboards: the big-number dashboard and the power landscape, linked from Now since 16 Nov 2026
test.describe('dashboards', () => {
  test("Now's line under its heading opens each dashboard, and neither sends a heartbeat off elenz.co.nz", async ({ page }) => {
    const beats = [];
    page.on('request', (r) => { if (r.url().includes('/data/beat')) beats.push(r.url()); });
    for (const [name, path, shows] of [['customisable dashboard', '/dashboard', '.stage'], ['power landscape', '/landscape', '#cv']]) {
      await page.goto('/now');
      await page.locator('.hero .lede').getByRole('link', { name }).click();
      await expect(page).toHaveURL(new RegExp(path + '$'));
      await expect(page.locator(shows).first()).toBeVisible();
    }
    expect(beats, 'heartbeats from a local build').toEqual([]);
  });

  test('the big-number dashboard opens the layout in its address and keeps a change in it', async ({ page }) => {
    await page.goto('/dashboard?bg=aurora&big=gen:NZ&small=hydro:NZ:pct,hvdc');
    await expect(page.locator('.stage .tile.big')).toHaveCount(1);
    await expect(page.locator('.stage .tile.small')).toHaveCount(2);
    await expect(page.locator('.stage .tile.big .num')).not.toHaveText('–');
    const customise = page.getByRole('button', { name: 'Customise' });   // open on wide screens, closed on phones
    if (await customise.getAttribute('aria-pressed') !== 'true') await customise.click();
    await page.getByRole('button', { name: 'Cook Strait' }).click();
    await expect(page).toHaveURL(/bg=strait/);
    // a value picked from the list replaces the tile's
    await page.getByRole('button', { name: /^Small 2: HVDC transfer/ }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Prices' }).click();
    await page.getByRole('dialog').getByRole('button', { name: /^Price at Ōtāhuhu/ }).click();
    await expect(page.getByRole('dialog')).toBeHidden();
    await expect(page).toHaveURL(/small=hydro:NZ:pct,price_ota/);
    await expect(page.locator('.stage .tile.small').nth(1)).toContainText('Price at Ōtāhuhu');
    // kept in this browser: the bare address opens it again
    await page.goto('/dashboard');
    await expect(page.locator('.stage .tile.small').nth(1)).toContainText('Price at Ōtāhuhu');
  });

  test("the big-number dashboard's Groupings tab lists the tracker's groupings under their headings", async ({ page }) => {
    await page.goto('/dashboard?bg=aurora&big=gen:NZ&small=hvdc');
    await expect(page.locator('.stage .tile.big')).toHaveCount(1);   // the address's layout, once the page has started
    await expect(page.locator('.stage .tile.big .num')).not.toHaveText('–');
    const customise = page.getByRole('button', { name: 'Customise' });
    if (await customise.getAttribute('aria-pressed') !== 'true') await customise.click();
    await page.getByRole('button', { name: /^Small 1: HVDC transfer/ }).click();
    const sheet = page.getByRole('dialog');
    await sheet.getByRole('button', { name: 'Groupings' }).click();
    for (const h of ['Renewable vs fossil', 'Inverter vs synchronous', 'Flexibility', 'Simplified', 'By owner', 'By hydro scheme']) {
      await expect(sheet.getByRole('heading', { name: h })).toBeVisible();
    }
    await sheet.getByRole('button', { name: /^Inverter-based/ }).click();
    await expect(page).toHaveURL(/small=inverter:NZ:pct/);
    await expect(page.locator('.stage .tile.small').first()).toContainText('Inverter-based');
    await expect(page.locator('.stage .tile.small .num').first()).not.toHaveText('–');
  });

  test('a long value shrinks to fit its card, and Simple hides the line under it', async ({ page }) => {
    await page.goto('/dashboard?bg=plain&col=0b1a33&view=simple&big=gen:NZ,price:NI&small=price:SI,co2rate:NZ,bigbatt,biggest&kiosk=1');
    await expect(page.locator('.stage .tile.big .num').first()).not.toHaveText('–');
    await expect(page.locator('.stage .sub')).toHaveCount(0);
    await expect(page.locator('.stage .live')).toHaveText(/^(Live|Delayed)$/);
    // every value and its unit fit inside their card
    await expect.poll(() => page.evaluate(() => [...document.querySelectorAll('.stage .row')]
      .filter((r) => { const n = r.querySelector('.num'); return n.scrollWidth > n.clientWidth + 1; }).length)).toBe(0);
  });

  test('the cards sit in the middle of the screen', async ({ page }) => {
    await page.goto('/dashboard?bg=aurora&big=gen:NZ&small=hvdc&kiosk=1');
    await expect(page.locator('.stage .tile.big')).toHaveCount(1);   // the address's layout, not the page's first paint
    await expect(page.locator('.stage .tile.big .num')).not.toHaveText('–');
    // how far the cards' middle is from the screen's, as a share of its height (measured again until the layout settles)
    await expect.poll(() => page.evaluate(() => {
      const st = document.querySelector('.stage').getBoundingClientRect(), c = document.querySelector('.stage .cards').getBoundingClientRect();
      return Math.abs((c.top + c.height / 2) - (st.top + st.height / 2)) / st.height;
    })).toBeLessThan(0.06);
  });

  test("Plain colour's own picker changes the screen, and the address once it's let go", async ({ page }, testInfo) => {
    test.skip(isPhone(testInfo), 'desktop only: the panel starts closed on phones');
    await page.goto('/dashboard?bg=plain&col=1f5f8b&big=gen:NZ&small=');
    await page.getByRole('button', { name: 'Pick any colour' }).click();
    const code = page.getByRole('textbox', { name: /Colour code/ });
    await expect(code).toHaveValue('#1f5f8b');
    await code.fill('#e0a526');
    await code.blur();
    await expect(page.locator('.stage .plain')).toHaveAttribute('style', /rgb\(224, 165, 38\)/);
    await expect(page).toHaveURL(/col=e0a526/);
    // light colours get dark ink
    await expect(page.locator('.stage')).toHaveAttribute('style', /--ink: ?#132020/);
  });

  test('the wall-screen link shows the screen alone', async ({ page }) => {
    await page.goto('/dashboard?bg=mix&big=gen:NZ,ren:NZ&small=&kiosk=1');
    await expect(page.locator('.stage .tile.big')).toHaveCount(2);
    await expect(page.locator('.mast-wrap')).toHaveCount(0);
    await expect(page.getByRole('button', { name: 'Customise' })).toHaveCount(0);
  });

  test('the power landscape draws from the live data', async ({ page }) => {
    await page.goto('/landscape');
    await expect(page.locator('#k-gen')).toHaveText(/MW$/);
    await expect(page.locator('#dtable .drow')).toHaveCount(9);
    await page.getByRole('button', { name: 'Replay 24 h' }).click();
    await expect(page.locator('#scrub')).toBeVisible();
  });

  test("the landscape's replay has its own speed and cards setting", async ({ page }) => {
    await page.goto('/landscape');
    await expect(page.locator('#k-gen')).toHaveText(/MW$/);
    await expect(page.locator('#cards-btn')).toHaveAttribute('aria-pressed', 'true');
    await page.getByRole('button', { name: 'Replay 24 h' }).click();
    await expect(page.locator('#cards-btn')).toHaveAttribute('aria-pressed', 'false');
    await page.locator('#speed button', { hasText: '3 min' }).click();
    await expect(page).toHaveURL(/mode=replay/);
    await expect(page).toHaveURL(/speed=3/);
    await page.getByRole('button', { name: 'Right now' }).click();
    await expect(page.locator('#cards-btn')).toHaveAttribute('aria-pressed', 'true');
  });

  test('Play with dials brings its sliders onto the screen with the picture', async ({ page }) => {
    await page.goto('/landscape');
    await expect(page.locator('#k-gen')).toHaveText(/MW$/);
    await expect(page.locator('.dmore')).toHaveCount(0);   // the dials' notes are in Using Elenz, not on the page
    await page.getByRole('button', { name: 'Play with dials' }).click();
    await expect(page.locator('#sl-wind')).toBeVisible();
    await expect(page.locator('#sl-wind')).toBeInViewport();
    await expect(page.locator('#stage')).toBeInViewport();
    await expect(page.locator('#dials-h')).toHaveText('Your dials');
    // the sliders come straight after the picture, before the numbers
    const [dials, tiles] = await Promise.all(['.dials', '.kid'].map((s) => page.locator(s).evaluate((e) => e.getBoundingClientRect().top)));
    expect(dials).toBeLessThan(tiles);
  });

  test("the landscape's switches sit in Picture options, beside Keep screen on", async ({ page }) => {
    await page.goto('/landscape');
    await expect(page.locator('#k-gen')).toHaveText(/MW$/);
    await expect(page.locator('.controls').getByRole('button', { name: /Keep screen on/ })).toBeVisible();
    const opts = page.getByRole('button', { name: 'Picture options' });
    await expect(page.locator('#ls-opts')).toBeHidden();
    await opts.click();
    await expect(page.locator('#ls-opts')).toBeVisible();
    await page.locator('#labels-btn').click();
    await expect(page.locator('#labels-btn')).toHaveAttribute('aria-pressed', 'false');
    await expect(page.locator('#labels')).toBeHidden();
    await expect(page).toHaveURL(/names=0/);
    await expect(page.locator('#ls-opts')).toBeVisible();   // stays open for the next switch
    await page.keyboard.press('Escape');
    await expect(page.locator('#ls-opts')).toBeHidden();
    await expect(opts).toBeFocused();
    await opts.click();
    await page.locator('h1').click();
    await expect(page.locator('#ls-opts')).toBeHidden();
  });

  test("the landscape's wall-screen link shows the picture alone, in the linked view", async ({ page }) => {
    await page.goto('/landscape?mode=replay&names=0&kiosk=1');
    await expect(page.locator('#stage')).toBeVisible();
    await expect(page.locator('.controls')).toBeHidden();
    await expect(page.locator('.dials')).toBeHidden();
    await expect(page.locator('#labels')).toBeHidden();
    await expect(page.locator('#m-replay')).toHaveAttribute('aria-pressed', 'true');
  });

  for (const path of ['/dashboard', '/landscape']) {
    test(`${path} fits a phone's screen`, async ({ page }, testInfo) => {
      test.skip(!isPhone(testInfo), 'phones only');
      await page.goto(path);
      await expect.poll(() => page.evaluate(sticksOut), { message: 'what sticks out past the side of the screen' }).toBe('');
    });
  }
});

// The Content-Security-Policy (design decision, 26 Nov 2026; ./csp.js): every test fails on anything it blocks, and this
// one walks the pages that load the most kinds of thing (charts, a chart drawn into a PNG, the map, both dashboards,
// the landscape's fonts) on a direct visit, so their own start-up scripts run under it.
test.describe('Content-Security-Policy', () => {
  test('the pages and a chart download run under it, and the dashboards alone may be framed', async ({ page }) => {
    for (const path of ['/', '/now', '/tracker', '/tracker/prices', '/records', '/plants', '/plants/benmore', '/plants/share', '/methods/sources', '/guide', '/dashboard', '/landscape']) {
      const res = await page.goto(path);
      await page.waitForLoadState('networkidle');
      const policy = res.headers()['content-security-policy'];
      expect(policy, path).toMatch(/default-src 'self'/);
      expect(policy, path).toContain(['/dashboard', '/landscape'].includes(path) ? "frame-ancestors *" : "frame-ancestors 'self'");
      expect(await page.locator('meta[http-equiv="content-security-policy"]').getAttribute('content'), path).toMatch(/^script-src 'self' 'sha256-/);
    }
    await page.goto('/tracker');
    // the charts must be drawn first: the menu reads them when it opens (test report, 26 Nov 2026: opened too early
    // under CI load, the download never came)
    await expect(page.locator('#sys')).toContainText('Renewable share');
    await page.getByRole('button', { name: 'Download the chart or data' }).click();
    await expect(page.locator('#dl-pop .dl-go', { hasText: 'PNG' }).first()).toBeEnabled();
    const [dl] = await Promise.all([page.waitForEvent('download'), page.locator('#dl-pop .dl-go', { hasText: 'PNG' }).first().click()]);
    expect(dl.suggestedFilename()).toMatch(/\.png$/);
  });
});

// A tap on a masthead link that drifts before the finger lifts opened nothing past the browser's tap distance, and the
// link stayed shaded as if selected (test report, 4 Dec 2026). A sideways drift now opens the link the touch started on;
// a long drag away doesn't. Touches are sent through Chromium's DevTools protocol, so this runs on phone-chrome only.
test('a masthead tap that drifts sideways still opens the link', async ({ page }, info) => {
  test.skip(info.project.name !== 'phone-chrome', 'touch input through the DevTools protocol');
  const cdp = await page.context().newCDPSession(page);
  const swipe = async (dx) => {
    const box = await page.locator('nav.pages a[href="/records"]').boundingBox();
    const x = box.x + box.width / 2, y = box.y + box.height / 2;
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
    for (let i = 1; i <= 5; i++) {
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: x + (dx * i) / 5, y }] });
      await page.waitForTimeout(16);
    }
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  };
  await page.goto('/about');
  await page.waitForLoadState('networkidle');
  await swipe(100);
  await page.waitForTimeout(600);
  await expect(page, 'a long drag away opens nothing').toHaveURL(/\/about$/);
  await swipe(40);
  await expect(page).toHaveURL(/\/records$/);
});
