// The plant index (/plants): its rows, filters, sort and the settings it keeps in the address. Pure, so
// tests/plants.test.js can check it. The rows come from src/lib/plants/index.json (ingest/plant_pages.py); the Now
// column from tracker.json's newest interval. docs/architecture.md, Plant pages.
import { fuelOf } from './registry.js';
import { slug } from '#lib/site/viewurl.js';
import { withOemb } from '#lib/tracker/oemb.js';

export const OTHER = 'Other generators';
// the fuels in the index's filter order (the mock-up's), then any other
const FUEL_ORDER = ['hydro', 'geo', 'wind', 'solar', 'gas', 'batt', 'coal', 'waste', 'bio', 'diesel', 'oil', 'cogen'];
export const SORTS = { mw: 'Installed', now: 'Now', name: 'Plant', fuel: 'Fuel', island: 'Island', owner: 'Owner', commissioned: 'Commissioned' };
const TEXT_SORT = new Set(['name', 'fuel', 'island', 'owner']);   // A to Z first; numbers start largest first

/** @typedef {{ lat: number, lon: number, basis: string, checked: boolean }} Point */
/** @typedef {{ kind: string, file: string, credit: string }} Thumb */
/** @typedef {{ slug: string, name: string, plant: string, fuel: string, island: string, status: string, mw: number | null,
 *   owner: string, commissioned: string | null, closed: string | null, reviewed: boolean, elenz?: boolean, pt: Point | null,
 *   thumb?: Thumb | null, overview?: string, aka?: string[], also?: string[] }} Plant */
/** fuels: the fuels shown, null for all of them ([] shows none); a plant with other fuels (`also`) shows under any of its
 *  fuels (design decision, 4 Dec 2026). closed: '' operating only, 'all' with the closed ones,
 *  'only' the closed ones alone. data: '' every plant, 'elenz' the plants in Elenz's data, 'facts' the stations with no
 *  Elenz data (their pages are facts only: design decision, 30 Nov 2026). size: what a map dot's size shows, installed
 *  MW or output now.
 *  @typedef {{ fuels: string[] | null, island: string, owner: string, closed: string, data: string, text: string, by: string, asc: boolean,
 *   sel: string, size: string }} Settings */

export const DEFAULTS = /** @type {Settings} */ ({ fuels: null, island: '', owner: '', closed: '', data: '', text: '', by: 'mw', asc: false, sel: '', size: 'mw' });
export const CLOSED = { '': 'Operating', all: 'Operating and closed', only: 'Closed only' };
// the Output filter (named Data until 4 Dec 2026; the address keeps its old keys so links still work). Not "dispatched":
// Elenz's metered embedded plants aren't dispatched either, yet have output figures (test report, 4 Dec 2026).
export const DATA = { '': 'All plants', elenz: 'Tracked by Elenz', facts: 'Not tracked' };
/** True for a station with no Elenz data (a page of facts, with no live panel or history). */
export const factsOnly = (/** @type {Plant} */ p) => p.elenz === false;

/** Every fuel a plant has: its main one first, then its others. */
export const fuelsAt = (/** @type {Plant} */ p) => (p.also?.length ? [p.fuel, ...p.also] : [p.fuel]);
/** True if the plant shows with these fuels on (null: all of them). */
export const hasFuel = (/** @type {Plant} */ p, /** @type {string[] | null} */ fuels) => !fuels || fuelsAt(p).some((k) => fuels.includes(k));
/** The fuel a plant shows as (its colour and name): its main one, unless only its other fuels are filtered on. */
export const shownFuel = (/** @type {Plant} */ p, /** @type {string[] | null} */ fuels) =>
  !fuels || fuels.includes(p.fuel) ? p.fuel : (p.also ?? []).find((k) => fuels.includes(k)) ?? p.fuel;

/** The fuels present, in filter order: [{k, name, tok}]. */
export function fuelsOf(/** @type {Plant[]} */ plants) {
  const have = new Set(plants.flatMap(fuelsAt));
  const order = [...FUEL_ORDER, ...[...have].filter((k) => !FUEL_ORDER.includes(k)).sort()];
  return order.filter((k) => have.has(k)).map((k) => ({ k, name: fuelName(k), tok: fuelOf(k).tok }));
}

/** Fuel names as the index shows them (the tracker's, without its grid and Rankine qualifiers). */
export const fuelName = (/** @type {string} */ k) => ({ solar: 'Solar', coal: 'Coal/gas' })[k] ?? fuelOf(k).name;

/** Owners A to Z, "Other generators" last. */
export function ownersOf(/** @type {Plant[]} */ plants) {
  return [...new Set(plants.map((p) => p.owner))].sort((a, b) => (a === OTHER ? 1 : b === OTHER ? -1 : a.localeCompare(b)));
}

/** The settings from the address; anything unknown falls back to its default. */
export function readSettings(/** @type {string} */ search, /** @type {Plant[]} */ plants) {
  const q = new URLSearchParams(search || '');
  const get = (/** @type {string} */ k) => q.get(k) || '';
  const fuels = new Set(plants.flatMap(fuelsAt)), owners = new Set(plants.map((p) => slug(p.owner)));
  const slugs = new Set(plants.map((p) => p.slug));
  const [by, dir] = get('sort').split('-');
  const ok = by in SORTS;
  const fs = get('fuel') === 'none' ? [] : get('fuel').split(',').filter((k) => fuels.has(k));
  return {
    fuels: get('fuel') === 'none' ? [] : fs.length && fs.length < fuels.size ? [...new Set(fs)] : null,
    island: ['NI', 'SI'].includes(get('island').toUpperCase()) ? get('island').toUpperCase() : '',
    owner: owners.has(get('owner')) ? get('owner') : '',
    closed: q.get('closed') === '1' || q.get('closed') === 'all' ? 'all' : q.get('closed') === 'only' ? 'only' : '',
    data: ['elenz', 'facts'].includes(get('data')) ? get('data') : '',
    text: get('q').slice(0, 40),
    by: ok ? by : 'mw',
    asc: ok ? (dir === 'asc' ? true : dir === 'desc' ? false : TEXT_SORT.has(by)) : false,
    sel: slugs.has(get('plant')) ? get('plant') : '',
    size: get('size') === 'now' ? 'now' : 'mw',
  };
}

