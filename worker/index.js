// The Elenz Worker.
//  fetch:     serves the site's static files, except /data/tracker.json and /data/history/*, which come from
//             Workers KV (written by the GitHub Actions jobs). Until KV has data, the bundled snapshot is served for
//             tracker.json; history returns 404 until the first history run. tracker.json carries an ETag (the
//             version tag the live job stores as KV metadata) and answers If-None-Match with 304.
//  health:    /data/health is 200 while live data and history are fresh, 503 with the reasons when not (for an
//             outside uptime monitor, which still works if the cron below stops).
//  scheduled: asks GitHub to run the data jobs. Every 5 minutes: the live update (update-data.yml), which waits
//             for the interval that has just begun (the EMI API publishes each 1-2 minutes after it starts). Every 6 hours:
//             the history update (history.yml), which adds newly published daily dispatch files, and the offers job
//             (offers.yml), which adds newly published daily offers files. GitHub's own
//             schedule is unreliable for new repositories; on-demand runs start within seconds. Every 15 minutes
//             (at :10, :25, :40, :55) also the watchdog (watchdog.yml), which raises an issue when data goes stale.
//             Needs the Worker secret GITHUB_TOKEN: a fine-grained token for elenz-nz/elenz with Actions: read and write.
//  previews: the tracker's pages (/tracker, /tracker/prices) pass through the Worker too ("run_worker_first" in
//             wrangler.jsonc), which puts what a linked view shows into the page title, og:title and og:url, e.g.
//             "Wind generation · North Island · 7 days to 18 Oct 2026", from its address (site/src/lib/site/viewurl.js,
//             shared with the pages). The pages are prerendered, so they can't do it themselves.
//  beats:     POST /data/beat, the heartbeat from /now, /dashboard and /landscape while they're open (every 5 minutes,
//             site/src/lib/site/beat.js), written to Workers Analytics Engine (binding BEATS, dataset elenz_beats) so the
//             Elenz team can see how many screens are left open, and when. Only on elenz.co.nz; anything else posted is dropped.
//  screens:   GET /data/screens?key=..., a private page of those heartbeats for the Elenz team (worker/screens.js).
//  research:  /plants/research, the private plant research page (prerendered by the site): on elenz.co.nz only with
//             ?key=<SCREENS_KEY>, else the not-found page; on previews without a key, so a batch's preview shows it.
//  notes:     /data/plant-notes, the Elenz team's own notes on each plant, written on the research page and kept in KV
//             (worker/notes.js); every request needs SCREENS_KEY, on every host.
//  feed:      GET /data/now.json, the live data feed for Home Assistant and the like (site/src/lib/site/feed.js): the
//             newest interval of tracker.json in about 1.5 KB, worked out once per tracker.json version and kept in the
//             Cache API, so polling never parses the whole file. Each request on elenz.co.nz is counted in Workers
//             Analytics Engine (binding FEED_HITS, dataset elenz_feed): only whether it came from Home Assistant,
//             another app or a browser, and whether it was answered; read on the screens page.
//  tests:    worker/tests/worker.test.js runs this file in Cloudflare's own runtime (cd worker && npm ci && npm test).
import { readQuery, writeQuery, describe, SITE_URL } from '../site/src/lib/site/viewurl.js';
import { RECORD_PAGE, RECORD_IMAGE, recordPage, recordImage } from './og.js';
import { BEAT_URL, readBeat } from '../site/src/lib/site/beat.js';
import { SCREENS_URL, screens, keyMatches } from './screens.js';
import { NOTES_URL, plantNotes } from './notes.js';
import { readUpTo } from './body.js';
import { FEED_URL, FEED_VERSION, feed, restamp } from '../site/src/lib/site/feed.js';

