// The plant pages (/plants/<slug>): whether they are public yet, and the words the pages build from Elenz's own data.
//
// PLANTS_PUBLIC (design decision, 17 Nov 2026): the pages were built on main but hidden while their facts and photos
// were checked batch by batch: noindex, out of the sitemap, no menu item and no links in. Switched on 23 Nov 2026 (the
// Elenz team looked over the pages): the flag is true, /plants, /plants/share and every page are in the sitemap
// (src/routes/sitemap.xml), Plants is in the menu (Masthead.svelte, between Records and Articles), plant names on Now
// and in the Tracker's plant view link to their pages (`plantHref` below), and LINZ Basemaps is named on the privacy
// page (the index map and a page's Map view load its tiles) and in the methods' source register. The index (/plants)
// drops its draft map points (its +page.server.ts). Setting this false hides everything again.
import { FUELS } from '#lib/tracker/fuels.js';
import { slug } from '#lib/site/viewurl.js';
import SLUGS from './slugs.json' with { type: 'json' };

export const PLANTS_PUBLIC = true;

const HAVE = new Set(SLUGS);
/** A plant's page address, from the tracker's plant name (its slug), or null while the pages are hidden or it has none.
 *  slugs.json is every page's slug, written with the pages by ingest/plant_pages.py (small, unlike index.json). */
export const plantHref = (/** @type {string} */ name) => (PLANTS_PUBLIC && HAVE.has(slug(name)) ? `/plants/${slug(name)}` : null);

// how the pages name a plant of each fuel: one, and several
const KIND = {
  hydro: ['Hydro station', 'hydro stations'], geo: ['Geothermal station', 'geothermal stations'],
  wind: ['Wind farm', 'wind farms'], solar: ['Solar farm', 'solar farms'], gas: ['Gas-fired station', 'gas-fired stations'],
  coal: ['Coal and gas station', 'coal and gas stations'], diesel: ['Diesel station', 'diesel stations'],
  oil: ['Oil-fired station', 'oil-fired stations'],
  batt: ['Battery', 'batteries'], bio: ['Bioenergy plant', 'bioenergy plants'], waste: ['Waste heat plant', 'waste heat plants'],
  cogen: ['Cogeneration plant', 'cogeneration plants']
};
// fuels the tracker doesn't have: only stations with no Elenz data use them (industrial cogeneration whose fuel isn't
// known; Marsden A's heavy fuel oil; ingest/plant_files.py NO_DATA_FUELS)
const EXTRA = { cogen: { k: 'cogen', name: 'Cogeneration', tok: '--muted' }, oil: { k: 'oil', name: 'Oil', tok: '--f-diesel' } };
// coal with no Elenz data is a closed city or state coal station (Meremere, Evans Bay, Kings Wharf), not a Huntly
// Rankine that also burns gas (design decision, 6 Dec 2026)
const COAL_ONLY = ['Coal-fired station', 'coal-fired stations'];
const pick = (fuel, elenz) => (fuel === 'coal' && elenz === false ? COAL_ONLY : KIND[fuel]);
export const kind = (fuel, elenz = true) => pick(fuel, elenz)?.[0] ?? 'Power station';
export const kinds = (fuel, elenz = true) => pick(fuel, elenz)?.[1] ?? 'power stations';
export const islandName = (isl) => (isl === 'SI' ? 'South Island' : isl === 'CI' ? 'Chatham Islands' : 'North Island');
export const fuelOf = (k) => FUELS.find((f) => f.k === k) ?? EXTRA[k] ?? { k, name: k, tok: '--muted' };
export const STATUS = { operating: 'Operating', closed: 'Closed', pending: 'Not generating yet' };

/** The line under a page's name: "Hydro station in the South Island, part of the Waitaki hydro scheme". */
export function subtitle(p) {
  const closed = p.status === 'closed' ? 'Closed ' + kind(p.fuel, p.elenz).toLowerCase() : kind(p.fuel, p.elenz);
  const scheme = p.scheme && p.scheme !== p.name ? `, part of the ${p.scheme} hydro scheme` : '';
  return `${closed} in the ${islandName(p.island)}${scheme}`;
}

/** The page's description for search results and link previews (110 to 160 characters, scripts/check-previews.js). */
export function description(p) {
  if (p.elenz === false) {
    // a station with no Elenz data (design decision, 30 Nov 2026): no output figures to offer
    const what = p.status === 'closed' ? `a closed ${kind(p.fuel, p.elenz).toLowerCase()}` : `a ${kind(p.fuel, p.elenz).toLowerCase()}`;
    const full = `${p.name}, ${what} in the ${islandName(p.island)}: where it is, who owns it and its capacity, with a source for every fact.`;
    return full.length <= 160 ? full : full.replace(', with a source for every fact', '');
  }
  const what = p.status === 'closed' ? `a closed ${kind(p.fuel, p.elenz).toLowerCase()}` : `a ${kind(p.fuel, p.elenz).toLowerCase()}`;
  const now = p.status === 'operating' ? 'its output now and in every year in our records' : 'its output in every year in our records';
  const full = `${p.name}, ${what} in the ${islandName(p.island)}: ${now}, its capacity factor and installed capacity.`;
  // a long name ("Fonterra Dairy – Whareroa") would pass 160 characters: drop the second "its"
  return full.length <= 160 ? full : full.replace(', its capacity factor', ', capacity factor');
}