/** The settings as the page's query ('' when all are defaults). */
export function writeSettings(/** @type {Settings} */ s) {
  const q = new URLSearchParams();
  if (s.fuels) q.set('fuel', s.fuels.length ? s.fuels.join(',') : 'none');
  if (s.island) q.set('island', s.island);
  if (s.owner) q.set('owner', s.owner);
  if (s.closed) q.set('closed', s.closed === 'all' ? '1' : 'only');
  if (s.data) q.set('data', s.data);
  if (s.text.trim()) q.set('q', s.text.trim());
  if (s.by !== 'mw' || s.asc) q.set('sort', s.asc === TEXT_SORT.has(s.by) ? s.by : `${s.by}-${s.asc ? 'asc' : 'desc'}`);
  if (s.sel) q.set('plant', s.sel);
  if (s.size === 'now') q.set('size', 'now');
  const out = q.toString().replace(/%2C/g, ',');   // fuel=wind,solar reads better than wind%2Csolar
  return out ? `?${out}` : '';
}

const norm = (/** @type {any} */ x) => String(x).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

/** True if the text is in the plant's name or one of its other names (Find; macrons and case don't matter). */
export const matches = (/** @type {Plant} */ p, /** @type {string} */ text) => {
  const t = norm(text.trim());
  return !t || norm(p.name).includes(t) || (p.aka ?? []).some((n) => norm(n).includes(t));
};
/** The other name Find matched, when the plant's own name doesn't hold the text (shown beside the name). */
export const akaHit = (/** @type {Plant} */ p, /** @type {string} */ text) => {
  const t = norm(text.trim());
  return !t || norm(p.name).includes(t) ? null : (p.aka ?? []).find((n) => norm(n).includes(t)) ?? null;
};

/** Plants passing every filter but fuel (the fuel buttons count these). */
export function filtered(/** @type {Plant[]} */ plants, /** @type {Settings} */ s) {
  return plants.filter((p) => (s.closed === 'all' || (p.status === 'closed') === (s.closed === 'only')) && (!s.island || p.island === s.island)
    && (!s.owner || slug(p.owner) === s.owner) && (!s.data || factsOnly(p) === (s.data === 'facts'))
    && matches(p, s.text));
}

/** The table's rows: the filters, then the sort (largest installed MW breaks ties, then the name). */
export function pick(/** @type {Plant[]} */ plants, /** @type {Settings} */ s, /** @type {Map<string, number>} */ now = new Map()) {
  const rows = filtered(plants, s).filter((p) => hasFuel(p, s.fuels));
  const val = (/** @type {Plant} */ p) => {
    switch (s.by) {
      case 'name': return norm(p.name);
      case 'fuel': return norm(fuelName(shownFuel(p, s.fuels)));
      case 'island': return p.island;
      case 'owner': return p.owner === OTHER ? '￿' : norm(p.owner);
      case 'now': return p.status === 'closed' ? null : now.get(p.plant) ?? null;
      case 'commissioned': return p.commissioned;
      default: return p.mw;
    }
  };
  return rows.sort((a, b) => {
    const x = val(a), y = val(b);
    if (x !== y) {
      if (x == null) return 1;   // no value goes last either way
      if (y == null) return -1;
      return (x < y ? -1 : 1) * (s.asc ? 1 : -1);
    }
    return (b.mw ?? 0) - (a.mw ?? 0) || norm(a.name).localeCompare(norm(b.name));
  });
}

/** {plant name: MW} at tracker.json's newest interval. */
export function nowMw(/** @type {any} */ D) {
  const out = new Map();
  if (!D?.plants) return out;
  withOemb(D);
  const j = D.N - 1;
  for (const p of D.plants) if (p.s?.length) out.set(p.name, p.s[j] ?? 0);
  return out;
}

/** The fuels shown after its square is clicked (as the tracker's legend squares): that fuel on or off, the rest kept.
 *  null when every fuel is on again. `all` is every fuel the index has. */
export function toggleFuel(/** @type {string[] | null} */ fuels, /** @type {string} */ k, /** @type {string[]} */ all) {
  const on = new Set(fuels ?? all);
  if (on.has(k)) on.delete(k); else on.add(k);
  return all.every((x) => on.has(x)) ? null : all.filter((x) => on.has(x));
}

/** The fuels shown after its name is clicked: that fuel alone, or every fuel again if it was already alone. */
export const onlyFuel = (/** @type {string[] | null} */ fuels, /** @type {string} */ k) => (fuels?.length === 1 && fuels[0] === k ? null : [k]);

/** A dot's diameter in px for its installed MW: area grows with MW (10 MW ≈ 9 px, 500 MW ≈ 32 px, as the key). */
export const dotSize = (/** @type {number | null} */ mw) => Math.round(5 + Math.sqrt(Math.max(0, mw ?? 0)) * 1.2);

/** The status as the table words it: "Operating", "Closed 2015", "Not generating yet". */
export const statusText = (/** @type {Plant} */ p) => (p.status === 'closed' ? `Closed${p.closed ? ' ' + p.closed : ''}` : p.status === 'pending' ? 'Not generating yet' : 'Operating');