const WORKFLOWS = 'https://api.github.com/repos/elenz-nz/elenz/actions/workflows';
const HISTORY_CRON = '40 */6 * * *'; // must match wrangler.jsonc
const RETRY_MS = 3000;   // wait before trying a failed dispatch again
// history files the site may request: the index, all days, one half-hourly file per month, the records, each plant's
// output by month (ingest/plant_history.py, for the plant pages) and the offered capacity (ingest/offered.py: one file
// per month and all days)
// /data/health: the same limits as the GitHub watchdog (watchdog.yml)
const HEALTH = { liveMinutes: 60, historyDays: 5, rebuildDays: 12, triggerMinutes: 15 };   // history may lag up to rebuildDays during a rebuild
// GitHub now and then answers one dispatch with HTTP 500 (4 Nov 2026 22:45 NZDT, 6 Nov 05:15, 7 Nov 12:45) and takes the
// next one 5 minutes later, so a failed start is retried once, and reported only once failures have lasted triggerMinutes.
// liveMinutes was 45 until 7 Nov 2026: the EMI feed stalled for ~50 minutes late on the mornings of 4 and 5 Nov
const HISTORY_FILE = /^\/data\/history\/(index\.json|progress\.json|day\.json|records\.json|records-detail\.json|hh\/\d{4}-\d{2}\.json|tod\.json|plants\.json|off\/(?:\d{4}-\d{2}|days)\.json)$/;

// ---------- link previews for the tracker's pages ----------
// The pages carry their own preview tags (site/src/lib/site/Preview.svelte); for a linked view the Worker puts what
// the view shows into the title, og:title and og:url, e.g. "Wind generation · North Island · 7 days to 18 Oct 2026".
const PREVIEW_TABS = { '/tracker': 'generation', '/tracker/prices': 'prices' };
function withPreview(res, tab, url) {
  if (url.search.length < 2 || !res.ok || !(res.headers.get('content-type') || '').includes('text/html')) return res;
  // the preview's address is the view's tidy form (unknown keys dropped)
  const q = readQuery(url.search), qs = writeQuery(q, { tDay: !/T\d/.test(url.searchParams.get('t') || '') });
  const title = `${describe(tab, q)} · ELENZ`;
  return new HTMLRewriter()
    .on('title', { element(el) { el.setInnerContent(title); } })
    .on('meta[property="og:title"]', { element(el) { el.setAttribute('content', title); } })
    .on('meta[property="og:url"]', { element(el) { el.setAttribute('content', SITE_URL + url.pathname + (qs ? '?' + qs : '')); } })
    .transform(res);
}

// ---------- heartbeats ----------
// One row per beat in Workers Analytics Engine (included in Workers Paid: 10 million rows a month; a screen open all
// month is ~8,600). Columns: index1 the page load's random ID; blob1 page, blob2 'visible' or 'hidden', blob3 'kiosk' or
// 'page', blob4 the visitor's country (Cloudflare's two letters, as the visit counters record); double1 minutes open.
// How to read them: docs/architecture.md (Worker). Always answers 204, so a page learns nothing from the reply.
const noContent = () => new Response(null, { status: 204, headers: { 'cache-control': 'no-store' } });
async function beat(request, env, url) {
  if (request.method !== 'POST') return new Response(null, { status: 405, headers: { allow: 'POST' } });
  if (url.hostname !== SITE_HOST || !env.BEATS || Number(request.headers.get('content-length') || 0) > 200) return noContent();
  const b = readBeat(await readUpTo(request, 200));
  if (b) {
    try {
      env.BEATS.writeDataPoint({
        indexes: [b.id],
        blobs: [b.page, b.visible ? 'visible' : 'hidden', b.kiosk ? 'kiosk' : 'page', (request.cf && request.cf.country) || ''],
        doubles: [b.minutes],
      });
    } catch (e) {
      console.log(`heartbeat not stored: ${e && e.message}`);
    }
  }
  return noContent();
}

// ---------- security headers ----------
// The same list as site/static/_headers, which covers the static files; Cloudflare doesn't apply that file to responses
// the Worker makes itself. worker/tests/worker.test.js checks the two agree. frame-ancestors is the only CSP rule: it stops
// other sites framing Elenz and restricts no scripts or styles. Screen wake lock and sharing stay allowed (/now's Keep
// screen on, the Share buttons).
export const SECURITY_HEADERS = {
  // the same policy as site/static/_headers (see the note there)
  'Content-Security-Policy': "default-src 'self'; script-src 'self' 'unsafe-inline' https://static.cloudflareinsights.com https://cloud.umami.is; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https://basemaps.linz.govt.nz; font-src 'self' data:; connect-src 'self' https://basemaps.linz.govt.nz https://cloudflareinsights.com https://cloud.umami.is https://gateway.umami.is https://api-gateway.umami.dev; worker-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'",
  'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), payment=(), usb=()',
  'Referrer-Policy': 'strict-origin-when-cross-origin',
  'Strict-Transport-Security': 'max-age=31536000',
  'X-Content-Type-Options': 'nosniff',
};

