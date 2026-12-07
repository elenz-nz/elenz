"""Plant page facts: facilities/plants/<slug>.toml, facilities/plant_sources.csv and facilities/plant_images.csv.

One TOML file per plant page holds the researched facts, each with a source ID, a grade and the date a person checked
it. The site will be built only from these files (plant pages, wave 1 of the plan); the research register workbook was
the discovery tool and is no longer the record. How to check a plant and the file layout are in
facilities/PLANTS.md; the schema is FACT_KEYS and the checks below.

A fact is published only when it has been checked: `checked` holds a date, its grade is A or B, and every source it
cites is a public source with a title, address and date opened. Everything else stays in the file for research.

  python3 ingest/plant_files.py           summary: plants, facts checked, what's left to check
  python3 ingest/plant_files.py --check   fail if a tracker plant has no file, a file is malformed, a fact cites an
                                          unknown source, a published fact isn't fit to publish, or an image has no
                                          usable licence (run in .github/workflows/checks.yml)

Not part of the history's rebuild fingerprint: nothing here changes a history month.
"""
import csv
import os
import re
import sys
import tomllib
import unicodedata
from datetime import date, datetime

from common import FACILITIES, NZ

PLANTS = os.path.join(FACILITIES, 'plants')
SOURCES = os.path.join(FACILITIES, 'plant_sources.csv')
IMAGES = os.path.join(FACILITIES, 'plant_images.csv')
CAPACITY = os.path.join(FACILITIES, 'plant_capacity.csv')

# The facts a plant file may hold, as tables under [facts]. Each is {value, source, grade, checked, note?, alt?}.
FACT_KEYS = {'other_names', 'commissioned', 'closed', 'units', 'scheme', 'field', 'river', 'region',
             'territorial_authority', 'owner', 'previous_owners', 'about'}
# The other fact-shaped entries: [location] and [grid_connection] (value = [lat, lon]), [[ratings]] (value = MW),
# [[stations]] (value = the station's name; location = [lat, lon], the station's own point read from the LINZ aerial),
# [[history]] (value = the event, below).
TOP_KEYS = {'slug', 'plant', 'name', 'title_name', 'register', 'reviewed', 'to_check', 'notes', 'osm', 'wikidata', 'photo_leads',
            'facts', 'location', 'grid_connection', 'ratings', 'stations', 'history', 'main_station', 'fuel', 'page',
            'supply', 'fuels_also'}
# [[history]] (design decision, 5 Dec 2026): the plant's dated events, oldest first, shown on its page as a short
# timeline. Each is a fact like the others (value: the event, one sentence in our own words; source, grade, checked,
# note) with `date` (YYYY, YYYY-MM or YYYY-MM-DD, not in the future), `kind` (one of HISTORY_KINDS), and optionally
# `mw`, the change in the plant's MW the event made as its source gives it (+ for a unit added or an uprating, - for a
# derating, a unit retired or the closure), and `step`, the start date of the plant_capacity.csv row the event is behind
# where Elenz's installed MW changed for it (the dates can differ: Elenz dates a step from the data). For a plant with a
# history list, every change in its plant_capacity.csv rows must be some event's `step`, and a published Closed fact
# must match a `closed` event's date, so the timeline and the rest of the page agree.
HISTORY_KINDS = {'construction', 'commissioned', 'unit added', 'uprated', 'derated', 'unit retired', 'stored',
                 'returned', 'closed', 'owner', 'other'}
HISTORY_KEYS = {'date', 'kind', 'value', 'mw', 'step', 'source', 'grade', 'checked', 'note'}
MW_UP, MW_DOWN = {'commissioned', 'unit added', 'uprated'}, {'derated', 'unit retired', 'closed'}
# A file with no Elenz data (no `plant`) gives its page's header itself (design decision, 30 Nov 2026): `fuel`, one of
# these; `page = false` for a file that is never published (network backup plant); `supply = "off-grid"` for a station
# that isn't connected to the national grid (an island's or isolated area's own supply, or a stand-alone station).
# A tracker plant's header comes from Elenz's own data, so it takes none of the three.
# `fuels_also` (any plant): the site's other fuels, beyond its main one (the Chatham Islands' wind and battery beside
# their diesel; solar farms with batteries to come). The plants index lists the plant under each of them when a fuel is
# filtered, shown in that fuel's colour (design decision, 4 Dec 2026).
NO_DATA_FUELS = {'hydro', 'geo', 'wind', 'solar', 'gas', 'coal', 'diesel', 'oil', 'batt', 'bio', 'waste', 'cogen'}
SUPPLY = {'off-grid'}
GRADES = {'A', 'B', 'C'}
SOURCE_KINDS = {'public', 'research'}   # research: never cited by a published fact (our own register, OpenStreetMap)
# Licences an image may carry (plan: CC BY, BY-SA, CC0, public domain, or an owner's written permission).
LICENCE = re.compile(r'^(CC BY(-SA)? \d\.\d( [A-Z]{2})?|CC0 1\.0|Public domain|No known copyright restrictions|'
                     r'Used with permission)$')
