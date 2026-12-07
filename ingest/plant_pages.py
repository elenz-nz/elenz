"""The plant pages' static data: one small JSON per plant, site/src/lib/plants/pages/<slug>.json.

Each plant page (/plants/<slug>) is prerendered from its file here; its live panel reads tracker.json and its history
/data/history/plants.json (plant_history.py) in the browser. The file holds what the page shows that isn't live:

  slug, name, plant      the page's address, its name (with macrons) and the plant's name in Elenz's data
  fuel, island, status   from plant_capacity.csv: status is "operating", "closed" when every row has ended, or
                         "pending" for a plant not generating yet
  mw                     installed MW now (or when it closed)
  steps                  the capacity timeline: [{from, to, mw, sources: [{label, url}]}], from plant_capacity.csv
  owner, scheme          Elenz's groupings (site/src/lib/tracker/plants.json), shown on the tracker too
  metered                what the metered history counts for this plant, where it differs from the dispatch data
  checking               true until the whole page has been reviewed (`reviewed` in its plant file)
  checked                the newest date a published fact was checked
  about                  {text, refs} once its about text is checked
  facts                  [{k, label, value, refs, note?}]: the checked facts, in page order
  location               {lat, lon, basis, refs} once the station's point is checked
  history                [{date, text, refs, note?}]: the plant's checked [[history]] events, oldest first, for the
                         page's Timeline (design decision, 5 Dec 2026); date as the style guide writes it ('1958',
                         'June 2005', '15 November 1958'); left out when none is checked
  images                 [{file, title, author, source_url, licence, licence_url, focus?}]: the plant's rows of
                         plant_images.csv, in file order (the first leads; the page lets readers step through the rest)
  aerial                 [{k, file, across, imagery, name?, lat?, lon?}]: the plant's LINZ aerial view, shown as "Site" (k is
                         site; the view is the one in facilities/plant_aerial_choice.csv, else all three: site, close,
                         wide; analysis/plant_aerials.py), once its location is checked and while the views are centred on
                         it. A plant of several stations with their own checked points also lists a site view of each (k
                         s1, s2, the station's place in [[stations]]), and then every entry has the station's `name` and
                         point (`lat`, `lon`), in [[stations]] order, for the page's arrows and name label
  sources                [{n, title, publisher, url, opened}]: the sources the published facts cite, numbered
  related                {owner: [...], scheme: [...], fuel: [...]}: other plant pages, each {slug, name}
  elenz                  true for a tracker plant; false for a station with no Elenz data (below)
  output                 for a station with no Elenz data: {text, href, link}, where its output shows up in Elenz

A station with no Elenz data (a plant file without `plant`: the station leads' plant files) has a page too (design
decision, 30 Nov 2026) once its point is checked, unless its file says `page = false` (network backup plant, never
published). Its page has no live panel, history or capacity chart. Its header comes from its own file: fuel from
`fuel`; status "closed" when it has a published Closed fact, else "operating"; island from its region fact (Chatham
Islands "CI"); mw from its first published rating (else the sum of its stations' MW). That rating is its Capacity fact,
with the rating's basis as the fact's note; the other published ratings stay under Other ratings. `output` says where
its output shows up: off the grid (`supply = "off-grid"`), closed before our records, in the embedded solar estimate
(solar) or in other embedded generation at its grid exit point (the rest).

and the index page (/plants) is built from site/src/lib/plants/index.json (with slugs.json, every page's slug, for Now and the Tracker's links), one row per plant: slug, name, plant (its
name in Elenz's data), fuel, island, status, mw, owner (plants.json's, "Other generators" included), commissioned (its checked year, or null),
closed (the year its last capacity row ended, or its Closed fact's year), reviewed, elenz (false for a station with no
Elenz data), pt, its point on the map: {lat, lon, basis, checked}, thumb,
the picture the index's side panel shows (its first photo, else its aerial site view, else null: {kind, file, credit}),
and overview, one sentence built from its checked facts (overview() below).

The Plant pages method page (/methods/plants) lists every image credit from site/src/lib/plants/credits.json (credits()
below): summary {pages, reviewed, facts_only, with_photo, photos, timelines}, photos [{slug, name, title, author, source_url, licence,
licence_url}] (every row of plant_images.csv whose plant has a page, by plant name then file order) and imagery
[{collection, pages}] (each LINZ aerial imagery collection the pages' aerial views come from, with how many pages use it).
`checked` is true for the station's checked location; otherwise pt is a draft, the plant file's unchecked location
or, without one, its grid connection (the EA's network supply point), for the map while the pages are hidden (design
decision, 18 Nov 2026). The index page drops every draft point once PLANTS_PUBLIC is true, and a draft never cites a
research-only source (OpenStreetMap stays out).

Only published facts reach these files (plant_files.published(): checked, grade A or B, public sources, which
`plant_files.py --check` enforces), so nothing unchecked can reach the site. Research notes, grades, alternatives,
OpenStreetMap IDs and the to-check list stay in the plant files.

Run from the repo root after editing a plant file, its sources or images, plant_capacity.csv or plants.json, then
commit the JSON:
  python3 ingest/plant_pages.py           write the files
  python3 ingest/plant_pages.py --check   fail if any file is missing, stale or left over (in checks.yml)
"""
import csv
import json
import os
import re
import sys
from urllib.parse import unquote, urlparse