// ---------- the plant research page ----------
// /plants/research (site/src/routes/plants/research/, design decision 17 Nov 2026) shows every plant file's facts, checked
// or not, for the Elenz team. Its data is already public in the repository, but unchecked facts on elenz.co.nz could be
// read as Elenz's, so there it needs the same key as /data/screens (?key=<SCREENS_KEY>, a Worker secret) and anything
// else gets the site's not-found page. On a branch preview it opens without one: a research batch's pull request is
// reviewed there, previews may not carry the Worker's secrets, and they are noindex anyway. The page is never cached
// or indexed, sends no referrer, and loses its two visit counters (Cloudflare Web Analytics and Umami), so the team's
// visits aren't counted and the key never reaches them. Its __data.json is behind the same check.
// Only a branch preview's own address opens it without the key: any other host the Worker is reached by (elenz.co.nz,
// or the same name written another way) needs the key.
export const RESEARCH = /^\/plants\/research(?:\.html|\/.*)?$/;
const COUNTERS = ['script[src*="cloudflareinsights.com"]', 'script[src*="umami.is"]'];
// a branch preview's address: https://<branch>-elenz.elenz.workers.dev (wrangler.jsonc, preview_urls)
export const isPreview = (host) => /^[a-z0-9-]+-elenz\.elenz\.workers\.dev$/.test(host);
async function research(request, env, url) {
  const open = isPreview(url.hostname) || (await keyMatches(url.searchParams.get('key'), env.SCREENS_KEY));
  if (!open || !['GET', 'HEAD'].includes(request.method)) {
    const nf = await env.ASSETS.fetch(new Request(new URL('/404-not-a-page', url)));
    return new Response(nf.body, { status: 404, headers: { 'content-type': nf.headers.get('content-type') || 'text/html; charset=utf-8', 'cache-control': 'no-store' } });
  }
  const res = await env.ASSETS.fetch(request);
  const out = new Response(res.body, res);
  out.headers.set('cache-control', 'no-store');
  out.headers.set('X-Robots-Tag', 'noindex, nofollow');
  if (!(out.headers.get('content-type') || '').includes('text/html')) return out;
  let rw = new HTMLRewriter();
  for (const sel of COUNTERS) rw = rw.on(sel, { element(el) { el.remove(); } });
  return rw.transform(out);
}

// ---------- noindex off the real site ----------
// Branch previews (https://<branch>-elenz.elenz.workers.dev) serve the whole site with live data; Google must not index
// them as copies. Static files get the header from site/static/_headers, which Cloudflare doesn't apply to responses
// the Worker makes, so the Worker adds it to its own (the tracker's pages and /data/*) on any other host.
const SITE_HOST = new URL(SITE_URL).hostname;
function finish(res, url) {
  const out = new Response(res.body, res);
  for (const [k, v] of Object.entries(SECURITY_HEADERS)) out.headers.set(k, v);
  if (url.hostname !== SITE_HOST && !out.headers.has('X-Robots-Tag')) out.headers.set('X-Robots-Tag', 'noindex');
  if (RESEARCH.test(url.pathname)) out.headers.set('Referrer-Policy', 'no-referrer');
  return out;
}

// ---------- when KV refuses a read ----------
// A daily limit or an outage makes a KV read throw. Without this the visitor gets Cloudflare's error page; with it the
// tracker falls back to the bundled snapshot, history answers 503, and /data/health says what's wrong.
async function kv(read, fallback = null) {
  try {
    return await read();
  } catch (e) {
    console.log(`KV read failed: ${e && e.message}`);
    return fallback;
  }
}
const unavailable = () => new Response('{"error":"not available right now"}', {
  status: 503,
  headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', 'retry-after': '300' },
});