// ---------- search engines (design decision, 3 Dec 2026) ----------
// People search for a plant with what it is in the words ("clyde dam", "huntly power station", "dannevirke solar
// farm"), so a page's <title> names the plant that way: the plant file's `title_name` where people know it by another
// name, otherwise its name with what it is added where the name doesn't already say.
const SUFFIX = { hydro: 'Power Station', geo: 'Power Station', gas: 'Power Station', coal: 'Power Station',
  diesel: 'Power Station', oil: 'Power Station', wind: 'Wind Farm', solar: 'Solar Farm', batt: 'Battery' };
// a name with one of these words already says what it is ("West Wind", "Falls Dam Hydro", "Bream Bay Peaker")
const SAYS = /\b(farm|station|stations|battery|plant|peaker|peakers|turbine|array|power|hydro|wind|solar|cogeneration|landfill)\b/i;

/** The plant's name as its page's title uses it: "Clyde Dam and Power Station", "Te Rere Hau Wind Farm",
 *  "Tararua Wind Farm stage I", "Kawerau Power Station (Onepu)", "Kaniere Forks and McKays Creek Power Stations". */
export function titleName(p) {
  if (p.title_name) return p.title_name;
  const add = SUFFIX[p.fuel];
  if (!add || SAYS.test(p.name) || / at /.test(p.name)) return p.name;
  const plural = / and /.test(p.name) && add === 'Power Station' ? 'Power Stations' : add;
  // a stage or a part in brackets goes after what it is: "Tararua stage I" -> "Tararua Wind Farm stage I",
  // "Kawerau (Onepu)" -> "Kawerau Power Station (Onepu)"
  const m = p.name.match(/^(.*?)(\s+(?:stage\b.*|\([^)]*\)))$/i);
  return m ? `${m[1]} ${plural}${m[2]}` : `${p.name} ${plural}`;
}

/** The page's title, before " · ELENZ": what the page offers, after the name. */
export function pageTitle(p) {
  const n = titleName(p);
  if (p.elenz === false || p.status === 'pending') return `${n} · New Zealand power plants`;
  return p.status === 'operating' ? `${n}: live output and history` : `${n}: output history`;
}

/** The page's structured data (schema.org JSON-LD) for search engines: the plant as a Place, and the page's
 *  breadcrumb. `site` is the site's address; `photo` a photo's address, if the page has one. */
export function structured(p, site, photo) {
  const url = `${site}/plants/${p.slug}`;
  const names = [...new Set([titleName(p), ...(p.other_names ?? [])])].filter((n) => n !== p.name);
  const wd = p.wikidata ? [].concat(p.wikidata).map((q) => `https://www.wikidata.org/wiki/${q}`) : [];
  const region = p.facts?.find((f) => f.k === 'region')?.value;
  const place = {
    '@type': 'Place',
    '@id': `${url}#plant`,
    name: p.name,
    ...(names.length ? { alternateName: names } : {}),
    description: description(p),
    url,
    ...(photo ? { image: photo } : {}),
    ...(p.location ? { geo: { '@type': 'GeoCoordinates', latitude: p.location.lat, longitude: p.location.lon } } : {}),
    address: { '@type': 'PostalAddress', ...(region ? { addressRegion: region } : {}), addressCountry: 'NZ' },
    ...(p.mw ? { additionalProperty: [{ '@type': 'PropertyValue', name: 'Installed capacity', value: p.mw, unitText: 'MW' }] } : {}),
    ...(wd.length ? { sameAs: wd } : {})
  };
  const fuel = fuelOf(p.fuel);
  const crumbs = {
    '@type': 'BreadcrumbList',
    itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Plants', item: `${site}/plants` },
      { '@type': 'ListItem', position: 2, name: fuel.name, item: `${site}/plants?fuel=${p.fuel}` },
      { '@type': 'ListItem', position: 3, name: p.name, item: url }
    ]
  };
  return { '@context': 'https://schema.org', '@graph': [place, crumbs] };
}

/** JSON for a <script type="application/ld+json">, safe inside HTML ("<" escaped, so no "</script>" can close it). */
export const ldJson = (o) => JSON.stringify(o).replace(/</g, '\\u003c');