IMAGE_FIELDS = ['slug', 'file', 'title', 'author', 'source_url', 'licence', 'licence_url', 'checked', 'crop', 'focus']



def in_nz(lat, lon):
    """New Zealand's main islands and Stewart Island, or the Chatham Islands (east of the 180th meridian)."""
    if not all(isinstance(v, (int, float)) for v in (lat, lon)):
        return False
    return (-48 <= lat <= -34 and 166 <= lon <= 179) or (-44.6 <= lat <= -43.5 and -177 <= lon <= -176)

def slug(s):
    """As slug() in site/src/lib/site/viewurl.js: the tracker's plant slugs."""
    s = ''.join(c for c in unicodedata.normalize('NFD', str(s)) if not unicodedata.combining(c)).lower()
    return re.sub(r'^-+|-+$', '', re.sub(r'[^a-z0-9]+', '-', s))


def read_csv(path):
    with open(path, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def load():
    """{slug: plant file as a dict}, read from facilities/plants/."""
    out = {}
    for name in sorted(os.listdir(PLANTS)):
        if name.endswith('.toml'):
            with open(os.path.join(PLANTS, name), 'rb') as f:
                out[name[:-5]] = tomllib.load(f)
    return out


def sources():
    return {r['id']: r for r in read_csv(SOURCES)}


def entries(p):
    """Every fact-shaped entry in a plant file: (label, entry, alternative?)."""
    for k, v in p.get('facts', {}).items():
        yield f'facts.{k}', v, False
        for i, a in enumerate(v.get('alt', []) if isinstance(v, dict) else []):
            yield f'facts.{k}.alt[{i}]', a, True
    for k in ('location', 'grid_connection'):
        if k in p:
            yield k, p[k], False
    for k in ('ratings', 'stations', 'history'):
        for i, v in enumerate(p.get(k, [])):
            yield f'{k}[{i}]', v, False


def cited(e):
    s = e.get('source', '')
    return [x for x in (s if isinstance(s, list) else [s]) if x]


def published(e):
    """A fact the site may show: checked by a person (the check makes sure it is also fit to show)."""
    return bool(e.get('checked'))


def is_date(s):
    try:
        return date.fromisoformat(s) <= datetime.now(NZ).date()
    except (TypeError, ValueError):
        return False


def is_when(s):
    """A history date: YYYY, YYYY-MM or YYYY-MM-DD, real and not in the future."""
    if not isinstance(s, str):
        return False
    if re.fullmatch(r'\d{4}', s):
        return 1800 <= int(s) <= datetime.now(NZ).year
    if re.fullmatch(r'\d{4}-\d{2}', s):
        return is_date(s + '-01')
    return bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}', s)) and is_date(s)


def before(a, b):
    """True when history date a is plainly earlier than b: compared to the coarser of the two ('1996' is neither
    before nor after '1996-02-01')."""
    n = min(len(a), len(b))
    return a[:n] < b[:n]