// ---------- the live data feed ----------
// /data/now.json (design decision, 4 Dec 2026; /guide#feed). tracker.json is ~1 MB, so the feed is worked out once per
// version (the live job's tag, KV metadata) and kept in this data centre's cache under that version; a request reads
// only the tag, then the small cached body, and sets its age. Where the Cache API keeps nothing (a preview's
// workers.dev address), it is worked out each time. No KV data, or KV refusing the read: 503, never the bundled
// snapshot, which would be days old.
const FEED_HEADERS = {
  'content-type': 'application/json; charset=utf-8',
  // Home Assistant polls; new data comes every 5 minutes
  'cache-control': 'public, max-age=60',
  'access-control-allow-origin': '*',
};
async function liveFeed(request, env, ctx) {
  if (!['GET', 'HEAD'].includes(request.method)) return new Response(null, { status: 405, headers: { allow: 'GET, HEAD' } });
  const tag = await kv(() => env.DATA.getWithMetadata('tracker.json', { type: 'stream', cacheTtl: 30 }), false);
  if (!tag || !tag.value) return unavailable();
  const v = tag.metadata && tag.metadata.v;
  const store = typeof caches !== 'undefined' ? caches.default : null;
  const key = v && store ? new Request(`${SITE_URL}/__feed/v${FEED_VERSION}/${encodeURIComponent(v)}`) : null;
  let body = null;
  if (key) {
    const hit = await store.match(key).catch(() => null);
    if (hit) body = await hit.json().catch(() => null);
  }
  if (body) await tag.value.cancel();
  else {
    let D;
    try {
      D = await new Response(tag.value).json();
      body = feed(D);
    } catch (e) {
      console.log(`feed not made: ${e && e.message}`);
      return unavailable();
    }
    if (key) {
      const put = store.put(key, new Response(JSON.stringify(body), { headers: { 'content-type': 'application/json', 'cache-control': 'max-age=900' } }));
      if (ctx && ctx.waitUntil) ctx.waitUntil(put.catch(() => {})); else await put.catch(() => {});
    }
  }
  const text = JSON.stringify(restamp(body));
  return new Response(request.method === 'HEAD' ? null : text, { headers: FEED_HEADERS });
}

// ---------- counting the feed's use ----------
// Each Home Assistant that uses the feed polls it every 5 minutes, so requests per day ÷ 288 estimate how many use it
// (design decision, 5 Dec 2026; shown on the screens page, worker/screens.js). One row per GET or HEAD on elenz.co.nz in
// Workers Analytics Engine (binding FEED_HITS, dataset elenz_feed): index1 and blob1 the kind of client, blob2 'ok' or
// 'unavailable' (the 503). Nothing else about the request is kept: no IP address, country or user agent. The kind
// is read from the user agent and only the word is stored: Home Assistant's REST sensor sends "HomeAssistant/<version>
// aiohttp/…"; a browser's starts "Mozilla/"; anything else (curl, Node-RED, scripts, crawlers) is 'app'. A failed write
// is logged and changes nothing in the answer. Previews count nothing.
export const FEED_CLIENTS = ['homeassistant', 'app', 'browser'];
export function feedClient(ua) {
  const s = String(ua || '');
  if (/home\s?assistant/i.test(s)) return 'homeassistant';
  if (/^Mozilla\//.test(s) && !/bot|crawl|spider|slurp/i.test(s)) return 'browser';
  return 'app';
}
function countFeed(request, env, url, res) {
  if (url.hostname !== SITE_HOST || !env.FEED_HITS || res.status === 405) return;
  try {
    const client = feedClient(request.headers.get('user-agent'));
    env.FEED_HITS.writeDataPoint({ indexes: [client], blobs: [client, res.status === 200 ? 'ok' : 'unavailable'] });
  } catch (e) {
    console.log(`feed request not counted: ${e && e.message}`);
  }
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    return finish(await serve(request, env, url, ctx), url);
  },

  async scheduled(event, env) {
    return scheduled(event, env);
  },
};