import plant_files as pf
from common import ROOT

OUT = os.path.join(ROOT, 'site', 'src', 'lib', 'plants', 'pages')
INDEX = os.path.join(ROOT, 'site', 'src', 'lib', 'plants', 'index.json')
SLUGS = os.path.join(ROOT, 'site', 'src', 'lib', 'plants', 'slugs.json')   # every page's slug, small enough for Now and the Tracker to link plant names
CREDITS = os.path.join(ROOT, 'site', 'src', 'lib', 'plants', 'credits.json')   # every image credit, for /methods/plants
META = os.path.join(ROOT, 'site', 'src', 'lib', 'tracker', 'plants.json')
IMAGES_DIR = os.path.join(ROOT, 'site', 'static', 'plants')
AERIALS = os.path.join(ROOT, 'facilities', 'plant_aerials.csv')
AERIAL_CHOICE = os.path.join(ROOT, 'facilities', 'plant_aerial_choice.csv')   # slug,view: the one view each page shows

# the facts a page shows, in its order, with their labels (FACT_KEYS in plant_files.py; `about` has its own block)
LABELS = [('other_names', 'Other names'), ('commissioned', 'Commissioned'), ('closed', 'Closed'), ('units', 'Units'),
          ('scheme', 'Scheme'), ('field', 'Geothermal field'), ('river', 'River or lake'), ('region', 'Region'),
          ('territorial_authority', 'District'), ('owner', 'Owner'), ('previous_owners', 'Previous owners')]
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
          'November', 'December']
OTHER = 'Other generators'      # plants.json's owner for everyone outside the named groups: no owner list for them
OWNER_LIST = 12                 # at most this many of an owner's other plants, largest first
FUEL_LIST = 6                   # the largest other plants of the same fuel on the same island


def when(s):
    """'1969', '1969-09' or '1969-09-01' -> '1969', 'September 1969', '1 September 1969' (style guide dates)."""
    parts = str(s).split('-')
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        return f'{int(parts[2])} {MONTHS[int(parts[1]) - 1]} {parts[0]}'
    if len(parts) == 2 and all(p.isdigit() for p in parts):
        return f'{MONTHS[int(parts[1]) - 1]} {parts[0]}'
    return str(s)


def text(v):
    if isinstance(v, list):
        return ', '.join(text(x) for x in v)
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def source_links(s):
    """plant_capacity.csv's source cell ('EA plant register (...)', or addresses split by '; ') -> [{label, url}]."""
    out = []
    for part in [p.strip() for p in str(s or '').split(';') if p.strip()]:
        if part.startswith('http'):
            u = urlparse(part)
            if u.netloc.endswith('.wikipedia.org') and '/wiki/' in u.path:
                label = 'Wikipedia, ' + unquote(u.path.split('/wiki/', 1)[1]).replace('_', ' ')
            else:
                label = u.netloc.removeprefix('www.')
            out.append({'label': label, 'url': part})
        else:
            out.append({'label': part, 'url': ''})
    return out


