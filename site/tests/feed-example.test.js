// Tests for the full Home Assistant example in Using Elenz (/guide#feed-example): the two download files in
// static/guide/home-assistant/. Run with `npm test`. They are checked against the feed itself, so a field the feed
// drops or renames, or a sensor the dashboard names but the sensors file doesn't make, fails here, not in someone's
// Home Assistant.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { feed, FEED_URL } from '#lib/site/feed.js';

const DIR = new URL('../static/guide/home-assistant/', import.meta.url);
const SENSORS = readFileSync(new URL('elenz.yaml', DIR), 'utf8');
const DASHBOARD = readFileSync(new URL('elenz-dashboard.yaml', DIR), 'utf8');
const GUIDE = readFileSync(new URL('../src/routes/(docs)/guide/+page.svelte', import.meta.url), 'utf8');

// an hour of 5-minute data, as feed.test.js
function live() {
  const N = 12, z = () => new Array(N).fill(0), c = (v) => new Array(N).fill(v);
  const isl = (hydro) => ({ geo: z(), bio: z(), waste: z(), coal: z(), gas: c(100), diesel: z(), hydro: c(hydro), wind: c(200), solar: c(10), batt: c(5),
    roof: c(30), roofU: c(3), metered: c(1500), underlying: c(1530), tiwai: z(), price: c(100), hvdc: z() });
  return { t0: Date.UTC(2026, 11, 4, 6, 0), step: 300e3, N, NI: isl(500), SI: isl(1500), hvdcN: c(300), plants: [], meta: { end: Date.UTC(2026, 11, 4, 6, 55) }, nodes: {} };
}
const BODY = feed(live(), Date.UTC(2026, 11, 4, 7, 0));
// the sensors in a REST package: name, unique_id and every value_json path its templates read
function sensors(text) {
  return text.split(/\n\s+- name: /).slice(1).map((chunk) => ({
    name: chunk.split('\n')[0].trim(),
    id: (chunk.match(/unique_id: (\S+)/) || [])[1],
    paths: [...chunk.matchAll(/value_json\.([\w.]+)/g)].map((m) => m[1]),
  }));
}
const slug = (name) => 'sensor.' + name.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '');

test('the sensors file reads the live feed, and every figure it reads is in the feed', () => {
  assert.match(SENSORS, new RegExp(`^  - resource: https://elenz\\.co\\.nz${FEED_URL.replace('.', '\\.')}$`, 'm'));
  assert.match(SENSORS, /^rest:$/m, 'rest: at the left edge');
  assert.match(SENSORS, /scan_interval: 300/);
  const list = sensors(SENSORS);
  assert.equal(list.length, 16);
  for (const s of list) {
    assert.ok(s.paths.length, `${s.name} reads nothing`);
    for (const p of s.paths) {
      const v = p.split('.').reduce((o, k) => (o == null ? undefined : o[k]), BODY);
      assert.notEqual(v, undefined, `${s.name}: value_json.${p} isn't in the feed`);
    }
  }
  assert.equal(new Set(list.map((s) => s.id)).size, list.length, 'unique_ids differ');
});

test('the guide\'s short example uses the same names and unique_ids as the full sensors file', () => {
  const short = sensors(GUIDE.slice(GUIDE.indexOf('const HA = `'), GUIDE.indexOf('`;', GUIDE.indexOf('const HA = `'))));
  assert.equal(short.length, 4);
  const full = new Map(sensors(SENSORS).map((s) => [s.id, s.name]));
  for (const s of short) assert.equal(full.get(s.id), s.name, s.id);
});

test('every sensor the dashboard shows is one the sensors file makes', () => {
  const made = new Set(sensors(SENSORS).map((s) => slug(s.name)));
  const shown = new Set([...DASHBOARD.matchAll(/entity: (sensor\.\w+)/g)].map((m) => m[1]));
  assert.ok(shown.size >= 16, `${shown.size} sensors shown`);
  for (const e of shown) assert.ok(made.has(e), `${e} isn't made by elenz.yaml`);
  assert.match(DASHBOARD, /type: custom:apexcharts-card/);
  assert.match(DASHBOARD, /^# .*ApexCharts card/m, 'the file says it needs ApexCharts card');
  assert.match(DASHBOARD, /CC BY 4\.0/);
});

test('the fuel sensors cover every fuel in the feed, so they add up to NZ generation', () => {
  const used = new Set(sensors(SENSORS).flatMap((x) => x.paths).filter((p) => p.startsWith('nz.fuels_mw.')).map((p) => p.slice(12)));
  assert.deepEqual([...used].sort(), Object.keys(BODY.nz.fuels_mw).sort());
});

test('the generation graph stacks: one stack group, columns, groups on a fixed tick', () => {
  const card = DASHBOARD.slice(DASHBOARD.indexOf('title: Generation by fuel'), DASHBOARD.indexOf('title: Wholesale prices'));
  // ApexCharts stacks only columns in a chart whose series set their own type, and only within one stack group;
  // the groups line up across series only when the graph starts on a fixed tick (span)
  const series = card.split('\n      - entity: ').slice(1);
  assert.equal(series.length, 8);
  for (const x of series) {
    assert.match(x, /type: column/);
    assert.match(x, /stack_group: fuels/);
  }
  assert.match(card, /stacked: true/);
  assert.match(card, /span:\n\s+end: hour/);
});

test('the guide links both files for download', () => {
  for (const f of ['elenz.yaml', 'elenz-dashboard.yaml']) assert.match(GUIDE, new RegExp(`href="/guide/home-assistant/${f.replace('.', '\\.')}" download`));
});