def history_problems(where, p, cap_rows):
    """The [[history]] list's own rules (the fact rules are checked with the other entries)."""
    out = []
    hist = p.get('history', [])
    if not isinstance(hist, list):
        return [f'{where}: history must be a list of [[history]] tables']
    for i, e in enumerate(hist):
        at = f'{where} history[{i}]'
        if not isinstance(e, dict):
            continue
        for k in sorted(set(e) - HISTORY_KEYS):
            out.append(f'{at}: unknown key {k!r}')
        if not is_when(e.get('date')):
            out.append(f'{at}: date must be YYYY, YYYY-MM or YYYY-MM-DD, not in the future')
        elif i and is_when(hist[i - 1].get('date')) and before(e['date'], hist[i - 1]['date']):
            out.append(f'{at}: events go oldest first ({e["date"]} comes before {hist[i - 1]["date"]})')
        if e.get('kind') not in HISTORY_KINDS:
            out.append(f'{at}: kind must be one of {", ".join(sorted(HISTORY_KINDS))}')
        if not isinstance(e.get('value'), str) or not e['value'].strip():
            out.append(f'{at}: value is the event, as a sentence')
        if 'mw' in e:
            mw = e['mw']
            if not isinstance(mw, (int, float)) or isinstance(mw, bool) or mw == 0:
                out.append(f'{at}: mw is the change in MW, a number other than 0')
            elif e.get('kind') in MW_UP and mw < 0 or e.get('kind') in MW_DOWN and mw > 0:
                out.append(f'{at}: mw is + for {", ".join(sorted(MW_UP))} and - for {", ".join(sorted(MW_DOWN))}')
            elif e.get('kind') not in MW_UP | MW_DOWN:
                out.append(f'{at}: a {e.get("kind")!r} event has no mw')
    if not hist:
        return out
    starts = [r['start'] for r in cap_rows]
    steps = [e.get('step') for e in hist if isinstance(e, dict) and e.get('step')]
    for x in steps:
        if x not in starts[1:]:
            out.append(f'{where}: history step {x!r} is not the start of one of its later plant_capacity.csv rows')
        if steps.count(x) > 1:
            out.append(f'{where}: history step {x!r} is named by more than one event')
    for i in range(1, len(cap_rows)):
        if cap_rows[i]['mw'] != cap_rows[i - 1]['mw'] and starts[i] not in steps:
            out.append(f'{where}: its installed MW changes on {starts[i]} (plant_capacity.csv); name that row in the '
                       'history event behind it (step)')
    cl = p.get('facts', {}).get('closed')
    shut = [e.get('date') for e in hist if isinstance(e, dict) and e.get('kind') == 'closed']
    if cl and published(cl) and str(cl['value']) not in shut:
        out.append(f'{where}: its Closed fact ({cl["value"]}) needs a closed event with the same date in its history')
    for e in hist:
        if isinstance(e, dict) and e.get('kind') == 'closed' and published(e) and not (cl and published(cl)):
            out.append(f'{where}: a published closed event needs a published Closed fact with its date')
    return out


