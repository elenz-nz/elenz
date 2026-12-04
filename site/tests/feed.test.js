// Tests for the live data feed, /data/now.json (#lib/site/feed.js): run with `npm test`. Its figures are the Now page's
// (summarise()), its fields stay as published, and "No estimate" becomes null rather than a figure that leaves it out.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { feed, restamp, nzTime, FEED_VERSION, CREDIT } from '#lib/site/feed.js';
import { summarise } from '#lib/home/now.js';

// an hour of 5-minute data; the North Island's embedded solar has no estimate in the newest interval when `gap`
function live({ gap = false, hvdc = 400 } = {}) {
  const N = 12, z = () => new Array(N).fill(0), c = (v) => new Array(N).fill(v);
  const roof = c(300).map((v, j) => (gap && j === N - 1 ? null : v));
  const isl = (r, hydro, price) => ({ geo: z(), bio: z(), waste: z(), coal: z(), gas: c(100), diesel: z(), hydro: c(hydro), wind: c(200), solar: c(10), batt: c(-5),
    roof: r, roofU: r.map((v) => (v == null ? null : 20)), metered: c(1500), underlying: r.map((v) => (v == null ? null : 1500 + v)),
    tiwai: c(0), price: c(price), hvdc: z() });
  const D = { t0: Date.UTC(2026, 11, 4, 6, 0), step: 300e3, N, NI: isl(roof, 500, 120.456), SI: isl(c(0), 1500, 80), hvdcN: c(hvdc), plants: [],
    meta: { end: Date.UTC(2026, 11, 4, 6, 55) }, nodes: { OTA: c(130.1), WKM: c(NaN), ISL: c(85), INV: c(79.994) } };
  D.NI.hvdc = c(hvdc - 10); D.SI.hvdc = c(-hvdc);
  return D;
}
const AT = Date.UTC(2026, 11, 4, 7, 2);   // 7 minutes after the newest interval began

test('the fields, as published (version 1): add new ones, never rename or remove one', () => {
  const f = feed(live(), AT);
  assert.deepEqual(Object.keys(f), ['version', 'time', 'status', 'age_minutes', 'nz', 'ni', 'si', 'prices_nzd_per_mwh', 'hvdc', 'credit', 'licence', 'more']);
  const region = ['generation_mw', 'demand_mw', 'renewable_pct', 'inverter_pct', 'synchronous_pct', 'emissions_g_per_kwh'];
  assert.deepEqual(Object.keys(f.nz), [...region, 'fuels_mw']);
  assert.deepEqual(Object.keys(f.ni), [...region, 'price_nzd_per_mwh', 'fuels_mw']);
  assert.deepEqual(Object.keys(f.ni.fuels_mw), ['hydro', 'geothermal', 'wind', 'solar_grid', 'solar_embedded', 'other_embedded', 'bioenergy',
    'waste_heat', 'gas', 'coal_gas_rankine', 'diesel', 'battery']);
  assert.deepEqual(Object.keys(f.prices_nzd_per_mwh), ['otahuhu', 'whakamaru', 'haywards', 'benmore', 'islington', 'invercargill']);
  assert.equal(f.version, FEED_VERSION);
  assert.equal(f.credit, CREDIT);
  assert.match(f.credit, /CC BY 4\.0/);
});

test('its figures are the Now page\'s, rounded', () => {
  const D = live(), f = feed(D, AT), s = summarise(live());
  for (const [r, R] of [['nz', 'NZ'], ['ni', 'NI'], ['si', 'SI']]) {
    assert.equal(f[r].generation_mw, Math.round(s.regions[R].gen), r);
    assert.equal(f[r].demand_mw, Math.round(s.regions[R].demand), r);
    assert.equal(f[r].renewable_pct, Math.round(s.regions[R].ren * 10) / 10, r);
    assert.equal(f[r].emissions_g_per_kwh, Math.round(s.regions[R].co2), r);
  }
  assert.equal(f.ni.fuels_mw.hydro, 500);
  assert.equal(f.ni.fuels_mw.solar_embedded, 300);
  assert.equal(f.ni.fuels_mw.battery, 0, 'battery charging is not generation');
  // inverter-based: wind, grid and embedded solar, battery discharge, as a share of all generation
  assert.equal(f.ni.inverter_pct, Math.round(((200 + 10 + 300) / (100 + 500 + 200 + 10 + 300)) * 1000) / 10);
  assert.equal(f.ni.inverter_pct + f.ni.synchronous_pct, 100);
  assert.equal(f.ni.price_nzd_per_mwh, 120.46);
});

test('the six price nodes; Haywards and Benmore are the islands\' prices; a missing price is null', () => {
  const f = feed(live(), AT);
  assert.deepEqual(f.prices_nzd_per_mwh, { otahuhu: 130.1, whakamaru: null, haywards: 120.46, benmore: 80, islington: 85, invercargill: 79.99 });
  const D = live(); delete D.nodes;
  assert.equal(feed(D, AT).prices_nzd_per_mwh.otahuhu, null);
});

test('no embedded solar estimate: the figures that need it are null, not a figure that leaves it out', () => {
  const f = feed(live({ gap: true }), AT);
  for (const r of ['nz', 'ni']) {
    assert.equal(f[r].renewable_pct, null, r);
    assert.equal(f[r].inverter_pct, null, r);
    assert.equal(f[r].synchronous_pct, null, r);
    assert.equal(f[r].emissions_g_per_kwh, null, r);
    assert.equal(f[r].fuels_mw.solar_embedded, null, r);
  }
  assert.notEqual(f.si.renewable_pct, null);
  assert.equal(f.nz.demand_mw, 3000);
});

test('HVDC: size, direction and the signed northward figure', () => {
  assert.deepEqual(feed(live({ hvdc: 400 }), AT).hvdc, { mw: 400, direction: 'north', northward_mw: 400 });
  assert.deepEqual(feed(live({ hvdc: -250.4 }), AT).hvdc, { mw: 250, direction: 'south', northward_mw: -250 });
  assert.deepEqual(feed(live({ hvdc: 0.2 }), AT).hvdc, { mw: 0, direction: 'none', northward_mw: 0 });
});

test('time in New Zealand\'s own offset; live for 15 minutes, then delayed', () => {
  const f = feed(live(), AT);
  assert.equal(f.time, '2026-12-04T19:55:00+13:00');
  assert.equal(f.status, 'live');
  assert.equal(f.age_minutes, 7);
  const later = restamp(f, AT + 9 * 60e3);
  assert.deepEqual([later.status, later.age_minutes], ['delayed', 16]);
  assert.equal(later.time, f.time);
  assert.equal(nzTime(Date.UTC(2026, 6, 1, 0, 0)), '2026-07-01T12:00:00+12:00');   // winter: NZST
});
