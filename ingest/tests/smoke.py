"""Smoke test for the ingest code, run on every push (.github/workflows/checks.yml) and locally:

  python3 ingest/tests/smoke.py

Uses one hour of a real daily dispatch file (15 Oct 2026, 6:15-7:10 pm, sample_dispatch.csv.gz) and the matching
interim final prices for the reference and Prices-page nodes (sample_final.csv). No network, no keys, no store.
Checks that the live path (state.compact -> merge -> assemble) and the history path (half-hourly state -> final
prices -> build_month -> daily summary -> combine_days) still run and produce the fields the website reads.
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp(prefix='elenz-smoke-')
os.environ['ELENZ_DATA'] = os.path.join(tmp, 'data')
os.environ['ELENZ_OUT'] = os.path.join(tmp, 'out')
sys.path.insert(0, os.path.dirname(HERE))

import json  # noqa: E402

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import build_tracker as bt  # noqa: E402
import history  # noqa: E402
import state as st  # noqa: E402
from common import overrides  # noqa: E402

failures = []


def check(cond, msg):
    print(('ok    ' if cond else 'FAIL  ') + msg)
    if not cond:
        failures.append(msg)


raw = pd.read_csv(os.path.join(HERE, 'sample_dispatch.csv.gz'), keep_default_na=False)

# ---------- live path ----------
s = st.merge(None, st.compact(raw, 'file'))
check(len(s) == 12, f'compact: 12 five-minute intervals ({len(s)})')
check({'P|NI', 'P|SI', 'L|NI', 'L|SI', 'T'} <= set(s.columns), 'compact: reference prices, island load, Tiwai')
check(s['P|NI'].between(-100, 20000).all() and s['P|SI'].between(-100, 20000).all(), 'compact: reference prices plausible')
check('P|WKM' in s and s['P|WKM'].notna().all(), 'compact: Whakamaru price (a generating node, in the daily files)')
s2 = st.loads(st.dumps(s))
check(s2.shape == s.shape, 'state: survives the gzip round trip')
check(not len(st.suspect(s)), 'partial: no complete interval flagged')
# an incomplete case (19 Oct 2026, 13:00 NZDT): most rows missing from one interval
t6 = sorted(raw.IntervalDateTime.unique())[6]
cut = raw[(raw.IntervalDateTime != t6) | (np.arange(len(raw)) % 4 == 0)]
sp = st.mark_partial(st.merge(None, st.compact(cut, 'file')), log=lambda *a: None)
check(list(sp.index[sp.src == 'partial']) == [s.index[6]], 'partial: the incomplete interval, and only it, marked')
sp = st.mark_partial(st.merge(sp, s.iloc[[6]]), log=lambda *a: None)
check(not (sp.src == 'partial').any(), 'partial: put back once the whole case arrives')
check(bt.runs(np.array([0, 1, 1, 0, 1], bool)) == [[1, 2], [4, 1]], 'partial: filled intervals listed as runs')

full = pd.date_range(s.index.min(), s.index.max(), freq='5min')
g = s.reindex(full)
zero = pd.Series(0.0, index=full)
js = bt.assemble(g, full, {'NI': zero, 'SI': zero}, log=lambda *a: None)
gen = sum(np.array(js[i][k]) for i in ('NI', 'SI') for k in bt.KEYS if k != 'batt')
check(js['N'] == len(full) and len(js['NI']['price']) == len(full), 'assemble: series on the time grid')
check(gen.min() > 2000, f'assemble: NZ generation above 2,000 MW at the evening peak ({gen.min():.0f})')
check(all(k in js['NI'] for k in bt.KEYS), 'assemble: every fuel key present, including bio and waste')
names = {p['name']: p['fuel'] for p in js['plants']}
check(names.get('Kinleith') == 'bio' and names.get('Kawerau (Onepu)') == 'geo' and names.get('Glenbrook Steel') == 'waste',
      'assemble: Kinleith is bioenergy, Kawerau (Onepu) geothermal, Glenbrook waste heat')
check('WKM' in js.get('nodes', {}), 'assemble: node prices written')
json.dumps(js, allow_nan=False)
check(True, 'assemble: JSON has no NaN')

# ---------- history path ----------
hh = s.drop(columns=['src', 'R'])
tp = hh.index.floor('30min')
h = hh.groupby(tp).mean()
h.insert(0, 'n', hh.groupby(tp).size())
h.index.name = 't'
for c in history.irr_cols():
    h[c] = np.nan
with open(os.path.join(HERE, 'sample_final.csv'), 'rb') as f:
    fin = history.parse_final(f.read(), interim=True)
check(fin is not None and set(history.final_cols()) <= set(fin.columns), 'parse_final: reference and extra nodes')
h = h.join(fin, how='left')
cols = history.final_cols()
check(h[cols].notna().all().all(), 'parse_final: every half-hour of the sample priced')
cap = bt.default_capacity()
hhj, dd = history.build_month(h, '2026-10', cap, log=lambda *a: None)
json.dumps(hhj, allow_nan=False)
json.dumps(dd, allow_nan=False)
check(abs(hhj['NI']['price'][0] - float(fin['F|NI'].iloc[0])) < 0.01, 'build_month: history uses the final price')
check(set(overrides()['price_nodes']) <= set(hhj.get('nodes', {})), 'build_month: every extra node in the half-hourly file')
import tod  # noqa: E402
tp = tod.profile(hhj)
check(len(tp['NI']['hydro']) == 48 and len(tp['SI']['price']) == 48 and sum(x is not None for x in tp['NI']['hydro']) >= 1,
      'tod: a month by half-hour of the day (48 slots)')
import plant_history  # noqa: E402
ps = plant_history.summarise(hhj)
man = ps['p'].get('Manapōuri', [0, 0])
check(man[0] > 0 and man[1] == 0, f'plant history: a station\'s energy for the month ({man[0]:.0f} MWh)')
pf = plant_history.build({'2026-09': ps, '2026-10': ps}, ['2026-09', '2026-10', '2026-11'])
check(pf['left'] == 1 and pf['src'] == 'dd' and pf['plants']['Manapōuri']['g'] == [round(man[0])] * 2,
      'plant history: plant-major months, months still to read counted')
check(plant_history.build(plant_history.unpack(pf), ['2026-09', '2026-10', '2026-11'])['plants'] == pf['plants'],
      'plant history: the published file reads back unchanged')

# plant index (plant_pages.point): a checked point, a draft from a public source, the grid connection, never OSM
import plant_pages  # noqa: E402
srcs = {'wd': {'kind': 'public'}, 'ea-nsp': {'kind': 'public'}, 'osm': {'kind': 'research'}}
loc = lambda src, ch='': {'value': [-45.5, 167.3], 'source': src, 'grade': 'B', 'checked': ch}  # noqa: E731
grid = {'value': [-45.6, 167.2], 'source': 'ea-nsp', 'grade': 'A', 'checked': ''}
check(plant_pages.point({'location': loc('wd', '2026-11-18')}, srcs)['checked'] is True, 'plant index: a checked location')
check(plant_pages.point({'location': loc('wd'), 'grid_connection': grid}, srcs) == {'lat': -45.5, 'lon': 167.3, 'basis': 'station', 'checked': False},
      'plant index: an unchecked location from a public source is a draft point')
check(plant_pages.point({'location': loc('osm'), 'grid_connection': grid}, srcs)['basis'] == 'grid connection',
      'plant index: an OpenStreetMap point is never used; the grid connection is')
check(plant_pages.point({'location': loc('osm')}, srcs) is None, 'plant index: no public point, no dot')
# other names for the page's structured data (plant_pages.other_names): checked only, a list or one string split by ';'
check(plant_pages.other_names({'value': ['A', 'B'], 'checked': '2026-12-03'}) == ['A', 'B'], 'plant other names: a list')
check(plant_pages.other_names({'value': 'A; B', 'checked': '2026-12-03'}) == ['A', 'B'], 'plant other names: split on ;')
check(plant_pages.other_names({'value': 'A', 'checked': ''}) == [], 'plant other names: unchecked, none')
# aerial views (plant_pages.aerial_on): only while centred on the plant file's location
check(plant_pages.aerial_on({'lat': '-45.5', 'lon': '167.3'}, loc('wd', '2026-11-18')), 'plant aerials: centred on the location')
check(not plant_pages.aerial_on({'lat': '-45.5', 'lon': '167.31'}, loc('wd', '2026-11-18')), 'plant aerials: an old point is stale')
# per-station aerial views (plant_pages.aerial_views): each station with its own checked point, in file order, named
row = lambda v, lat, lon: {'slug': 'x', 'view': v, 'file': f'aerial/x-{v}.webp', 'lat': str(lat), 'lon': str(lon), 'across_m': '420', 'imagery': 'I'}  # noqa: E731
stn = lambda n, lat, ch='2026-11-18': {'value': n, 'location': [lat, 167.3], 'checked': ch, 'source': 'wd'}  # noqa: E731
mk = {'location': loc('wd', '2026-11-18'), 'name': 'Two', 'stations': [stn('A', -45.5), stn('B', -45.4), stn('C', -45.3), stn('D', -45.2, '')]}
rows = [row('site', -45.5, 167.3), row('s2', -45.4, 167.3), row('s3', -45.3, 167.3), row('s4', -45.2, 167.3)]
av = plant_pages.aerial_views('x', mk, mk['location'], rows, {'x': 'site'})
check([v['name'] for v in av] == ['A', 'B', 'C'] and [v['k'] for v in av] == ['site', 's2', 's3'],
      'plant aerials: a view of each station with a checked point, the plant\'s own point named for its station')
check(av[1]['lat'] == -45.4, 'plant aerials: a station view carries its own point')
check(plant_pages.aerial_views('x', mk, mk['location'], rows[:2], {'x': 'site'})[1]['name'] == 'B'
      and len(plant_pages.aerial_views('x', mk, mk['location'], rows[:2], {'x': 'site'})) == 2,
      'plant aerials: a station without its image yet is left out')
mk2 = dict(mk, main_station='C')
check([v['name'] for v in plant_pages.aerial_views('x', mk, mk['location'], rows, {'x': 'site'})] == ['A', 'B', 'C'],
      'plant aerials: the plant\'s own point is the main site, first')
check([v['name'] for v in plant_pages.aerial_views('x', mk2, mk2['location'], rows, {'x': 'site'})] == ['C', 'A', 'B'],
      'plant aerials: main_station puts another station first, the rest in order')
one = plant_pages.aerial_views('x', {'location': loc('wd', '2026-11-18'), 'name': 'One', 'stations': [stn('A', -45.5)]}, mk['location'], rows[:1], {})
check(len(one) == 1 and 'name' not in one[0], 'plant aerials: one picture carries no name')
check(plant_pages.aerial_views('x', mk, loc('wd', '2026-11-18') | {'value': [-45.55, 167.3]}, rows, {}) is None,
      'plant aerials: a moved plant point leaves no views')
# image credits for /methods/plants (plant_pages.credits): photos by plant name, each imagery collection counted once a page
im = lambda t: {'title': t, 'author': 'A', 'source_url': 'u', 'licence': 'CC0 1.0', 'licence_url': ''}  # noqa: E731
cr = plant_pages.credits({'b': {'reviewed': '2026-11-24'}, 'a': {}},
                         {'b': {'name': 'Beta', 'images': [], 'aerial': [{'imagery': 'I'}, {'imagery': 'I'}]},
                          'a': {'name': 'Ōtāhuhu', 'images': [im('one'), im('two')], 'aerial': [{'imagery': 'J'}]}})
check([p['title'] for p in cr['photos']] == ['one', 'two'] and cr['photos'][0]['name'] == 'Ōtāhuhu', 'plant credits: photos by plant name, in file order')
check(cr['imagery'] == [{'collection': 'I', 'pages': 1}, {'collection': 'J', 'pages': 1}], 'plant credits: a collection counts once a page')
check(cr['summary'] == {'pages': 2, 'reviewed': 1, 'facts_only': 0, 'with_photo': 1, 'photos': 2, 'timelines': 0}, 'plant credits: the summary counts')
# the capacity chart before Elenz's records (plant_pages.early_steps): forward from a commissioned event with MW, worked
# back from the first counted figure without one, nothing for a plant commissioned once the records run
ce = lambda d, k='other', **x: {'date': d, 'kind': k, 'value': 'An event.', 'source': 'wd', 'grade': 'A', 'checked': '2026-12-06', **x}  # noqa: E731
rw = lambda s, mw: {'start': s, 'mw': mw, 'basis': 'override'}  # noqa: E731
es = plant_pages.early_steps({'history': [ce('1958-11-15', 'commissioned', mw=6.5), ce('1960', 'unit added', mw=95.5),
                                          ce('2005-06', 'unit added', mw=14)]}, [rw('', '167'), rw('2005-06-01', '181')])
check(es == [{'from': '1958-11-15', 'date': '1958-11-15', 'mw': 6.5}, {'from': '1960-01-01', 'date': '1960', 'mw': 102.0}],
      'plant capacity before the records: forward from the commissioned MW, later events left to the counted rows')
check(plant_pages.early_steps({'history': [ce('1982', 'commissioned'), ce('1990', 'derated', mw=-50)]}, [rw('', '1000')])
      == [{'from': '1982-01-01', 'date': '1982', 'mw': 1050.0}, {'from': '1990-01-01', 'date': '1990', 'mw': 1000.0}],
      'plant capacity before the records: worked back from the first counted MW')
check(plant_pages.early_steps({'history': [ce('1999', 'commissioned', mw=55)]}, [rw('1999-10-01', '55')]) is None,
      'plant capacity before the records: none in the year the records start')
check(plant_pages.early_steps({'history': [ce('1989', 'commissioned', mw=2.4, checked='')]}, [rw('1999-01-01', '6')]) is None,
      'plant capacity before the records: only from a checked commissioned event')
# where a station with no Elenz data shows up (plant_pages.output_line): a closed station's note by when it closed
ol = lambda st, y, **x: plant_pages.output_line({'name': 'X', 'fuel': 'gas', **x}, st, y)['text']  # noqa: E731
check(ol('closed', '1991') == 'X closed in 1991, before Elenz’s records begin in 1997.', 'plant output note: closed before the records')
check('no output in Elenz’s records, which begin in August 1997' in ol('closed', '1997'), 'plant output note: a grid station closed in 1997')
gc = {'value': [-45.85, 170.47], 'code': 'HWB0331 HALFWAY BUSH', 'source': 'wd', 'grade': 'A', 'checked': '2026-12-06'}
check(ol('closed', '2025', grid_connection=gc).startswith('X was on a local network') and 'Until it closed in 2025' in ol('closed', '2025', grid_connection=gc)
      and 'reached the grid at Halfway Bush (HWB0331), where it was counted' in ol('closed', '2025', grid_connection=gc),
      'plant output note: an embedded station closed since the records began, in the past tense')
check(ol('operating', None).startswith('X is on a local network'), 'plant output note: an operating embedded station')
# a plant's [[history]] (plant_files.history_problems): oldest first, known kinds, mw signed by kind, every capacity step
# named by an event, a Closed fact matched by a closed event
import plant_files  # noqa: E402
ev = lambda d, k='other', **x: {'date': d, 'kind': k, 'value': 'An event.', 'source': 'wd', 'grade': 'B', 'checked': '', **x}  # noqa: E731
caps = [{'start': '', 'mw': '100'}, {'start': '2010-05-01', 'mw': '120'}]
hp = lambda h, **x: plant_files.history_problems('x', {'history': h, **x}, caps)  # noqa: E731
check(hp([ev('1990', 'commissioned', mw=100), ev('2010-05', 'uprated', mw=20, step='2010-05-01'), ev('2010')]) == [],
      'plant history list: a good list passes (a year and a day in it compare as neither before nor after)')
check(any('oldest first' in x for x in hp([ev('2000'), ev('1999-12'), ev('2010', step='2010-05-01')])), 'plant history list: oldest first')
check(any('name that row' in x for x in hp([ev('1990')])), 'plant history list: a capacity step needs an event')
check(any('mw is +' in x for x in hp([ev('2010', 'derated', mw=20, step='2010-05-01')])), 'plant history list: a derating is negative')
check(any('has no mw' in x for x in hp([ev('2010', 'owner', mw=5, step='2010-05-01')])), 'plant history list: an owner change has no MW')
check(any('date must be' in x for x in hp([ev('2010-13', step='2010-05-01')])), 'plant history list: a real date')
check(any('Closed fact' in x for x in hp([ev('2010', step='2010-05-01')], facts={'closed': {'value': '2012', 'checked': '2026-12-05'}})),
      'plant history list: a Closed fact needs a closed event')
check(hp([], facts={'closed': {'value': '2012', 'checked': '2026-12-05'}}) == [], 'plant history list: a plant without one is left alone')
json.dumps(pf, allow_nan=False)
for k in ('p10', 'p90', 'pmin', 'pmax', 'n500', 'n1000', 'rv_hydro', 'rv_geo', 'batt_d', 'batt_c', 'rv_battc'):
    check(k in dd['NI'] and len(dd['NI'][k]) == len(dd['t']), f'daily: {k}')
check(dd['NI']['pmin'][0] <= dd['NI']['p10'][0] <= dd['NI']['p90'][0] <= dd['NI']['pmax'][0], 'daily: pmin <= p10 <= p90 <= pmax')
cap_h = dd['NI']['rv_hydro'][0] / max(dd['NI']['hydro'][0], 1)
check(dd['NI']['pmin'][0] * 0.9 <= cap_h <= dd['NI']['pmax'][0] * 1.1, f'daily: hydro captured price within the day\'s range ({cap_h:.0f})')
day = history.combine_days([dd, dd])
check(day['N'] == 2 * len(dd['t']) and len(day['nodes']['OTA']) == day['N'], 'combine_days: node prices joined')
check(len(day['NI']['p10']) == day['N'], 'combine_days: price spread joined')

# ---------- metered history path (metered.py) ----------
# one day of each metered file (15 Sep 2026, and 15 Aug 1997 in the early file layouts), in sample_metered/
import gzip  # noqa: E402
from datetime import date  # noqa: E402

import hvdc  # noqa: E402
import metered as mt  # noqa: E402

MET = os.path.join(HERE, 'sample_metered')


def met_get(url, timeout=None):
    p = os.path.join(MET, url.split('/')[-1] + '.gz')
    return gzip.open(p).read() if os.path.exists(p) else None


ms = mt.fetch_month(met_get, date(2026, 9, 1), log=lambda *a: None)
check(ms is not None and len(ms) == 48, f'metered: one day of trading periods ({0 if ms is None else len(ms)})')
check(mt.complete(ms, date(2026, 9, 1)), 'metered: Generation_MD, grid flows and embedded generation all present')
mgen = mt.generation(ms, '2026-09', log=lambda *a: None)
mtot = sum(sum(v.values()) for v in mgen.values())
check(3500 < float(mtot.mean()) < 7000, f'metered: NZ generation plausible ({float(mtot.mean()):.0f} MW)')
mnames = {k[0] for k in mgen}
check({'Huntly Rankines', 'Manapōuri', 'Mangahao', 'Kinleith'} <= mnames, 'metered: stations mapped by metered_plants.csv')
mang = sum(mgen[[k for k in mgen if k[0] == 'Mangahao'][0]].values())
net = ms['M|MHO0331 mangahao'].mean()
check(float(mang.mean()) > 3 * net, f'metered: Mangahao gross from the embedded meter ({float(mang.mean()):.1f} MW, net {net:.1f})')
mfull = pd.date_range(ms.index.min(), ms.index.max(), freq='30min')
mg = ms.reindex(mfull)
mg['src'] = 'file'
mg['n'] = 0
mjs = bt.assemble(mg, mfull, {'NI': pd.Series(0.0, index=mfull), 'SI': pd.Series(0.0, index=mfull)}, log=lambda *a: None, metered=mgen)
dem = np.array(mjs['NI']['metered']) + np.array(mjs['SI']['metered'])
mgent = sum(np.array(mjs[i][k]) for i in ('NI', 'SI') for k in bt.KEYS)
check(0.9 < dem.mean() / mgent.mean() < 1.0, f'metered: demand a little under generation (losses; {dem.mean():.0f} vs {mgent.mean():.0f} MW)')
check(np.mean(mjs['SI']['tiwai']) > 300, 'metered: Tiwai from Grid_export_to_Tiwai')
hl = [p for p in mjs['plants'] if p['name'] == 'Huntly Rankines']
check(bool(hl) and hl[0]['cap'] and hl[0]['units'], 'metered: Huntly Rankines one plant with capacity and units')
o97 = mt.fetch_month(met_get, date(1997, 8, 1), log=lambda *a: None)
check(o97 is not None and len(o97) == 48 and mt.complete(o97, date(1997, 8, 1)), 'metered 1997: early layout (dd/mm/yyyy dates) read')
g97 = mt.generation(o97, '1997-08', log=lambda *a: None)
t97 = sum(sum(v.values()) for v in g97.values())
check(3000 < float(t97.mean()) < 6000, f'metered 1997: generation plausible ({float(t97.mean()):.0f} MW)')


def _clock_csv(day, n, missing=()):
    """A one-row Generation_MD day with TP k = k (blank for missing and beyond n), dd/mm/yyyy dates as before 2009."""
    vals = ['' if k in missing or k > n else str(k * 500) for k in range(1, 51)]
    return (f'POC_Code,Gen_Code,Trading_date,{",".join(f"TP{k}" for k in range(1, 51))}\n'
            f'ABC0111,abc,{day:%d/%m/%Y},{",".join(vals)}\n').encode()


# Grid_import stands in for KAW0112's Generation_MD row before 2020 (IMPORT_STAND_IN)
def _kaw_get(url, timeout=None):
    cols = ','.join(f'TP{k}' for k in range(1, 49))
    kwh = ','.join(['10000'] * 48)   # 20 MW
    if url.endswith('_Generation_MD.csv'):
        return f'POC_Code,Gen_Code,Trading_date,{cols}\nHLY2201,huntly_main,15/06/2018,{kwh}\n'.encode()
    if url.endswith('_Grid_import.csv') or url.endswith('_Grid_export.csv'):
        return f'POC,Trading_date,{cols}\nKAW0112,15/06/2018,{kwh}\nHLY2201,15/06/2018,{kwh}\n'.encode()
    if url.endswith('_Embedded_generation.csv'):
        return f'POC,Flow_Direction,Trading_date,{cols}\nABC0111,I,15/06/2018,{kwh}\n'.encode()
    return None


k18 = mt.fetch_month(_kaw_get, date(2018, 6, 1), log=lambda *a: None)
check(mt.complete(k18, date(2018, 6, 1)) and (k18['M|KAW0112 norskeskog'] == 20).all(), 'metered: Grid_import stands in for KAW0112')
check(k18['J|NI'].fillna(0).eq(0).all(), 'metered: the stand-in is not counted again as an import in demand')
kgen = mt.generation(k18, '2018-06', log=lambda *a: None)
check(('Kawerau (Onepu)', 'geo', 'NI') in kgen, 'metered: the stand-in maps to Kawerau (Onepu), geothermal')
del k18['M|KAW0112 norskeskog']
check(not mt.complete(k18, date(2018, 6, 1)), 'metered: a month saved before the stand-in is read again')
check(not mt.stand_ins(date(2012, 12, 1)) and not mt.stand_ins(date(2020, 1, 1)), 'metered: the stand-in covers 2013-2019 only')

fw = mt.read_emi(_clock_csv(date(2005, 10, 2), 46, missing=(5, 6))).set_index('t').mw   # clocks forward, by the clock
fw_mw = fw.tolist()
check(len(fw) == 46 and fw_mw[:4] == [1, 2, 3, 4] and fw_mw[4] == 7 and fw_mw[43] == 46 and fw_mw[44:] == [46, 46],
      'metered: clocks-forward day numbered by the clock renumbered straight (last hour from TP46)')
bk = mt.read_emi(_clock_csv(date(2005, 3, 20), 48)).set_index('t').mw.tolist()          # clocks back, 48 periods
check(len(bk) == 50 and bk[:6] == [1, 2, 3, 4, 5, 6] and bk[6:8] == [5, 6] and bk[49] == 48,
      'metered: clocks-back day numbered by the clock renumbered straight (repeated hour from TP5-6)')
st50 = mt.read_emi(_clock_csv(date(2026, 4, 5), 50)).set_index('t').mw.tolist()         # already straight: unchanged
check(st50 == [float(k) for k in range(1, 51)], 'metered: a straight-numbered clock-change day left as it is')
check(mt.clock_month(date(2005, 3, 1)) and not mt.clock_month(date(2005, 4, 1)) and not mt.clock_month(date(2009, 4, 1)),
      'metered: months with a clock-numbered change day are refetched')
h97 = hvdc.parse_metered(met_get('x/199708_HVDC_flows.csv'))
h26 = hvdc.parse_metered(met_get('x/202609_HVDC_flows.csv'))
check(len(h97) == 48 and h97['H|BEN'].abs().max() > 50, 'hvdc: 1997 layout (HVDC_BN/BS/HN/HS) parsed')
check(len(h26) == 48 and (h26['H|BEN'] - h26['H|HAY']).abs().mean() < 80, 'hvdc: current layout parsed, ends within link losses')
# the two-row months (HVDC_BN and HVDC_HS only, Dec 1997-Dec 2002): the receiving ends are estimated, not zero
_hdr = 'POC,NWK_Code,GENERATION_TYPE,TRADER,UNIT_MEASURE,FLOW_DIRECTION,STATUS,TRADING_DATE,' + ','.join(f'TP{i}' for i in range(1, 51))
_row = lambda poc, kwh: f'{poc},QQQQ,DC,TPNZ,kWh,X,F,01/06/2001,' + ','.join([str(kwh)] * 48) + ',,'   # noqa: E731
h2 = hvdc.parse_metered((_hdr + '\n' + _row('HVDC_BN', 500000) + '\n' + _row('HVDC_HS', 0) + '\n').encode())
_loss = hvdc.LOSS_NORTH[0] * 1000 + hvdc.LOSS_NORTH[1] * 1000 ** 2
check(abs(h2['H|BEN'].iloc[0] - 1000) < 1 and abs(h2['H|HAY'].iloc[0] - (1000 - _loss)) < 1,
      'hvdc: two-row layout, Haywards estimated as Benmore less the link losses (%.0f MW)' % h2['H|HAY'].iloc[0])
_mid = pd.Series([500.0, -500.0, 0.0])
_ben, _hay = hvdc.ends(_mid)
check(_ben[0] > 500 > _hay[0] and _hay[1] < -500 < _ben[1] and _ben[2] == _hay[2] == 0,
      'hvdc: the sending end carries the extra losses both ways (Benmore northward, Haywards southward)')

# the /now price explainer (explain.py): usual values from history, offer stacks, the live block and price setter
import explain as ex  # noqa: E402

base = ex.baseline([ex.factors(hhj)])
check(len(base['hi']['med']) == ex.SLOTS and len(base['NZ']['wind']) == ex.SLOTS and base['level'] > 0,
      'explain: usual values for every half-hour of the week, and a year median')
run = [p for p in js['plants'] if p['isl'] == 'NI' and p['fuel'] in ('hydro', 'gas', 'geo') and p['s'][-1] > 20]
pl = run[0]
mw, price = float(pl['s'][-1]), float(js['NI']['price'][-1])
tp = ex.trading_period(pd.Timestamp(js['t0'] + (js['N'] - 1) * js['step'], unit='ms', tz='UTC'))
rows = [f'2026-10-15,{tp},XX,XXX0001,U1,Energy,Injection,,,2026-10-14,00:00,1,Y,{i + 1},999,999,,999,,{m},{p}'
        for i, (m, p) in enumerate([(mw - 10, 0.01), (20, round(price * 1.05, 2)), (50, 9999)])]
rows.append(f'2026-10-15,{tp},XX,XXX0001,U1,Energy,Injection,,,2026-10-14,00:00,1,N,1,999,999,,999,,500,0.01')  # superseded
head = ('TradingDate,TradingPeriod,ParticipantCode,PointOfConnection,Unit,ProductType,ProductClass,ReserveType,'
        'ProductDescription,UTCSubmissionDate,UTCSubmissionTime,SubmissionOrder,IsLatestYesNo,Tranche,'
        'MaximumRampUpMegawattsPerHour,MaximumRampDownMegawattsPerHour,PartiallyLoadedSpinningReservePercent,'
        'MaximumOutputMegawatts,ForecastOfGenerationPotentialMegawatts,Megawatts,DollarsPerMegawattHour')
import io as _io  # noqa: E402
stacks = ex.reduce_offers(_io.StringIO('\n'.join([head] + rows)), {('XXX0001', 'U1'): pl['name']})
check(len(stacks.get(pl['name'], [])) == tp and len(stacks[pl['name']][tp - 1]) == 3, 'explain: offers reduced to a stack (final offers only)')
E = ex.live(js, base, {'day': '2026-10-15', 'plants': stacks})
check(E is not None and len(E['typ']['med']) >= 52 and set(E['now']) >= {'NZ', 'NI', 'SI', 'hvdc', 'gap'}, 'explain: live block written')
check((E['setter']['NI'] or {}).get('plant') == pl['name'], f'explain: price setter found part way up a tranche ({pl["name"]})')
json.dumps(E, allow_nan=False)
check(ex.live(js, None) is None, 'explain: no block without usual values')
wnd = (E.get('wind') or {}).get('NZ') or {}
check(base.get('v') == ex.VERSION and len(base['wind']['NZ']['s']) > 0 and wnd.get('side') in ('low', 'high') and wnd.get('med') is not None,
      'explain: wind against its four-week median, with recent half-hours')

# records (records.py): month summaries, official and provisional records, runs, settling a provisional record
import copy  # noqa: E402
import records as rc  # noqa: E402

m_off = copy.deepcopy(hhj)
m_off['meta'].update({'source': 'metered', 'final_prices': 1.0, 'hvdc_metered': 1.0})
s_off = rc.summarise(m_off)
nzd = np.array(m_off['NI']['metered']) + np.array(m_off['SI']['metered'])
R = rc.build([s_off], None, lambda m: m_off, now_ms=1)
dm = R['records']['demand_max']['NZ']
check(dm['v'] == int(np.nanmax(nzd)) and dm['steps'][-1] == [dm['t'], dm['v']], 'records: peak demand from the month (progression ends at the record)')
check('ctx' in dm and len(dm['ctx']['day']['v']) >= 1 and dm['ctx']['demand'] == dm['v'], 'records: context for the record half-hour')
check(R['runs']['low_price_run'].get('NZ') is not None or (np.maximum(np.array(m_off['NI']['price']), m_off['SI']['price']) >= rc.LOW_PRICE).all(),
      'records: runs joined')
json.dumps(R, allow_nan=False)
# a later month on dispatch data with higher demand: a provisional record, then confirmed once its metering is in
m_new = copy.deepcopy(m_off)
m_new['t0'] = m_off['t0'] + m_off['N'] * m_off['step']
m_new['meta'].update({'month': '2026-11', 'source': 'dispatch'})
for isl in ('NI', 'SI'):
    m_new[isl]['metered'] = [v + 500 for v in m_new[isl]['metered']]
s_new = rc.summarise(m_new)
R2 = rc.build([s_off, s_new], R, lambda m: m_new if m == '2026-11' else m_off, now_ms=2)
p2 = R2['records']['demand_max']['NZ'].get('prov')
sh, mg = rc._adj('demand_max', 'NZ')
check(p2 is not None and p2['v'] == dm['v'] + 1000 - round(sh) and R2['records']['demand_max']['NZ']['v'] == dm['v'],
      'records: dispatch month sets a provisional record only, its usual shift taken off')
mn = rc.pd.Timestamp(m_new['t0'], unit='ms', tz='UTC').tz_convert(rc.NZ).strftime('%Y-%m')
read2 = lambda m: m_new if m == mn else m_off   # noqa: E731  by the month the timestamps fall in
p2c = rc.build([s_off, s_new], R, read2, now_ms=2)['records']['demand_max']['NZ']['prov']
check('ctx' in p2c and p2c['ctx']['demand'] == dm['v'] + 1000, 'records: the provisional record carries its own day for the chart')
d_new = int(rc._period_start(p2c['t'], 'day'))
D2 = rc.build_detail([s_off, s_new], {'periods': {'day': {'demand_max': {'NZ': {'t': int(rc._period_start(dm['t'], 'day')), 'prov': {'t': d_new}}}}}}, read2)
sp = D2['period_prov'].get('day', {}).get('demand_max', {}).get('NZ') or {}
check(sp.get('t') == d_new and any(v is not None for v in sp.get('v', [])) and 'demand_max' in D2['period'].get('day', {}),
      'records: the detail holds a provisional period record\'s own series beside the official one')
# a dispatch month only just above the record: within the margin, so close to it, not a provisional record
m_near = copy.deepcopy(m_off)
m_near['t0'], m_near['meta'] = m_new['t0'], {**m_new['meta']}
for isl in ('NI', 'SI'):
    m_near[isl]['metered'] = [v + 5 for v in m_near[isl]['metered']]
    m_near[isl]['price'] = [v * 50 for v in m_near[isl]['price']]   # dispatch prices far above anything final
Rn = rc.build([s_off, rc.summarise(m_near)], R, lambda m: m_off, now_ms=2)
dn = Rn['records']['demand_max']['NZ']
check('prov' not in dn and dn.get('near') and dn['near']['m'] == mg, 'records: within the margin is close to the record, not provisional')
check(all('prov' not in x and 'near' not in x for x in Rn['records']['price_max'].values()), 'records: dispatch prices never set a provisional record')
check(rc._beyond('max', 100.0, 100.0, 0.0) is None and rc._beyond('max', 100.1, 100.0, 0.0) == 'prov', 'records: no margin, no close: a tie is not close')
check(rc._beyond('max', 99.2, 99.2, 0.3) is None and rc._beyond('max', 99.3, 99.2, 0.3) == 'near' and rc._beyond('min', 99.1, 99.2, 0.3) == 'near',
      'records: a figure that reads the same as the record is neither close nor provisional')
check(Rn['adj']['plants'] and Rn['adj']['hh']['wind_max']['NZ']['m'] > 0, 'records: corrections published for the site')
m_new['meta']['source'] = 'metered'
R3 = rc.build([s_off, rc.summarise(m_new)], R2, lambda m: m_new if m == '2026-11' else m_off, now_ms=3)
d3 = R3['records']['demand_max']['NZ']
check(d3['v'] == dm['v'] + 1000 and d3.get('since') == 3 and any(x['k'] == 'demand_max' and x['r'] == 'NZ' and x['ok'] for x in R3['resolved']),
      'records: confirmed when the metered month arrives (new, and listed as settled)')
check(not rc.same(R2, R3) and rc.same(R3, {**R3, 'built': 0}), 'records: republished only when something changed')
# other embedded generation (records VERSION 7): the layer counts in generation and the renewable share, not in fuel
# records; a named plant's fill joins its fuel
m_oe = copy.deepcopy(m_off)
N_oe = m_oe['N']
m_oe['oemb'] = {'src': 'recon', 'NI': {'hydro': [50.0] * N_oe, 'other': [50.0] * N_oe}, 'SI': {}, 'named': {'Ngāwhā': [20.0] * N_oe}}
S0, S1 = rc.series(m_off), rc.series(m_oe)
g0, r0 = np.nansum(S0['gen']['NI']), np.nansum(S0['renE']['NI'])
check(abs(np.nansum(S1['gen']['NI']) - g0 - 120 * N_oe) < 1e-6 and abs(np.nansum(S1['renE']['NI']) - r0 - 70 * N_oe) < 1e-6,
      'records: other embedded in generation and the renewable share (unclassified not renewable), named fill in its fuel')
check(np.allclose(S1['hydro_max']['NI'], S0['hydro_max']['NI']) and np.allclose(S1['demand_max']['NI'], S0['demand_max']['NI']),
      'records: fuel records leave the layer out; demand unchanged')
check('SI' not in S1['ren_min'] and 'SI' in S1['ren_max'], 'records: no lowest renewable share for the South Island')
# the current period so far (records.js pace): the newest day's period, each series' sum and count in half-hours
pc = R['pace']
dsum = pc['day']['sums']['NZ']['dem']
last_day = s_off['days']['t'][-1]
dn = [v for t, v in zip(np.array(m_off['t0']) + np.arange(m_off['N']) * m_off['step'], nzd) if t >= last_day and v == v]
check(pc['to'] == s_off['end'] + s_off['step'] and pc['day']['start'] == last_day and dsum[1] == len(dn) and abs(dsum[0] - sum(dn)) < 1,
      'records: the current day so far (pace)')
det = rc.build_detail([s_off], R, lambda m: m_off)
dser = det['period'].get('day', {}).get('demand_max', {}).get('NZ')
check(det['bg']['demand_max']['tp']['NZ'][0] == dm['v'] and (dser is None or (dser['t'] == R['periods']['day']['demand_max']['NZ']['t'] and len(dser['v']) >= 46)),
      'records: detail (best by month behind the progression, the record day itself)')
json.dumps(det, allow_nan=False)
check(R['records']['hydro_min']['NZ']['v'] <= R['records']['hydro_max']['NZ']['v'] and 'price_min' in R['records'] and 'fossil_max' in R['records'],
      'records: hydro high and low, most fossil, lowest price')

# offered capacity (offered.py): final energy offers summed by plant, the cheap part under $1,000, headroom lows
import io as _io  # noqa: E402
import time as _time  # noqa: E402
from datetime import date as _date  # noqa: E402

import offered as of  # noqa: E402
hdr = ('TradingDate,TradingPeriod,ParticipantCode,PointOfConnection,Unit,ProductType,ProductClass,ReserveType,'
       'ProductDescription,UTCSubmissionDate,UTCSubmissionTime,SubmissionOrder,IsLatestYesNo,Tranche,'
       'MaximumRampUpMegawattsPerHour,MaximumRampDownMegawattsPerHour,PartiallyLoadedSpinningReservePercent,'
       'MaximumOutputMegawatts,ForecastOfGenerationPotentialMegawatts,Megawatts,DollarsPerMegawattHour')
rows = [('MAN2201', 'MAN0', 'Energy', 'Injection', 'Y', 300, 10), ('MAN2201', 'MAN0', 'Energy', 'Injection', 'Y', 200, 2000),
        ('MAN2201', 'MAN0', 'Energy', 'Injection', 'N', 999, 1), ('HLY2201', 'HLY5', 'Energy', 'Injection', 'Y', 100, 500),
        ('HLY2201', 'HLY5', 'Reserve', 'Injection', 'Y', 50, 1), ('XXX0001', 'ZZZ0', 'Energy', 'Injection', 'Y', 40, 1)]
csv_text = hdr + '\n' + '\n'.join(f'2026-10-16,{tp},P,{poc},{u},{pt},{pc},,x,2026-10-15,00:00:00.000,1,{y},1,,,,,,{mw},{pr}'
                                     for tp in (1, 2) for poc, u, pt, pc, y, mw, pr in rows)
table = of.units()
unk = {}
red = of.reduce_day(_io.StringIO(csv_text), table, unk)
man = next(k for k in red if k.startswith('Manap'))
check(red[man][0][0] == 500 and red[man][1][0] == 300, f'offered: Manapōuri TP1 offered 500, under $1,000 300 ({red[man][0][0]}, {red[man][1][0]})')
check(red['Huntly 5'][0][1] == 100 and red['Huntly 5'][1][1] == 100, 'offered: Huntly 5 TP2 100 MW, all under $1,000; reserve and old offers ignored')
check('XXX0001 ZZZ0' in unk, 'offered: a unit the register lacks is skipped and reported')
of.fetch_day = lambda d, t, u: of.reduce_day(_io.StringIO(csv_text), t, u)
off, offp, added = of.build_month(_date(2026, 10, 1), None, None, table, [_date(2026, 10, 16)], lambda *a: None, _time.time() + 60)
i0 = of.day_index(_date(2026, 10, 16), off['t0'])
check(added == 1 and off['SI']['hydro']['o'][i0] == 500 and off['NI']['gas']['c'][i0 + 1] == 100 and off['SI']['hydro']['o'][i0 + 2] == 0
      and off['SI']['hydro']['o'][i0 - 1] is None, 'offered: month grid filled for the day (zero where nothing offered, null before)')
hh_fake = {'t0': off['t0'], 'N': off['N'], 'NI': {f: [0] * off['N'] for f in of.DISPATCH}, 'SI': {f: [0] * off['N'] for f in of.DISPATCH}}
hh_fake['SI']['hydro'] = [450] * off['N']
sm = of.summarise(off, hh_fake)
j = sm['t'].index(int(pd.Timestamp('2026-10-16', tz='Pacific/Auckland').timestamp() * 1000))
check(sm['lowO']['NZ'][j] == 0 and sm['lowC']['SI'][j] == 0 and sm['lowOx']['NI'][j] == 0 and sm['lowO']['SI'][j - 1] is None,
      'offered: daily lowest headroom (offered less output, never below zero; no offers, no figure)')

# other embedded generation (embedded.py): a synthetic reconciliation file and month
import gzip as _gzip  # noqa: E402

import embedded as emb  # noqa: E402

lines = ['PointOfConnection,Network,Island,Participant,TradingDate,TradingPeriod,TradingPeriodStartTime,FlowDirection,KilowattHours']
for day in ('2026-01-05', '2026-01-06'):
    for tp in range(1, 49):
        hh = f'{(tp - 1) // 2:02d}:{30 * ((tp - 1) % 2):02d}'
        sun = 1000 if 16 <= tp <= 36 else 0
        for poc, net, tr, kwh in (('AAA0331', 'DUNE', 'XXXX', 2500), ('AAA0331', 'DUNE', 'SUNY', sun),
                                  ('BBB0331', 'MERI', 'MERI', 5000), ('GLN0332', 'COUP', 'ALNT', 700),
                                  ('HWB0331', 'DUNE', 'CNIR', 4000), ('AAA0331', 'DUNE', 'XXXX', 0)):
            lines.append(f'{poc},{net},SI,{tr},{day},{tp},{hh},Injection,{kwh}')
        lines.append(f'AAA0331,DUNE,SI,XXXX,{day},{tp},{hh},Offtake,9999')
inj = emb.read_recon(_gzip.compress('\n'.join(lines).encode()))
t0 = int(pd.Timestamp('2026-01-05', tz='Pacific/Auckland').timestamp() * 1000)
js_e = {'t0': t0, 'step': 1_800_000, 'N': 96, 'plants': [
    {'name': 'A hydro', 'fuel': 'hydro', 'poc': ['AAA0331'], 's': [1.0] * 96},
    {'name': 'Deep Stream', 'fuel': 'hydro', 'poc': ['WPG0331'], 's': [6.0] * 96},
    {'name': 'A farm', 'fuel': 'solar', 'poc': ['AAA0331'], 's': [9.0] * 96}]}
o_e, s_e = emb.residual(inj, js_e)
roles = s_e.role.to_dict()
check(roles[('AAA0331', 'DUNE', 'SUNY')] == 'solar' and roles[('BBB0331', 'MERI', 'MERI')] == 'generator'
      and roles[('GLN0332', 'COUP', 'ALNT')] == 'exclude' and roles[('AAA0331', 'DUNE', 'XXXX')] == 'other',
      'embedded: series sorted into solar, generator network, excluded and other')
check(abs(o_e['AAA0331'].mean() - 4.0) < 1e-9 and len(o_e) == 96 and not o_e.isna().any().any(),
      f'embedded: injection less what is counted at the point (5 - 1 MW; solar plants not counted) ({o_e["AAA0331"].mean():.2f})')
check(abs(o_e['HWB0331'].mean() - 2.0) < 1e-9, 'embedded: a metered point is counted at its grid exit point (8 - 6 MW)')
prof = emb.profile(o_e)
check(prof.shape == (48, o_e.shape[1]) and abs(emb.carry(prof, o_e.index)['AAA0331'].mean() - 4.0) < 1e-9,
      'embedded: average day by half-hour, carried forward')
bl = emb.blend(prof, prof * 3)
check(abs(bl['AAA0331'].mean() - 8.0) < 1e-9 and emb.blend(None, prof) is prof, 'embedded: blend of the latest month and a year earlier')
check(emb.fuel_of('SVL0331') == {'bio': 1.0} and emb.fuel_of('BOB1101') == {'other': 1.0} and emb.name_of('ABY0111') == 'Opuha'
      and emb.name_of('SVL0331') == '', 'embedded: documented fuels, unclassified Bombay, names only where tied to the point')

# a file with offtake rows only (October 2026's first version) counts as not published yet, in both readers
_off = _gzip.compress('\n'.join([lines[0]] + [x for x in lines[1:] if x.endswith(',Offtake,9999')]).encode())
_get_off = lambda u: b'<Name>R/ReconciledInjectionAndOfftake_202601_x.csv.gz</Name>' if 'comp=list' in u else _off   # noqa: E731
import metered as _mt  # noqa: E402
check(emb.fetch(_get_off, '2026-01') is None
      and _mt.fetch_recon(_get_off, pd.Timestamp('2026-01-01'), [{'poc': 'AAA0331', 'code': 'R:XXXX'}], lambda *a: None) is None,
      'embedded: a reconciliation file with no injection rows is treated as not published yet')
# the layer in history months (embedded.month_block): state columns, a metered month, a dispatch month, an estimate
idx_e = o_e.index
koe = pd.DataFrame({'O|KOE1101 NGAG': 6.0}, index=idx_e)
g_e = emb.merge(pd.DataFrame({'x': 0.0}, index=idx_e), emb.state_columns(inj).join(koe, how='outer'))
check(emb.has_recon(g_e) and 'O|AAA0331 XXXX' in g_e and 'O|AAA0331 SUNY' not in g_e and 'O|BBB0331 MERI' not in g_e
      and not g_e.isna().any().any(), 'embedded: state keeps the non-solar series off generator networks, zeros filled')
isl_e = lambda poc: 'NI' if poc.startswith('KOE') else 'SI'   # noqa: E731
ngawha = lambda mw: {'name': 'Ngāwhā', 'fuel': 'geo', 'poc': ['KOE1101'], 's': [mw] * 96}   # noqa: E731
prof_e = {}
blk = emb.month_block(g_e, {**js_e, 'plants': js_e['plants'] + [ngawha(6.0)]}, '2025-12', True, prof_e, 'f1', isl=isl_e)
tot = lambda b, side: sum(np.mean(v) for v in b[side].values())   # noqa: E731
check(blk['src'] == 'recon' and abs(tot(blk, 'SI') - 6.0) < 1e-6 and abs(tot(blk, 'NI')) < 1e-6 and blk['named'] == {}
      and prof_e['2025-12']['plants']['Ngāwhā'][0] == 6.0,
      f'embedded: metered month, the whole named plant counted, nothing left at its point (SI {tot(blk, "SI"):.2f})')
blk = emb.month_block(g_e, {**js_e, 'plants': js_e['plants'] + [ngawha(2.0)]}, '2026-01', False, prof_e, 'f2', isl=isl_e)
check(abs(np.mean(blk['named']['Ngāwhā']) - 4.0) < 1e-6 and abs(tot(blk, 'NI')) < 1e-6 and abs(tot(blk, 'SI') - 6.0) < 1e-6,
      'embedded: dispatch month, the named point\'s leftover goes to its plant (6 - 2 MW)')
blk = emb.month_block(pd.DataFrame({'x': 0.0}, index=idx_e), {**js_e, 'plants': js_e['plants'] + [ngawha(2.0)]},
                      '2026-02', False, prof_e, isl=isl_e)
check(blk['src'] == 'estimate' and blk['from'] == ['2026-01'] and abs(tot(blk, 'SI') - 6.0) < 1e-6
      and abs(np.mean(blk['named']['Ngāwhā']) - 4.0) < 1e-6,
      'embedded: estimate from the average days, the plant\'s rest from its own metered average day')
check(emb.month_block(g_e, js_e, '2008-12', True, {}, isl=isl_e) is None, 'embedded: nothing before 2009')
isl_fake = {'price': [50] * 96, 'metered': [0] * 96, 'underlying': [0] * 96}
dd_e = history.daily({**js_e, 'NI': isl_fake, 'SI': isl_fake, 'hvdcN': [0] * 96, 'plants': [],
                      'meta': {'end': 0}, 'oemb': blk}, '2026-02')
check(len(dd_e['oemb']['SI']['hydro']) == 2 and len(dd_e['oemb']['named']['Ngāwhā']) == 2, 'daily: other embedded by day')
day_e = history.combine_days([dd, dd_e])
check(len(day_e['oemb']['SI']['hydro']) == day_e['N'] and day_e['oemb']['SI']['hydro'][0] == 0,
      'combine_days: other embedded joined, zero before it starts')

# the live week (embedded.live_days in the history job, live_block in the live job)
days_e = emb.live_days(prof_e, ['2026-02', '2026-03'], isl=isl_e)
check(days_e['2026-02']['from'] == ['2026-01'] and abs(sum(np.mean(v) for v in days_e['2026-02']['SI'].values()) - 6.0) < 1e-6
      and days_e['2026-02']['plants']['Ngāwhā'][0] == 6.0, 'embedded: typical days for the live week, layer and named plant')
lb = emb.live_block(days_e, {**js_e, 'plants': js_e['plants'] + [ngawha(2.0)]})
check(list(lb['days']) == ['2026-01'] or set(lb['days']) <= {'2026-01', '2026-02'}, 'embedded: live block names the months it covers')
check(len(lb['named']['Ngāwhā']) == 96 and abs(np.mean(lb['named']['Ngāwhā']) - 4.0) < 1e-6 and emb.live_block({}, js_e) is None,
      'embedded: live block fills in the named plant (typical 6 less dispatched 2 MW)')

# ---------- live irradiance: a failed forecast fetch keeps the stored forecast ----------
import rooftop as _rt  # noqa: E402
import update as _up  # noqa: E402


class _Store(dict):
    get = dict.get

    def put(self, k, v, _type=None):
        self[k] = v


_now = pd.Timestamp.now(tz='UTC').floor('10min')
_old = pd.DataFrame({'G|x': [100.0, 120.0]}, index=[_now - pd.Timedelta(hours=5), _now - pd.Timedelta(hours=4, minutes=50)])
_fc = pd.DataFrame({'G|x': [300.0, 310.0]}, index=[_now - pd.Timedelta(minutes=15), _now + pd.Timedelta(hours=20)])
_st = _Store({'irradiance.json': _rt.irr_dumps(_old, _fc, 0)})
_sat0, _fc0 = _rt.satellite, _rt.forecast


def _down(*a, **k):
    raise OSError('service overloaded')


_rt.satellite, _rt.forecast = (lambda *a, **k: _old), _down
_s, _f, _at = _up.irradiance(_st, lambda *a: None)
_again = _up.IRRADIANCE_MAX_AGE - (_time.time() - _rt.irr_loads(_st['irradiance.json'])[2])
check(_f is not None and len(_f) == 2 and _rt.irr_loads(_st['irradiance.json'])[1] is not None,
      'irradiance: a failed forecast fetch keeps the stored forecast')
check(0 < _again <= _up.IRRADIANCE_RETRY + 5, f'irradiance: a failed fetch is tried again within {_up.IRRADIANCE_RETRY // 60} minutes')
_fresh = pd.DataFrame({'G|x': [500.0]}, index=[_now - pd.Timedelta(minutes=40)])
_fc2 = pd.DataFrame({'G|x': [320.0]}, index=[_now + pd.Timedelta(hours=30)])
_st = _Store({'irradiance.json': _rt.irr_dumps(_old, _fc, 0)})
_rt.satellite, _rt.forecast = (lambda *a, **k: _fresh), (lambda *a, **k: _fc2)
_s, _f, _at = _up.irradiance(_st, lambda *a: None)
check(_s.index.max() == _fresh.index.max() and len(_f) == 1 and _at and abs(_at - _time.time()) < 60
      and _rt.irr_fc_at(_st['irradiance.json']) == _at,
      'irradiance: with the satellite up to date a forecast is still fetched and held in reserve')
_st = _Store({'irradiance.json': _rt.irr_dumps(_fresh, _fc2, 0, _time.time() - 600)})
_rt.forecast = _down
_s, _f, _at = _up.irradiance(_st, lambda *a: None)
check(_f is not None and _time.time() - _rt.irr_loads(_st['irradiance.json'])[2] < 60,
      'irradiance: a reserve forecast fetched in the last three hours is not asked for again')
# the live file says when daylight has no irradiance at all, and how fresh the reserve forecast is (the watchdog reads both)
_jg = bt.build(s, (None, None, None), log=lambda *a: None)
_cols = {f'{k}|{p[0]}': 400.0 if k == 'G' else 150.0 for p in _rt.points()[0] for k in 'GD'}
_fcs = pd.DataFrame(_cols, index=pd.date_range(s.index.min() - pd.Timedelta(hours=1), s.index.max() + pd.Timedelta(hours=1), freq='15min'))
_jf = bt.build(s, (None, _fcs, 1_800_000_000), log=lambda *a: None)
check(_jg['meta']['roof_gap'] is True and _jg['meta']['fc_at'] is None and _jg['NI']['roof'][-1] is None,
      'live: daylight with no irradiance is flagged (roof_gap)')
# with no irradiance at all: no value in daylight (a gap on the page, not zero), zero at night; demand with embedded
# generation and the uncertainty have no value where embedded solar has none, and the file is still valid JSON
_lit = _rt.daylight(pd.date_range(pd.to_datetime(_jg['t0'], unit='ms', utc=True), periods=_jg['N'], freq='5min') + pd.Timedelta(minutes=2.5))
check(all((v is None) == bool(l) for isl in ('NI', 'SI') for v, l in zip(_jg[isl]['roof'], _lit[isl]))
      and all(v == 0 for isl in ('NI', 'SI') for v, l in zip(_jg[isl]['roof'], _lit[isl]) if not l)
      and _lit['NI'].any() and (~_lit['NI']).any(),
      'live: embedded solar without irradiance is null in daylight and zero at night')
check(all((u is None) == (r is None) and (d is None) == (r is None) for isl in ('NI', 'SI')
          for r, u, d in zip(_jg[isl]['roof'], _jg[isl]['roofU'], _jg[isl]['underlying']))
      and json.loads(json.dumps(_jg, allow_nan=False))['NI']['roof'][-1] is None,
      'live: demand with embedded generation and the uncertainty are null where embedded solar is')
_fcw = pd.DataFrame(_cols, index=pd.date_range(s.index.max() - pd.Timedelta(days=8), s.index.max() + pd.Timedelta(hours=1), freq='15min'))
_jw = bt.build(s, (None, _fcw, 1_800_000_000), log=lambda *a: None)
check(all(v is not None for isl in ('NI', 'SI') for k in ('roof', 'underlying') for v in _jw[isl][k]),
      'live: with irradiance every interval has a value')
check(_jf['meta']['roof_gap'] is False and _jf['meta']['fc_at'] == 1_800_000_000_000 and _jf['meta']['fc_end'] > _jf['meta']['end']
      and _jf['NI']['roof'][-1] > 0, 'live: the forecast fills in, with its fetch time and reach in the meta')
_urls = []
_rt.forecast = _fc0
try:
    _rt.forecast(lambda u: _urls.append(u) or b'x')
except Exception:
    pass
check(_urls and 'forecast_days=2' in _urls[0], 'irradiance: the forecast fallback runs past midnight UTC')
_rt.satellite = _sat0

# ---------- the API's rows with fields missing (emi_live.to_frame) ----------
# seen live: RunDateTime null (~3 times a day; every row of the newest interval on 15 Oct 2026) and rows without a
# connection point; a bad row must not fail the update
from datetime import datetime as _dt  # noqa: E402

import emi_live  # noqa: E402

_ok = {'PointOfConnectionCode': 'BEN2202 BEN0', 'FiveMinuteIntervalDatetime': '2026-10-15T18:15:00',
       'RunDateTime': '2026-10-15T05:14:01', 'SPDLoadMegawatt': 0, 'SPDGenerationMegawatt': 300.5, 'DollarsPerMegawattHour': 150.2}
_rows = [_ok, {**_ok, 'PointOfConnectionCode': 'MAN2201 MAN0', 'RunDateTime': None},
         {**_ok, 'PointOfConnectionCode': None}, {**_ok, 'PointOfConnectionCode': 'OHA2201 OHA0', 'FiveMinuteIntervalDatetime': None}]
_tf = emi_live.to_frame(_rows, _dt(2026, 10, 15, 18, 15))
check(list(_tf.columns) == emi_live.COLS and len(_tf) == 3 and set(_tf.UnitCode) == {'BEN0', 'MAN0', 'OHA0'}
      and _tf.RunDateTime.nunique() == 1 and (_tf.IntervalDateTime.str[:16] == '2026-10-15T18:15').all(),
      'live: API rows without a run time or interval borrow them; rows without a connection point are skipped')
_tf = emi_live.to_frame([{**_ok, 'RunDateTime': None}])
check(len(_tf) == 1 and _tf.RunDateTime.iloc[0].startswith('2026-10-15T18:14'),
      'live: with no run time in the whole reply, a row takes a minute before its interval')

# ---------- EA files that change shape: the register (sync.py) and dates (common.ea_dates) ----------
import sync  # noqa: E402
from common import ea_dates  # noqa: E402

_fleet = 'Datasets/Wholesale/Generation/GenerationFleet/Existing/'
check(sync.register_blob([_fleet + '20260301_DispatchedGenerationPlant.csv', _fleet + '20260901_DispatchedGenerationPlant.csv'])
      .endswith('20260901_DispatchedGenerationPlant.csv')
      and sync.register_blob([_fleet + '20260901_DispatchedGenerationPlant.csv', _fleet + 'DispatchedGenerationPlant.csv'])
      == _fleet + 'DispatchedGenerationPlant.csv',
      'register: the undated file (Nov 2026 on) is chosen, else the newest dated one')
try:
    sync.register_blob([_fleet + 'Readme.txt'])
    check(False, 'register: a missing register file stops with a message')
except SystemExit as e:
    check('moved or renamed' in str(e), 'register: a missing register file stops with a message')
_d = ea_dates(['2014-05-02', '2/05/2014', 'null', '', None, '30/09/2015'])
check([None if pd.isna(x) else f'{x:%Y-%m-%d}' for x in _d] == ['2014-05-02', '2014-05-02', None, None, None, '2015-09-30'],
      'dates: ISO and day-first EA dates both read the right way round')

# ---------- months built from metered data (history.metered_months, for the watchdog's metered check) ----------
class _Store(dict):
    def get(self, k):
        return dict.get(self, k)


_st = _Store({f'hist/hh/2026-{m:02d}.json': json.dumps({'meta': {'source': 'metered' if m <= 9 else 'dispatch'}}).encode()
              for m in range(1, 12)})
_mons = {f'2026-{m:02d}' for m in range(1, 12)}
check(history.metered_months(_st, {}, _mons) == {f'2026-{m:02d}' for m in range(6, 10)},
      'history: metered months seeded from the newest hh files')
check(history.metered_months(_st, {'metered': ['2026-10']}, _mons) == {'2026-10'},
      "history: metered months kept from the job's own record once it has one")

# ---------- part-published dispatch days (history.day_counts, history.pick_days) ----------
_pidx = pd.date_range('2026-12-09 11:00', periods=48, freq='30min', tz='UTC')   # 10 Dec NZDT, 00:00 to 23:30
_pday = lambda n: pd.DataFrame({'n': n}, index=_pidx)   # noqa: E731
_p10 = _date(2026, 12, 10)
check(history.day_counts(_pday(6)) == {_p10: 288}, 'refetch: a day\'s 5-minute intervals counted by NZ date')
_pf, _pn = history.pick_days({_p10: 140}, [(_p10, _pday(6))])
check(len(_pf) == 1 and len(_pn) == 1, 'refetch: a part-published day is replaced by a fuller file')
_pf, _ = history.pick_days({_p10: 288}, [(_p10, _pday(5))])
check(_pf == [], 'refetch: a fuller stored day is kept')
_pf, _pn = history.pick_days({}, [(_p10, _pday(3))])
check(len(_pf) == 1 and _pn == [], 'refetch: a day not stored yet is stored (not reported as replaced)')
_pf, _ = history.pick_days({_p10: 140}, [(_p10, None)])
check(_pf == [], 'refetch: a file that is not published yet changes nothing')
print(f'\n{len(failures)} failed' if failures else '\nall passed')
sys.exit(1 if failures else 0)
