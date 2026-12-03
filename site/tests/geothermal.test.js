// Tests for the geothermal factors by year (src/lib/tracker/emissions.js): run with `npm test`.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { geoAt, geoEf, geoScale, GEO_SCALE, GEO_YEAR_COLS, GEO_YEARS } from '#lib/tracker/emissions.js';

const mid = (y, m = 6) => Date.UTC(y, m, 15) - 13 * 3600e3;   // the 15th, NZ time
const g = (name, y, m) => Math.round(geoEf(name, mid(y, m)) * 1e4) / 10;   // g CO₂e/kWh to 0.1

test('every station row has one figure or null for each year column', () => {
  for (const [k, row] of Object.entries(GEO_YEARS)) {
    assert.equal(row.length, GEO_YEAR_COLS.length, k);
    assert.ok(row.some((v) => v !== null), k);
  }
  GEO_YEAR_COLS.forEach((y, i) => i && assert.equal(y, GEO_YEAR_COLS[i - 1] + 1));
});

test('a gap takes the latest earlier figure, or before the first figure the earliest', () => {
  const row = [null, 10, null, 30];   // 2010-2013
  assert.equal(geoAt(row, 2005), 10);
  assert.equal(geoAt(row, 2010), 10);
  assert.equal(geoAt(row, 2012), 10);
  assert.equal(geoAt(row, 2013), 30);
  assert.equal(geoAt(row, 2030), 30);
});

test('published years use the NZGA figure as is', () => {
  assert.equal(g('Ōhaaki', 2015), 376);
  assert.equal(g('Ōhaaki', 2013), 434);   // 2013 not published: 2012's
  assert.equal(g('Ōhaaki', 2024), 301);
  assert.equal(g('Ōhaaki', 2026), 301);   // newest carried forward
  assert.equal(g('Rotokawa', 2021), 80);
  assert.equal(g('Ngā Tamariki', 2013), 82);   // before its first figure: its earliest (2014)
});

test('before 2010 the earliest figures are scaled by year', () => {
  assert.equal(geoScale(2010), 1);
  assert.equal(geoScale(2005), GEO_SCALE[2005]);
  assert.equal(g('Ōhaaki', 2005), Math.round(525 * GEO_SCALE[2005] * 10) / 10);
  assert.equal(g('Rotokawa', 2005), Math.round(150 * GEO_SCALE[2005] * 10) / 10);
  for (let y = 1997; y < GEO_YEAR_COLS[0]; y++) assert.ok(GEO_SCALE[y] > 0.5 && GEO_SCALE[y] < 2, String(y));
});

test("generators' own figures still take over", () => {
  assert.equal(g('Ngāwhā', 2025), 0);           // Top Energy, from 2024
  assert.equal(g('Te Huka', 2025, 0), 4.4);     // Contact, year to June 2025
  assert.equal(g('Wairakei', 2021), 19);        // NZGA before Contact's figures start (July 2022)
});