def capacity_rows():
    rows = {}
    with open(pf.CAPACITY, newline='', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            rows.setdefault(r['plant'], []).append(r)
    for rs in rows.values():
        rs.sort(key=lambda r: r['start'] or '0000')
    return rows


def status_of(rs):
    """'closed' once every row has an end date, 'pending' for a plant not generating yet (a pending row with no
    dates), otherwise 'operating'."""
    if rs and all(r['basis'] == 'pending' for r in rs):
        return 'pending'
    return 'closed' if rs and all(r['end'] for r in rs) else 'operating'


SOUTH = {'Tasman', 'Nelson', 'Marlborough', 'West Coast', 'Canterbury', 'Otago', 'Southland'}


def has_page(p):
    """A tracker plant always has a page; a station with no Elenz data once its point is checked, unless page = false."""
    if p.get('plant'):
        return True
    loc = p.get('location')
    return p.get('page') is not False and bool(loc) and pf.published(loc)


def island_of(p):
    """A station with no Elenz data: its island from its region fact (or its point), 'CI' for the Chatham Islands."""
    lat, lon = p['location']['value']
    if lon < 0:
        return 'CI'
    r = p.get('facts', {}).get('region')
    if r and pf.published(r):
        return 'SI' if r['value'] in SOUTH else 'NI'
    return 'SI' if lat < -41.6 or (lat < -40.4 and lon < 174.2) else 'NI'


def mw_text(mw):
    """7.6 -> '7.6', 9.75 -> '9.75', 0.075 -> '0.075', 10.0 -> '10'."""
    return f'{mw:.3g}' if mw < 1 else text(round(mw, 2))


def output_line(p, status, closed_year):
    """Where a station with no Elenz data shows up in Elenz: {text, href, link}."""
    name = p['name']
    if p.get('supply') == 'off-grid':
        if name.endswith(' Islands'):   # an islands' supply: 'The Chatham Islands' own supply isn't connected …'
            name = f'The {name}’ own supply'
        return {'text': f'{name} isn’t connected to the national grid, so its output isn’t in the Electricity Authority’s '
                        'data that Elenz is built on.', 'href': '/methods/plants#limitations', 'link': 'What plant pages cover'}
    closed = status == 'closed' and closed_year
    if closed and int(closed_year) < 1997:
        return {'text': f'{name} closed in {closed_year}, before Elenz’s records begin in 1997.',
                'href': '/methods/plants#limitations', 'link': 'What plant pages cover'}
    if closed and int(closed_year) == 1997 and not p.get('grid_connection'):
        # a grid station that closed as the records begin (Marsden A): it has no code in them (design decision, 6 Dec 2026)
        return {'text': f'{name} closed in 1997, and it has no output in Elenz’s records, which begin in August 1997.',
                'href': '/methods/plants#limitations', 'link': 'What plant pages cover'}
    if p.get('fuel') == 'solar':
        return {'text': f'{name} is on a local network, and the market’s dispatch data doesn’t show it. Solar on local '
                        'networks, small solar farms like this one included, is part of Elenz’s embedded solar estimate, '
                        'so its output isn’t shown on its own.', 'href': '/methods/embedded-solar', 'link': 'How embedded solar is estimated'}
    g = p.get('grid_connection')
    # a station on a local network that has closed since the records began (Ravensbourne, 2025) is told in the past
    # tense (design decision, 6 Dec 2026)
    was = 'was' if closed else 'is'
    if g and pf.published(g) and g.get('code'):
        code, _, nsp = g['code'].partition(' ')
        reach = 'reached' if closed else 'reaches'
        where = f'{reach} the grid at {nsp.title()} ({code}), where it {was} counted in Elenz’s other embedded generation, an estimate for all such plants there together'
    else:
        where = f'{was} counted in Elenz’s other embedded generation, an estimate for all such plants together'
    if closed:
        return {'text': f'{name} was on a local network, and the market’s dispatch data didn’t show it. Until it closed in '
                        f'{closed_year}, what it sent into the network {where}, so its output isn’t shown on its own.',
                'href': '/methods/other-embedded', 'link': 'How other embedded generation is estimated'}
    return {'text': f'{name} is on a local network, and the market’s dispatch data doesn’t show it. What it sends into '
                    f'the network {where}, so its output isn’t shown on its own.',
            'href': '/methods/other-embedded', 'link': 'How other embedded generation is estimated'}


RECORDS_FROM = '1997-08-01'   # the history's first month: a capacity row with no start counts from here


def iso(d):
    """A history date ('1989', '1989-10', '1989-10-31') as the first day it can mean, 'YYYY-MM-DD'."""
    return (str(d) + '-01-01')[:10] if len(str(d)) == 4 else (str(d) + '-01')[:10]


def early_steps(p, rs):
    """The plant's installed MW before Elenz's records, from its timeline (design decision, 6 Dec 2026): only for a
    plant with a published commissioned event dated before its first capacity row starts. From the commissioned event,
    each earlier event with an MW change makes a step. Where the commissioned event gives its MW, the steps run forward
    from it, as the timeline's sources give them, so they can differ from the figure Elenz counts once its records start;
    without it, they are worked back from that figure. [{from, date, mw}] oldest first, or None."""
    rows = [r for r in rs if r['mw'] and r['basis'] != 'pending']
    hist = [e for e in p.get('history', []) if pf.published(e)]
    start = next((e for e in hist if e.get('kind') == 'commissioned'), None)
    if not rows or not start:
        return None
    cutoff = rows[0]['start'] or RECORDS_FROM
    a = iso(start['date'])
    if a >= cutoff or (len(str(start['date'])) == 4 and a[:4] == cutoff[:4]):
        return None     # commissioned once the records run (or in the year they start): nothing before to show
    evs = [e for e in hist if e.get('mw') and a <= iso(e['date']) < cutoff]
    if start.get('mw'):
        mw, out = 0.0, []
        for e in [start] + [e for e in evs if e is not start]:
            mw += e['mw']
            d = a if e is start else iso(e['date'])
            if out and out[-1]['from'] == d:
                out[-1]['mw'] = round(mw, 3)
            else:
                out.append({'from': d, 'date': str(start['date'] if e is start else e['date']), 'mw': round(mw, 3)})
    else:
        mw = float(rows[0]['mw']) - sum(e['mw'] for e in evs)
        out = [{'from': a, 'date': str(start['date']), 'mw': round(mw, 3)}]
        for e in evs:
            mw += e['mw']
            d = iso(e['date'])
            if out[-1]['from'] == d:
                out[-1]['mw'] = round(mw, 3)
            else:
                out.append({'from': d, 'date': str(e['date']), 'mw': round(mw, 3)})
    return out if all(x['mw'] > 0 for x in out) else None


def timeline_steps(p, headline):
    """For a page with no Elenz data: its installed MW over time from its timeline alone (design decision, 6 Dec 2026),
    forward from a published commissioned event that gives its MW, through each later published event with an MW change.
    Only where no step falls below 0 (one at 0 is a gap between units), the last before any closing event is above 0, and the last step is within TIMELINE_FIT of the page's
    headline MW (a timeline whose MW don't add up to the plant's rating would draw a wrong line, so it gets no chart).
    [{from, date, mw}] oldest first, with 'end' (the closing date) where the plant closed; or None."""
    hist = [e for e in p.get('history', []) if pf.published(e)]
    start = next((e for e in hist if e.get('kind') == 'commissioned'), None)
    if not start or not start.get('mw'):
        return None
    a = iso(start['date'])
    mw, out, end = 0.0, [], None
    for e in [start] + [e for e in hist if e is not start and (e.get('mw') or e.get('kind') == 'closed') and iso(e['date']) >= a]:
        mw += e.get('mw') or 0
        d = iso(e['date'])
        if e.get('kind') == 'closed':
            end = str(e['date'])
            break
        if out and out[-1]['from'] == d:
            out[-1]['mw'] = round(mw, 3)
        else:
            out.append({'from': d, 'date': str(e['date']), 'mw': round(mw, 3)})
    if not out or out[-1]['mw'] <= 0 or min(x['mw'] for x in out) < 0 or (headline and abs(out[-1]['mw'] - headline) > TIMELINE_FIT * headline):
        return None
    return {'steps': out, **({'end': end} if end else {})}


TIMELINE_FIT = 0.15   # how far a timeline's last MW may be from the page's headline MW and still be drawn


def other_names(e):
    """A published other_names fact as a list: its value is a list, or one string with names split by '; '."""
    if not e or not pf.published(e):
        return []
    v = e['value']
    return [x.strip() for x in (v if isinstance(v, list) else str(v).split(';')) if str(x).strip()]


def page(s, p, cap, meta, srcs, images, aerials, chosen):
    rs = cap.get(p.get('plant'), [])
    m = meta.get(p.get('plant'), {})
    last = rs[-1] if rs else {}
    numbers = {}

    def refs(e):
        out = []
        for x in pf.cited(e):
            if x not in numbers:
                numbers[x] = len(numbers) + 1
            out.append(numbers[x])
        return out

    facts_in = p.get('facts', {})
    about = facts_in.get('about')
    about = {'text': about['value'], 'refs': refs(about)} if about and pf.published(about) and about['value'] else None
    facts = []
    for k, label in LABELS:
        e = facts_in.get(k)
        if e and pf.published(e):
            v = when(e['value']) if k in ('commissioned', 'closed') else text(e['value'])
            facts.append({'k': k, 'label': label, 'value': v, 'refs': refs(e), **({'note': e['note']} if e.get('note') else {})})
    stations = [x for x in p.get('stations', []) if pf.published(x)]
    if stations:
        facts.append({'k': 'stations', 'label': 'Stations', 'refs': sorted({n for x in stations for n in refs(x)}),
                      'value': ', '.join(f"{x['value']} ({text(x['mw'])} MW)" if x.get('mw') else x['value'] for x in stations)})
    ratings = [x for x in p.get('ratings', []) if pf.published(x)]
    elenz = bool(p.get('plant'))
    mw = float(last['mw']) if last.get('mw') else None
    if not elenz and ratings:
        # a station with no Elenz data: its first published rating is its headline MW and its Capacity fact; a rating
        # given per station ('Upper Fraser 8; Lower Fraser 3') heads with its stations' total
        top, ratings = ratings[0], ratings[1:]
        if isinstance(top['value'], (int, float)):
            mw = float(top['value'])
        else:
            mws = [x.get('mw') for x in stations]
            mw = float(sum(mws)) if mws and all(isinstance(x, (int, float)) for x in mws) else None
        if mw:
            facts.insert(0, {'k': 'capacity', 'label': 'Capacity', 'value': f'{mw_text(mw)} MW', 'refs': refs(top),
                             **({'note': top['basis']} if top.get('basis') else {})})
    if ratings:
        facts.append({'k': 'ratings', 'label': 'Other ratings', 'refs': sorted({n for x in ratings for n in refs(x)}),
                      'value': '; '.join(f"{text(x['value'])} MW ({x['basis']})" for x in ratings)})
    g = p.get('grid_connection')
    if g and pf.published(g) and g.get('code'):
        code, _, nsp = g['code'].partition(' ')
        name = p['name'] if pf.slug(nsp) == s else nsp.title()
        facts.append({'k': 'grid_connection', 'label': 'Connection point', 'value': f'{name} ({code})', 'refs': refs(g)})
    history = [{'date': when(e['date']), 'text': e['value'], 'refs': refs(e), **({'note': e['note']} if e.get('note') else {})}
               for e in p.get('history', []) if pf.published(e)]
    loc = p.get('location')
    location = ({'lat': loc['value'][0], 'lon': loc['value'][1], 'basis': loc.get('basis', 'station'), 'refs': refs(loc)}
                if loc and pf.published(loc) else None)
    dates = [e.get('checked') for _, e, alt in pf.entries(p) if not alt and pf.published(e)]
    imgs = [r for r in images if r['slug'] == s]
    views = [r for r in aerials if r['slug'] == s]
    aerial = aerial_views(s, p, loc, views, chosen) if location and views else None
    if elenz:
        fuel, island, status, closed_year = last.get('fuel', ''), last.get('island', ''), status_of(rs), None
    else:
        cl = facts_in.get('closed')
        closed_year = first_year(cl['value']) if cl and pf.published(cl) else None
        fuel, island, status = p['fuel'], island_of(p), 'closed' if closed_year else 'operating'
    return {
        'slug': s, 'name': p['name'], 'plant': p.get('plant', ''),
        # for search engines (design decision, 3 Dec 2026): the name the page's <title> leads with where people search
        # for the plant by another name ('Clyde Dam and Power Station'), the plant's published other names and its
        # Wikidata item, for the page's structured data (#lib/plants/registry.js titleName, structured)
        **({'title_name': p['title_name'].strip()} if p.get('title_name') else {}),
        'other_names': other_names(facts_in.get('other_names')),
        **({'wikidata': p['wikidata']} if p.get('wikidata') else {}),
        'fuel': fuel, 'island': island, 'status': status,
        'mw': mw,
        'steps': [{'from': r['start'] or None, 'to': r['end'] or None, 'mw': float(r['mw']), 'sources': source_links(r['source'])}
                  for r in rs if r['mw'] and r['basis'] != 'pending'],
        'owner': m.get('owner') if m.get('owner') != OTHER else None,
        'scheme': m.get('scheme'),
        'metered': m.get('metered'),
        'checking': not p.get('reviewed'),
        'checked': max(dates) if dates else None,
        'about': about,
        'facts': facts,
        'location': location,
        **({'history': history} if history else {}),
        **({'early': early} if (early := early_steps(p, rs)) else {}),
        **({'built': built} if not elenz and (built := timeline_steps(p, mw)) else {}),
        'images': [{**{k: r[k] for k in ('file', 'title', 'author', 'source_url', 'licence', 'licence_url')},
                    **({'focus': r['focus']} if r['focus'] else {})} for r in imgs],
        'aerial': aerial,
        'sources': [{'n': n, **{k: srcs[x][k] for k in ('title', 'publisher', 'url', 'opened')}} for x, n in numbers.items()],
        'elenz': elenz,
        **({} if elenz else {'output': output_line(p, status, closed_year)}),
    }


def aerial_on(row, loc):
    """True while an aerial view is centred on the given [lat, lon] entry's point."""
    return float(row['lat']) == loc['value'][0] and float(row['lon']) == loc['value'][1]


def station_views(rows):
    """The per-station rows (view s1, s2: the station's place in the plant file's [[stations]] list)."""
    return {int(r['view'][1:]): r for r in rows if re.fullmatch(r's\d+', r['view'])}


def aerial_views(s, p, loc, rows, chosen):
    """The plant's aerial views for its Location tab, in order: the plant's own view (the one chosen in
    plant_aerial_choice.csv, else all three) and, for a plant of several stations, one site view of each station with its
    own checked point (a station on the plant's point is the plant's view, named for it). Each carries `name` when there
    is more than one picture, so the page can say which site it shows; None when a view is out of date. The main site
    (the plant's point, or the station its file's main_station names) comes first."""
    main = [r for r in rows if r['view'] in ('site', 'close', 'wide')]
    if not main or not all(aerial_on(r, loc) for r in main):
        return None
    mine = [r for r in main if r['view'] == chosen.get(s, r['view'])]
    # one chosen view is the plant's "Site" whichever size it is; with no choice yet all three show, each under its own
    # key (Site, Close, Wide: the page keys its view buttons by it, and a repeated key stops the page hydrating)
    out = [{'k': 'site' if len(mine) == 1 else r['view'], 'file': r['file'], 'across': int(r['across_m']), 'imagery': r['imagery']} for r in mine]
    extra = station_views(rows)
    sts = [(i, st) for i, st in enumerate(p.get('stations', []), 1) if pf.published(st) and st.get('location')]
    if not sts or len(mine) != 1:
        return out
    here = [st.get('view_label', st['value']) for i, st in sts if list(st['location']) == list(loc['value'])]
    out[0].update(name=here[0] if here else p['name'], lat=loc['value'][0], lon=loc['value'][1])
    for i, st in sts:
        r = extra.get(i)
        if list(st['location']) == list(loc['value']):
            continue
        if not r or float(r['lat']) != st['location'][0] or float(r['lon']) != st['location'][1]:
            continue   # no image yet (or a stale one: --check says so)
        out.append({'k': f's{i}', 'file': r['file'], 'across': int(r['across_m']), 'imagery': r['imagery'], 'name': st.get('view_label', st['value']),
                    'lat': st['location'][0], 'lon': st['location'][1]})
    # The main site comes first, so it is the picture a visitor sees on opening: the plant's own point (its station, or
    # the whole site) unless the plant file's main_station names another station (design decision, 22 Nov 2026). The
    # rest follow in station order, the plant's own picture standing at its station's place.
    pos = {i: n for n, (i, st) in enumerate(sts)}
    at = [i for i, st in sts if list(st['location']) == list(loc['value'])]
    out[0]['order'] = pos[at[0]] if at else -1
    for v in out[1:]:
        v['order'] = pos[int(v['k'][1:])]
    want = p.get('main_station')
    if want:
        hit = [i for i, st in sts if st['value'] == want]
        if not hit:
            raise SystemExit(f"{s}: main_station {want!r} is not a station with a checked point")
        first = 'site' if hit[0] in at else f's{hit[0]}'
    else:
        first = 'site'
    out.sort(key=lambda v: (v['k'] != first, v['order']))
    for v in out:
        del v['order']
    return out if len(out) > 1 else [{k: v for k, v in out[0].items() if k not in ('name', 'lat', 'lon')}]


def related(pages, meta):
    """Each page's links to other plant pages: the owner's other plants, the scheme's other stations (upstream first)
    and the largest other plants of its fuel on its island (operating plants only, except within a scheme)."""
    by_plant = {p['plant']: p for p in pages.values() if p['plant']}
    live = [p for p in pages.values() if p['status'] == 'operating' and p['elenz']]
    # a station with no Elenz data links to the largest other plants of its fuel and island, with or without Elenz data;
    # the tracker plants' links stay among the tracker plants
    every = [p for p in pages.values() if p['status'] == 'operating']
    link = lambda p: {'slug': p['slug'], 'name': p['name']}   # noqa: E731
    big = lambda p: -(p['mw'] or 0)                           # noqa: E731
    for p in pages.values():
        owner = sorted((q for q in live if q['owner'] and q['owner'] == p['owner'] and q is not p), key=big)
        scheme = sorted((q for q in by_plant.values() if p['scheme'] and q['scheme'] == p['scheme'] and q is not p),
                        key=lambda q: meta.get(q['plant'], {}).get('river', 99))
        fuel = sorted((q for q in (live if p['elenz'] else every) if q['fuel'] == p['fuel'] and q['island'] == p['island'] and q is not p), key=big)
        p['related'] = {'owner': [link(q) for q in sorted(owner[:OWNER_LIST], key=lambda q: q['slug'])],
                        'owner_all': len(owner) <= OWNER_LIST,
                        'scheme': [link(q) for q in scheme],
                        'fuel': [link(q) for q in fuel[:FUEL_LIST]]}


def point(p, srcs):
    """The plant's point for the index map: its checked location, else a draft (see the docstring), else None."""
    loc = p.get('location')
    if loc and pf.published(loc):
        return {'lat': loc['value'][0], 'lon': loc['value'][1], 'basis': loc.get('basis', 'station'), 'checked': True}
    public = lambda e: e and e.get('value') and all(srcs.get(x, {}).get('kind') == 'public' for x in pf.cited(e))  # noqa: E731
    if public(loc):
        return {'lat': loc['value'][0], 'lon': loc['value'][1], 'basis': loc.get('basis', 'station'), 'checked': False}
    g = p.get('grid_connection')
    if public(g):
        return {'lat': g['value'][0], 'lon': g['value'][1], 'basis': 'grid connection', 'checked': False}
    return None


# how the overview names each fuel's plants (registry.js's KIND, lower case), and the regions that take "the"
KIND = {'hydro': 'hydro station', 'geo': 'geothermal station', 'wind': 'wind farm', 'solar': 'solar farm',
        'gas': 'gas-fired station', 'coal': 'coal and gas station', 'diesel': 'diesel station', 'batt': 'battery',
        'bio': 'bioenergy plant', 'waste': 'waste heat plant', 'cogen': 'cogeneration plant', 'oil': 'oil-fired station'}
ISLAND_IN = {'SI': 'in the South Island', 'NI': 'in the North Island', 'CI': 'in the Chatham Islands'}
REGION_IN = {'Bay of Plenty': 'in the Bay of Plenty', 'West Coast': 'on the West Coast'}


def overview(pg, closed_year=None):
    """One sentence for the index's side panel, from the page's checked facts only:
    'A 570 MW hydro station on the Waitaki River in Canterbury, generating since 1965.' The river or geothermal field
    is named only where the fact starts with one ('Waitaki River (Lake Benmore)' gives 'the Waitaki River'); the
    region falls back to the island; the years are the earliest year in Commissioned and, for a closed plant, the
    year in Closed (else the year its last capacity row ended)."""
    f = {x['k']: x['value'] for x in pg['facts']}
    mw = f"{text(round(pg['mw'], 1)) if pg['mw'] >= 1 else mw_text(pg['mw'])} MW " if pg['mw'] else ''
    # coal with no Elenz data is a closed coal-only station, not a Huntly Rankine (registry.js COAL_ONLY)
    what = 'coal-fired station' if pg['fuel'] == 'coal' and pg.get('elenz') is False else KIND.get(pg['fuel'], 'power station')
    on = ''
    head = re.split(r'[,(;]', f.get('river', ''))[0].strip()
    if pg['fuel'] == 'hydro' and re.fullmatch(r"[^ ].* River", head) and ' and ' not in head:
        on = f' on the {head}'
    field = f.get('field', '')
    if pg['fuel'] == 'geo' and field.endswith('geothermal field') and ';' not in field:
        on = f' on the {field}'
    region = f.get('region')
    where = (ISLAND_IN['CI'] if pg['island'] == 'CI' else REGION_IN.get(region, f'in {region}') if region
             else ISLAND_IN.get(pg['island'], 'in the North Island'))
    years = [int(y) for y in re.findall(r'\b(1[89]\d\d|20\d\d)\b', f.get('commissioned', ''))]
    first = min(years) if years else None
    run = 'in service' if pg['fuel'] == 'batt' else 'generating'
    if pg['status'] == 'pending':
        tail = 'not generating yet'
    elif pg['status'] == 'closed':
        end = (re.findall(r'\b(?:1[89]|20)\d\d\b', f.get('closed', '')) or [closed_year])[-1]
        tail = (f'{run} from {first} to {end}' if first and end and str(first) != str(end)
                else f'closed in {end}' if end else 'now closed')
    else:
        tail = f'{run} since {first}' if first else ''
    # "an" before a number said with a vowel sound: 8, 11, 18, 80s, 800s (eight, eleven, eighteen, eighty, ...)
    n = mw.split(' ')[0].split('.')[0] if mw else ''
    article = 'An' if n.startswith('8') or n in ('11', '18') else 'A'
    if pg['status'] == 'closed':
        tail = tail if tail.startswith('closed') or tail == 'now closed' else f'{tail}; now closed'
    return f"{article} {mw}{what}{on} {where}{', ' + tail if tail else ''}."


def first_year(v):
    """The earliest year in a Commissioned value: '1952' for 'Maraetai I 1952; Maraetai II 1970'."""
    ys = re.findall(r'\b(?:1[89]|20)\d\d\b', str(v))
    return min(ys) if ys else None


def thumb(pg):
    """The index side panel's picture: the first photo, else the aerial site view."""
    if pg['images']:
        im = pg['images'][0]
        return {'kind': 'photo', 'file': im['file'], 'credit': f"Photo: {im['author']}, {im['licence']}"}
    site = next((v for v in pg['aerial'] or [] if v['k'] == 'site'), None)
    if site:
        return {'kind': 'aerial', 'file': site['file'], 'credit': 'Aerial: Toitū Te Whenua LINZ, CC BY 4.0'}
    return None


def index(plants, pages, meta, srcs):
    """The index page's rows, by name (site/src/lib/plants/index.json)."""
    rows = []
    for s, pg in pages.items():
        p = plants[s]
        com = p.get('facts', {}).get('commissioned')
        ends = [st['to'] for st in pg['steps'] if st['to']]
        rows.append({'slug': s, 'name': pg['name'], 'plant': pg['plant'], 'fuel': pg['fuel'], 'island': pg['island'], 'status': pg['status'],
                     'mw': pg['mw'], 'owner': meta.get(pg['plant'], {}).get('owner') or OTHER,
                     'commissioned': first_year(com['value']) if com and pf.published(com) else None,
                     'closed': (max(ends)[:4] if ends else first_year(p['facts']['closed']['value'])) if pg['status'] == 'closed' else None,
                     'reviewed': bool(p.get('reviewed')), 'elenz': pg['elenz'], 'pt': point(p, srcs), 'thumb': thumb(pg)})
        # the index's Find matches these too (Taranaki Combined Cycle finds Stratford), and a fuel filter its other fuels
        aka = [n for n in [pg.get('title_name'), *pg['other_names']] if n and n != pg['name']]
        if aka:
            rows[-1]['aka'] = list(dict.fromkeys(aka))
        also = [k for k in p.get('fuels_also', []) if k != pg['fuel']]
        if also:
            rows[-1]['also'] = also
        rows[-1]['overview'] = overview(pg, rows[-1]['closed'])
    rows.sort(key=lambda r: pf.slug(r['name']))
    return {'plants': rows}


def credits(plants, pages):
    """Every image the plant pages show, for the image credits on /methods/plants (site/src/lib/plants/credits.json)."""
    order = sorted(pages, key=lambda s: pf.slug(pages[s]['name']))
    photos = [{'slug': s, 'name': pages[s]['name'], **{k: im[k] for k in ('title', 'author', 'source_url', 'licence', 'licence_url')}}
              for s in order for im in pages[s]['images']]
    uses = {}
    for s in order:
        for c in {v['imagery'] for v in pages[s]['aerial'] or []}:
            uses[c] = uses.get(c, 0) + 1
    return {'summary': {'pages': len(pages), 'reviewed': sum(1 for s in pages if plants[s].get('reviewed')),
                        'facts_only': sum(1 for p in pages.values() if p.get('elenz') is False),
                        'with_photo': sum(1 for p in pages.values() if p['images']), 'photos': len(photos),
                        'timelines': sum(1 for p in pages.values() if p.get('history'))},
            'photos': photos,
            'imagery': [{'collection': c, 'pages': n} for c, n in sorted(uses.items(), key=lambda x: pf.slug(x[0]))]}


def build():
    plants = pf.load()
    srcs = pf.sources()
    images = pf.read_csv(pf.IMAGES)
    aerials = pf.read_csv(AERIALS) if os.path.exists(AERIALS) else []
    chosen = {r['slug']: r['view'] for r in pf.read_csv(AERIAL_CHOICE)} if os.path.exists(AERIAL_CHOICE) else {}
    cap = capacity_rows()
    with open(META, encoding='utf-8') as f:
        meta = json.load(f)
    pages = {s: page(s, p, cap, meta, srcs, images, aerials, chosen) for s, p in plants.items() if has_page(p)}
    related(pages, meta)
    return pages, index(plants, pages, meta, srcs), credits(plants, pages), aerial_problems(plants, aerials)


def aerial_problems(plants, aerials):
    """Aerial views that no longer match their plant's checked location, or whose file is missing."""
    out = []
    for r in aerials:
        p = plants.get(r['slug'], {})
        loc = p.get('location')
        if not (loc and pf.published(loc)):
            out.append(f"{r['slug']}: aerial view {r['view']} but no checked location (run analysis/plant_aerials.py)")
        elif re.fullmatch(r's\d+', r['view']):
            sts = p.get('stations', [])
            i = int(r['view'][1:])
            st = sts[i - 1] if i <= len(sts) else None
            if not (st and pf.published(st) and st.get('location') and aerial_on(r, {'value': st['location']})):
                out.append(f"{r['slug']}: aerial view {r['view']} is centred on an old station point (run analysis/plant_aerials.py)")
        elif not aerial_on(r, loc):
            out.append(f"{r['slug']}: aerial view {r['view']} is centred on an old point (run analysis/plant_aerials.py)")
        if not os.path.exists(os.path.join(IMAGES_DIR, r['file'])):
            out.append(f"{r['slug']}: its aerial view site/static/plants/{r['file']} is missing")
    return out


def dump(p):
    return json.dumps(p, ensure_ascii=False, indent=1) + '\n'


def main(check=False):
    pages, idx, cred, problems = build()
    have = {f[:-5] for f in os.listdir(OUT) if f.endswith('.json')} if os.path.isdir(OUT) else set()
    for s, p in pages.items():
        for im in p['images']:
            if not os.path.exists(os.path.join(IMAGES_DIR, im['file'])):
                problems.append(f'{s}: its image site/static/plants/{im["file"]} is missing')
        path = os.path.join(OUT, f'{s}.json')
        if check:
            try:
                with open(path, encoding='utf-8') as f:
                    if f.read() != dump(p):
                        problems.append(f'{s}: site/src/lib/plants/pages/{s}.json is out of date')
            except FileNotFoundError:
                problems.append(f'{s}: site/src/lib/plants/pages/{s}.json is missing')
        else:
            os.makedirs(OUT, exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(dump(p))
    for path, data in ((INDEX, idx), (SLUGS, sorted(pages)), (CREDITS, cred)):
        name = os.path.relpath(path, ROOT)
        if check:
            try:
                with open(path, encoding='utf-8') as f:
                    if f.read() != dump(data):
                        problems.append(f'{name} is out of date')
            except FileNotFoundError:
                problems.append(f'{name} is missing')
        else:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(dump(data))
    for s in sorted(have - set(pages)):
        if check:
            problems.append(f'site/src/lib/plants/pages/{s}.json has no plant file')
        else:
            os.remove(os.path.join(OUT, f'{s}.json'))
    for x in problems:
        print('PROBLEM', x)
    if check:
        print('plant pages: ok' if not problems else 'plant pages: problems found (run python3 ingest/plant_pages.py)')
    else:
        print(f'wrote {len(pages)} plant pages to site/src/lib/plants/pages/; '
              f'{sum(1 for p in pages.values() if p["facts"] or p["about"])} with checked facts')
    return not problems


if __name__ == '__main__':
    sys.exit(0 if main('--check' in sys.argv) else 1)