def check():
    problems = []
    srcs = {}
    for i, r in enumerate(read_csv(SOURCES), start=2):
        where = f'plant_sources.csv line {i} ({r["id"]})'
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', r['id']):
            problems.append(f'{where}: an ID is lowercase letters, digits and hyphens')
        if r['id'] in srcs:
            problems.append(f'{where}: duplicate ID')
        if r['kind'] not in SOURCE_KINDS:
            problems.append(f'{where}: kind must be public or research')
        if r['opened'] and not is_date(r['opened']):
            problems.append(f'{where}: opened must be a date (YYYY-MM-DD), not in the future')
        srcs[r['id']] = r
    plants = load()
    cap = {}
    for r in read_csv(CAPACITY):
        cap.setdefault(r['plant'], []).append(r)
    for rs in cap.values():
        rs.sort(key=lambda r: r['start'] or '0000')
    tracker = set(cap)
    have = {p.get('plant') for p in plants.values()}
    for name in sorted(tracker - have):
        problems.append(f'no plant file for {name!r} (expected facilities/plants/{slug(name)}.toml)')
    for s, p in plants.items():
        where = f'plants/{s}.toml'
        for k in sorted(set(p) - TOP_KEYS):
            problems.append(f'{where}: unknown key {k!r}')
        for k in sorted(set(p.get('facts', {})) - FACT_KEYS):
            problems.append(f'{where}: unknown fact {k!r}')
        if p.get('slug') != s:
            problems.append(f'{where}: slug must match the file name')
        if not p.get('name'):
            problems.append(f'{where}: no name')
        if 'title_name' in p and not (isinstance(p['title_name'], str) and p['title_name'].strip()):
            problems.append(f'{where}: title_name must be a non-empty string')
        if p.get('plant') and slug(p['plant']) != s:
            problems.append(f'{where}: the slug must be the tracker\'s slug for {p["plant"]!r} ({slug(p["plant"])})')
        if not p.get('plant') and slug(p.get('name', '')) != s:
            problems.append(f'{where}: a station with no Elenz data takes its slug from its name')
        if p.get('plant'):
            for k in ('fuel', 'page', 'supply'):
                if k in p:
                    problems.append(f'{where}: {k!r} is only for a station with no Elenz data (its header comes from Elenz\'s data)')
        elif p.get('fuel') not in NO_DATA_FUELS:
            problems.append(f'{where}: a station with no Elenz data needs fuel, one of {", ".join(sorted(NO_DATA_FUELS))}')
        if 'page' in p and p['page'] is not False:
            problems.append(f'{where}: page is either left out or false (never published)')
        also = p.get('fuels_also', [])
        if not isinstance(also, list) or any(k not in NO_DATA_FUELS for k in also) or len(set(also)) != len(also):
            problems.append(f'{where}: fuels_also is a list of fuels, each one of {", ".join(sorted(NO_DATA_FUELS))}, no repeats')
        if 'supply' in p and p['supply'] not in SUPPLY:
            problems.append(f'{where}: supply must be one of {", ".join(sorted(SUPPLY))}')
        if p.get('reviewed') and not is_date(p['reviewed']):
            problems.append(f'{where}: reviewed must be a date (YYYY-MM-DD), not in the future')
        problems += history_problems(where, p, cap.get(p.get('plant'), []))
        for label, e, alt in entries(p):
            at = f'{where} {label}'
            if not isinstance(e, dict) or 'value' not in e:
                problems.append(f'{at}: needs a value')
                continue
            if e.get('grade') not in GRADES:
                problems.append(f'{at}: grade must be A, B or C')
            if not cited(e):
                problems.append(f'{at}: needs a source')
            for x in cited(e):
                if x not in srcs:
                    problems.append(f'{at}: unknown source {x!r} (add it to plant_sources.csv)')
            if e.get('checked') and not is_date(e['checked']):
                problems.append(f'{at}: checked must be a date (YYYY-MM-DD), not in the future')
            if alt and e.get('checked'):
                problems.append(f'{at}: an alternative is never published; move it to the main value to publish it')
            if label in ('location', 'grid_connection') and not (
                    isinstance(e['value'], list) and len(e['value']) == 2
                    and in_nz(*e['value'])):
                problems.append(f'{at}: value must be [latitude, longitude] in New Zealand')
            if label.startswith('stations[') and 'location' in e and not (
                    isinstance(e['location'], list) and len(e['location']) == 2
                    and in_nz(*e['location'])):
                problems.append(f'{at}: location must be [latitude, longitude] in New Zealand')
            if published(e) and not alt:
                if e.get('grade') not in ('A', 'B'):
                    problems.append(f'{at}: only grade A and B facts are published')
                for x in cited(e):
                    r = srcs.get(x)
                    if r and r['kind'] != 'public':
                        problems.append(f'{at}: cites {x!r}, a research-only source; a published fact needs a public one')
                    if r and not (r['title'] and r['url'] and r['opened']):
                        problems.append(f'{at}: its source {x!r} needs a title, address and date opened')
                if e['value'] in ('', []):
                    problems.append(f'{at}: a published fact needs a value')
    for i, r in enumerate(read_csv(IMAGES), start=2):
        where = f'plant_images.csv line {i} ({r.get("file")})'
        if list(r) != IMAGE_FIELDS:
            problems.append(f'plant_images.csv: columns must be {",".join(IMAGE_FIELDS)}')
            break
        if r['slug'] not in plants:
            problems.append(f'{where}: no plant file {r["slug"]!r}')
        if not LICENCE.match(r['licence']):
            problems.append(f'{where}: licence {r["licence"]!r} isn\'t one we can use (CC BY, CC BY-SA, CC0, public '
                            'domain, no known copyright restrictions, or used with permission)')
        if r['focus'] and not re.fullmatch(r'\d{1,3}% \d{1,3}%', r['focus']):
            problems.append(f'{where}: focus {r["focus"]!r} must look like "50% 30%" (where the crop is anchored: across, down)')
        for k in ('file', 'title', 'author', 'source_url', 'checked'):
            if not r[k]:
                problems.append(f'{where}: {k} is required')
        if r['checked'] and not is_date(r['checked']):
            problems.append(f'{where}: checked must be a date (YYYY-MM-DD)')
    for p in problems:
        print('PROBLEM', p)
    return not problems


def summary():
    plants = load()
    facts = [(s, label, e) for s, p in plants.items() for label, e, alt in entries(p) if not alt]
    done = sum(1 for _, _, e in facts if published(e))
    reviewed = sum(1 for p in plants.values() if p.get('reviewed'))
    left = sum(1 for p in plants.values() if p.get('to_check'))
    images = len(read_csv(IMAGES))
    print(f'{len(plants)} plant files; {done} of {len(facts)} facts checked; {reviewed} plants reviewed; '
          f'{left} with something to check; {images} images')


if __name__ == '__main__':
    if '--check' in sys.argv:
        ok = check()
        print('plant files: ok' if ok else 'plant files: problems found')
        sys.exit(0 if ok else 1)
    summary()
