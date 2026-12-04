// The live data feed, /data/now.json (design decision, 4 Dec 2026): the newest interval of tracker.json in a few
// hundred bytes, for Home Assistant's RESTful sensor and anything else that polls. Made by the Worker from tracker.json
// with the same sums as the Now page (summarise() in #lib/home/now.js), so the two always agree. Using Elenz describes it
// (/guide#feed); the fields are fixed once published: add new ones, never rename or remove one.
import { summarise } from '#lib/home/now.js';

export const FEED_URL = '/data/now.json';
export const FEED_VERSION = 1;
// as /now: data more than this old is "delayed"
export const LIVE_MINUTES = 15;
export const CREDIT = 'Elenz (elenz.co.nz), from Electricity Authority data, CC BY 4.0';
export const LICENCE = 'https://creativecommons.org/licenses/by/4.0/';

// generation by fuel, in the feed's names (tracker.json's keys on the right)
const FUELS = [['hydro', 'hydro'], ['geothermal', 'geo'], ['wind', 'wind'], ['solar_grid', 'solar'], ['solar_embedded', 'roof'],
  ['other_embedded', 'oemb'], ['bioenergy', 'bio'], ['waste_heat', 'waste'], ['gas', 'gas'], ['coal_gas_rankine', 'coal'],
  ['diesel', 'diesel'], ['battery', 'batt']];
// inverter-based: wind, solar (grid and embedded) and battery discharge, as the tracker's grouping (/methods/groupings)
const INVERTER = ['wind', 'solar', 'roof', 'batt'];

// the Prices tab's six nodes, north to south (#lib/prices/data.js); Haywards and Benmore are the islands' reference
// prices, so ni.price and si.price repeat them
const NODES = [['otahuhu', 'OTA'], ['whakamaru', 'WKM'], ['haywards', 'HAY'], ['benmore', 'BEN'], ['islington', 'ISL'], ['invercargill', 'INV']];

const mw = (x) => (x == null ? null : Math.round(x));
const one = (x) => (x == null ? null : Math.round(x * 10) / 10);
const cents = (x) => (x == null || x !== x ? null : Math.round(x * 100) / 100);   // NaN: no price for this interval
// an ISO time in New Zealand's own offset (+13:00 or +12:00), which Home Assistant's timestamp sensors read as is
export function nzTime(ms) {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-NZ', {
    timeZone: 'Pacific/Auckland', hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', timeZoneName: 'longOffset',
  }).formatToParts(new Date(ms)).map((p) => [p.type, p.value]));
  const off = parts.timeZoneName.replace('GMT', '') || '+00:00';
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}:${parts.second}${off}`;
}

function region(R, priced) {
  const f = R.fuels;
  const gen = R.gen;
  // the inverter share is of all generation, embedded solar included, so it waits for an estimate like the renewable share
  const inv = INVERTER.reduce((s, k) => s + Math.max(0, f[k] || 0), 0);
  const invPct = R.roof == null || gen <= 0 ? null : (inv / gen) * 100;
  const out = {
    generation_mw: mw(gen),
    demand_mw: mw(R.demand),
    renewable_pct: one(R.ren),
    inverter_pct: one(invPct),
    synchronous_pct: invPct == null ? null : one(100 - invPct),
    emissions_g_per_kwh: mw(R.co2),
  };
  if (priced) out.price_nzd_per_mwh = cents(R.price);
  out.fuels_mw = Object.fromEntries(FUELS.map(([name, k]) => [name, k === 'roof' && R.roof == null ? null : mw(Math.max(0, f[k] || 0))]));
  return out;
}

/** Sets status and age_minutes of a feed body made earlier (the Worker keeps one per tracker.json version). */
export function restamp(body, now = Date.now()) {
  const age = Math.max(0, Math.round((now - Date.parse(body.time)) / 60000));
  return { ...body, status: age < LIVE_MINUTES ? 'live' : 'delayed', age_minutes: age };
}

/** tracker.json -> the feed's body, for its newest interval (`time`, its start). `now` (ms) sets status and age_minutes. */
export function feed(D, now = Date.now()) {
  const s = summarise(D);
  const north = s.hvdc.mid;
  const j = D.N - 1;
  const node = (k) => cents(k === 'HAY' ? D.NI.price?.[j] : k === 'BEN' ? D.SI.price?.[j] : D.nodes?.[k]?.[j]);
  return restamp({
    version: FEED_VERSION,
    time: nzTime(s.t),
    status: null,
    age_minutes: null,
    nz: region(s.regions.NZ, false),
    ni: region(s.regions.NI, true),
    si: region(s.regions.SI, true),
    prices_nzd_per_mwh: Object.fromEntries(NODES.map(([name, k]) => [name, node(k)])),
    hvdc: { mw: mw(Math.abs(north)), direction: Math.round(north) === 0 ? 'none' : north > 0 ? 'north' : 'south', northward_mw: mw(north) },
    credit: CREDIT,
    licence: LICENCE,
    more: 'https://elenz.co.nz/guide#feed',
  }, now);
}