async function serve(request, env, url, ctx) {
  if (url.pathname === BEAT_URL) return beat(request, env, url);
  if (url.pathname === SCREENS_URL) return screens(request, env, url);
  if (RESEARCH.test(url.pathname)) return research(request, env, url);
  if (url.pathname.startsWith(NOTES_URL)) {
    const res = await plantNotes(request, env, url, { keyMatches, siteHost: SITE_HOST });
    if (res) return res;
  }
  if (url.pathname === '/data/health' && env.DATA) {
    // for an outside uptime monitor: 200 while the data is fresh, 503 (with the reasons) when it isn't. Unlike the
    // GitHub watchdog, it doesn't depend on the Worker's cron, so it also catches the cron itself stopping.
    const now = Date.now();
    const reads = await kv(() => Promise.all([
      env.DATA.getWithMetadata('tracker.json', { type: 'stream' }),
      env.DATA.get('hist/index.json', 'json'),
      env.DATA.get('cron-status', 'json'),
      env.DATA.get('hist/progress.json', 'json'),
    ]));
    if (!reads) {
      return new Response(JSON.stringify({ ok: false, problems: ['the data store could not be read'] }), {
        status: 503,
        headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' },
      });
    }
    const [live, index, cron, progress] = reads;
    // a rebuild republishes the index only when every month is done (a few days for the full history), so while
    // one is under way (months left, the job saving progress) the index may lag up to rebuildDays
    const rebuilding = !!(progress && progress.rebuild_left && progress.rebuild_left.length && progress.at && now - progress.at < 2 * 864e5);
    const histLimit = (rebuilding ? HEALTH.rebuildDays : HEALTH.historyDays) * 864e5;
    if (live.value) await live.value.cancel();  // only the version tag (metadata) is needed, not the file
    const problems = [];
    const end = live.metadata && live.metadata.end;
    if (!end) problems.push('live data has no version tag (the live job has not saved since the tag was added)');
    else if (now - end > HEALTH.liveMinutes * 60e3) problems.push(`live data is ${Math.round((now - end) / 60e3)} minutes old`);
    if (!index || !index.end) problems.push('history index missing');
    else if (now - index.end > histLimit) problems.push(`history is ${((now - index.end) / 864e5).toFixed(1)} days behind`);
    const failingFor = cron && cron.result !== 'ok' ? now - Date.parse(cron.since || cron.at) : 0;
    if (failingFor >= HEALTH.triggerMinutes * 60e3) problems.push(`the Worker could not start the live job: ${cron.result}`);
    const body = {
      ok: !problems.length, problems,
      live_minutes_old: end ? Math.round((now - end) / 60e3) : null,
      history_days_behind: index && index.end ? +((now - index.end) / 864e5).toFixed(1) : null,
      history_rebuild_months_left: rebuilding ? progress.rebuild_left.length : 0,
      last_trigger: cron ? cron.at : null,
    };
    return new Response(JSON.stringify(body), {
      status: problems.length ? 503 : 200,
      headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' },
    });
  }
  if (url.pathname === '/data/status.json' && env.DATA) {
    // last outcome of the scheduled trigger, for checking the pipeline without the Cloudflare dashboard
    const statuses = await kv(() => Promise.all([env.DATA.get('cron-status', 'json'), env.DATA.get('cron-status-history', 'json')]));
    if (!statuses) return unavailable();
    const [live, history] = statuses;
    const status = { ...(live || { result: 'no scheduled run recorded yet' }), history: history || { result: 'no history run triggered yet' } };
    return new Response(JSON.stringify(status), {
      headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' },
    });
  }
  if (url.pathname === FEED_URL && env.DATA) {
    const res = await liveFeed(request, env, ctx);
    countFeed(request, env, url, res);
    return res;
  }
  if (url.pathname === '/data/tracker.json' && env.DATA) {
    // the live job stores a version tag with the file (KV metadata, same write): sent as the ETag, so a browser
    // that already has this version gets 304 Not Modified (no body) instead of ~110 KB. Weak, because Cloudflare
    // compresses the response; the comparison ignores the W/ prefix either way.
    const { value: body, metadata } = await kv(() => env.DATA.getWithMetadata('tracker.json', { type: 'stream', cacheTtl: 30 }), {});
    if (body) {
      const headers = {
        'content-type': 'application/json; charset=utf-8',
        'cache-control': 'public, max-age=30',
        'access-control-allow-origin': '*',
      };
      if (metadata && metadata.v) {
        headers.etag = `W/"${metadata.v}"`;
        const seen = (request.headers.get('if-none-match') || '').split(',').map((s) => s.trim().replace(/^W\//, ''));
        if (seen.includes(`"${metadata.v}"`) || seen.includes('*')) {
          await body.cancel();
          return new Response(null, { status: 304, headers });
        }
      }
      return new Response(body, { headers });
    }
  }
  const hist = url.pathname.match(HISTORY_FILE);
  if (hist && env.DATA) {
    const body = await kv(() => env.DATA.get('hist/' + hist[1], { type: 'stream', cacheTtl: 600 }), false);
    if (body === false) return unavailable();
    if (!body) return new Response('{"error":"not available yet"}', { status: 404, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });
    return new Response(body, {
      headers: {
        'content-type': 'application/json; charset=utf-8',
        // history changes a few times a day at most
        'cache-control': 'public, max-age=900',
        'access-control-allow-origin': '*',
      },
    });
  }
  const tab = PREVIEW_TABS[url.pathname];
  if (tab && request.method === 'GET') return withPreview(await env.ASSETS.fetch(request), tab, url);
  // a record page names its own preview image, which the Worker draws (og.js)
  if (request.method === 'GET' && RECORD_IMAGE.test(url.pathname)) return recordImage(request, env, url, ctx);
  if (request.method === 'GET' && RECORD_PAGE.test(url.pathname)) return recordPage(await env.ASSETS.fetch(request), env, url);
  return env.ASSETS.fetch(request);
}

async function scheduled(event, env) {
  const history = event.cron === HISTORY_CRON;
  const workflow = history ? 'history.yml' : 'update-data.yml';
  const statusKey = history ? 'cron-status-history' : 'cron-status';
  const dispatch = async (wf, retry = true) => {
    if (!env.GITHUB_TOKEN) return 'GITHUB_TOKEN secret not set';
    const again = async (failed) => {
      if (!retry) return failed;
      await new Promise((r) => setTimeout(r, RETRY_MS));
      return dispatch(wf, false);
    };
    try {
      const r = await fetch(`${WORKFLOWS}/${wf}/dispatches`, {
        method: 'POST',
        headers: {
          authorization: `Bearer ${env.GITHUB_TOKEN}`,
          accept: 'application/vnd.github+json',
          'x-github-api-version': '2022-11-28',
          'user-agent': 'elenz-cron',
        },
        body: JSON.stringify({ ref: 'main' }),
      });
      if (r.status === 204) return 'ok';
      const failed = `GitHub said HTTP ${r.status}: ${(await r.text()).slice(0, 300)}`;
      return r.status >= 500 ? again(failed) : failed;   // a server error is usually gone a moment later
    } catch (e) {
      return again(`could not reach GitHub: ${e && e.message}`);   // recorded below, so /data/health reports it
    }
  };
  const result = await dispatch(workflow);
  // the offers job (offered capacity, ingest/offered.py) runs alongside the history job
  if (history) {
    const o = await dispatch('offers.yml');
    if (o !== 'ok') console.log('offers: ' + o);
  }
  if (!history && new Date(event.scheduledTime).getUTCMinutes() % 15 === 10) {
    const w = await dispatch('watchdog.yml');
    if (w !== 'ok') console.log('watchdog: ' + w);
  }
  if (result !== 'ok') console.log(result);
  // record the outcome when it changes, or hourly, to keep KV writes down
  if (env.DATA) {
    try {
      const now = new Date().toISOString();
      const prev = await env.DATA.get(statusKey, 'json');
      if (history || !prev || prev.result !== result || Date.parse(now) - Date.parse(prev.at) > 3600e3) {
        // since: when the failures began (kept while they go on), so one failed start isn't reported as an outage
        const since = result === 'ok' ? undefined : (prev && prev.result !== 'ok' && (prev.since || prev.at)) || now;
        await env.DATA.put(statusKey, JSON.stringify({ at: now, cron: event.cron, result, since }));
      }
    } catch (e) {
      console.log(`could not save the trigger status: ${e && e.message}`);   // the jobs have already been started
    }
  }
}
