"""Figures and chart data for the article "Spring 2026" (site/src/lib/articles/posts/spring-2026.svelte).

Spring is 1 September to 30 November. Spring 2026 is compared with every spring since our records began in 1997;
"spring 2025" etc. mean the same three months of that year. All figures are half-hourly (trading periods).

Provisional: September and October 2026 are the EA's metered data; November 2026 is dispatch data with final prices,
and its HVDC transfer is the history's island-balance estimate until metered flows arrive. Rerun this once November's
metered data is in the history (mid-January 2027) and update the article's figures and its `updated` date.

Inputs (downloaded into data/articles/hist/hh/ if missing): the site's half-hourly history
(https://elenz.co.nz/data/history/hh/YYYY-MM.json), and records.json for the records table.

Output: site/src/lib/articles/data/spring-2026.json, plus the figures quoted in the text, printed.

  python3 analysis/spring_2026.py
"""
import json, os, sys
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HH = os.path.join(ROOT, 'data', 'articles', 'hist', 'hh')
OUT = os.path.join(ROOT, 'site', 'src', 'lib', 'articles', 'data', 'spring-2026.json')
SITE = 'https://elenz.co.nz/data/history'
NZ = 'Pacific/Auckland'
YEARS = list(range(1997, 2027))
GEN = ['geo', 'coal', 'gas', 'diesel', 'hydro', 'wind', 'solar']   # grid generation, as in the Winter 2026 review
REN = ['geo', 'hydro', 'wind', 'solar']
FOSSIL = ['coal', 'gas', 'diesel']
SPRING = [9, 10, 11]


def fetch(url, path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with urlopen(Request(url, headers={'User-Agent': 'elenz-analysis'}), timeout=120) as r, open(path, 'wb') as f:
            f.write(r.read())


def months():
    out = [f'{y}-{m:02d}' for y in YEARS for m in SPRING]
    out += [f'{y}-{m:02d}' for y in (2024, 2025, 2026) for m in range(1, 13) if f'{y}-{m:02d}' <= '2026-11']
    return sorted(set(out))


def load():
    frames, plants, meta = [], {}, {}
    for m in months():
        p = os.path.join(HH, f'{m}.json')
        fetch(f'{SITE}/hh/{m}.json', p)
        d = json.load(open(p))
        meta[m] = d.get('meta', {})
        idx = pd.to_datetime(d['t0'] + np.arange(d['N']) * d['step'], unit='ms', utc=True).tz_convert(NZ)
        frames.append(pd.DataFrame({f'{i}_{k}': v for i in ('NI', 'SI') for k, v in d[i].items()
                                    if isinstance(v, list) and len(v) == d['N']}, index=idx))
        for q in d['plants']:
            plants.setdefault((q['name'], q['fuel'], q['isl']), []).append(pd.Series(q['s'], index=idx[:len(q['s'])]))
    df = pd.concat(frames).sort_index()
    df = df[~df.index.duplicated()]
    for k in GEN + ['batt', 'metered', 'roof']:
        df[f'NZ_{k}'] = df[f'NI_{k}'].fillna(0) + df[f'SI_{k}'].fillna(0)
    P = {}
    for k, v in plants.items():
        s = pd.concat(v)
        P[k] = s[~s.index.duplicated()]
    return df, pd.DataFrame(P).reindex(df.index), meta


def spring(idx, y):
    return (idx.year == y) & idx.month.isin(SPRING)


def gwh(s):
    return float(s.sum()) / 2 / 1000


def main():
    df, P, meta = load()
    F = {'source_by_month': {m: meta[m].get('source') for m in ('2026-09', '2026-10', '2026-11')},
         'hvdc_metered_by_month': {m: meta[m].get('hvdc_metered') for m in ('2026-09', '2026-10', '2026-11')}}
    J = {'years': YEARS}

    # ---- every spring since 1997
    sep = (df.NI_price > 1.3 * df.SI_price) & (df.NI_price - df.SI_price > 5)   # separated, as in the Two islands notes
    rows = {}
    for y in YEARS:
        g = df[spring(df.index, y)]
        e = {k: gwh(g[f'NZ_{k}'].clip(lower=0)) for k in GEN}
        tot = sum(e.values())
        rows[y] = {
            'ren': round(100 * sum(e[k] for k in REN) / tot, 1),
            'fossil': round(sum(e[k] for k in FOSSIL)),
            'tot': round(tot),
            **{k: round(v) for k, v in e.items()},
            'NI_hydro': round(gwh(g.NI_hydro)), 'SI_hydro': round(gwh(g.SI_hydro)),
            'NI_wind': round(gwh(g.NI_wind)), 'SI_wind': round(gwh(g.SI_wind)),
            'HAY': round(float(g.NI_price.mean()), 2), 'BEN': round(float(g.SI_price.mean()), 2),
            'sep': round(100 * float(sep[g.index].mean()), 1),
            'hvdc': round(gwh(g.NI_hvdc)),
            'demand': round(gwh(g.NZ_metered)),
            'batt': round(gwh(g.NZ_batt.clip(lower=0)), 1),
            'roof': round(gwh(g.NZ_roof)),
        }
    J['ren'] = [rows[y]['ren'] for y in YEARS]
    J['fossil'] = [rows[y]['fossil'] for y in YEARS]
    J['hydro'] = {'NI': [rows[y]['NI_hydro'] for y in YEARS], 'SI': [rows[y]['SI_hydro'] for y in YEARS]}
    J['sep'] = [rows[y]['sep'] for y in YEARS]
    J['price'] = {'HAY': [rows[y]['HAY'] for y in YEARS], 'BEN': [rows[y]['BEN'] for y in YEARS]}
    F['springs'] = {y: rows[y] for y in (2012, 2021, 2022, 2023, 2024, 2025, 2026)}

    r26, r25 = rows[2026], rows[2025]
    ranks = lambda key, rev=True: [y for y in sorted(YEARS, key=lambda y: rows[y][key], reverse=rev)][:4]
    F['ren_rank'] = [(y, rows[y]['ren']) for y in ranks('ren')]
    F['fossil_lowest'] = [(y, rows[y]['fossil']) for y in ranks('fossil', False)]
    F['SI_hydro_rank'] = [(y, rows[y]['SI_hydro']) for y in ranks('SI_hydro')]
    F['NI_hydro_lowest'] = [(y, rows[y]['NI_hydro']) for y in ranks('NI_hydro', False)]
    F['sep_rank'] = [(y, rows[y]['sep']) for y in ranks('sep')]
    F['ratio_rank'] = sorted(((round(rows[y]['HAY'] / rows[y]['BEN'], 2), y) for y in YEARS), reverse=True)[:4]
    F['hvdc_rank'] = [(y, rows[y]['hvdc']) for y in ranks('hvdc')]
    F['BEN_lowest_since'] = max(y for y in YEARS if y < 2026 and rows[y]['BEN'] <= r26['BEN'])
    for k in ('geo', 'wind', 'solar'):
        F[f'{k}_rank'] = [(y, rows[y][k]) for y in ranks(k)]
    F['coal_rankine_2026'] = r26['coal']
    # every season since 1997 (summer = December to February, named by its January), from the site's daily history
    p = os.path.join(ROOT, 'data', 'articles', 'day.json')
    fetch(f'{SITE}/day.json', p)
    dd = json.load(open(p))
    di = pd.to_datetime(dd['t'], unit='ms', utc=True).tz_convert(NZ)
    de = pd.DataFrame({k: (np.nan_to_num(np.array(dd['NI'][k], float)) + np.nan_to_num(np.array(dd['SI'][k], float))).clip(0)
                       * np.array(dd['h']) / 1000 for k in GEN}, index=di)[:'2026-11-30']
    name = {12: 'summer', 1: 'summer', 2: 'summer', 3: 'autumn', 4: 'autumn', 5: 'autumn',
            6: 'winter', 7: 'winter', 8: 'winter', 9: 'spring', 10: 'spring', 11: 'spring'}
    key = [f"{name[t.month]} {t.year + 1 if t.month == 12 else t.year}" for t in de.index]
    gs = de.groupby(key)
    gs_sum = gs.sum()[gs.size() >= 89]   # whole seasons only
    share = (100 * gs_sum[REN].sum(axis=1) / gs_sum[GEN].sum(axis=1)).sort_values(ascending=False)
    F['seasons_ren_rank'] = [(k, round(float(v), 1)) for k, v in share.head(4).items()]

    # ---- the three months of spring 2026
    th = df.NZ_coal + df.NZ_gas + df.NZ_diesel
    s26 = df[spring(df.index, 2026)]
    # separation before and after the planned outages that reduced HVDC capacity from 12 October (EA trading conduct
    # reports, 11-17 October to 22-28 November)
    F['sep_before_12oct'] = round(100 * float(sep['2026-09-01':'2026-10-11'].mean()))
    F['sep_from_12oct'] = round(100 * float(sep['2026-10-12':'2026-11-30'].mean()))
    F['days_fossil_under_50'] = int((th[s26.index].resample('D').mean() < 50).sum())
    mon = []
    for m in ('2026-09', '2026-10', '2026-11'):
        g = df.loc[m]
        mon.append({'m': m, 'HAY': round(float(g.NI_price.mean()), 2), 'BEN': round(float(g.SI_price.mean()), 2),
                    'sep': round(100 * float(sep[g.index].mean())), 'hvdc': round(gwh(g.NI_hvdc))})
    J['months'] = mon
    F['months'] = mon
    mp = df[['NI_price', 'SI_price']].resample('MS').mean()
    mp['ratio'] = mp.NI_price / mp.SI_price
    F['nov_ratio'] = round(float(mp.ratio['2026-11'].iloc[0]), 2)
    F['month_ratio_rank'] = [(str(k.date())[:7], round(float(v), 2)) for k, v in mp.ratio.sort_values(ascending=False).head(5).items()]

    # every trading period of spring 2026: Haywards minus Benmore, by day (rows) and clock time (48 half-hours from
    # midnight; the two missing on 27 September, when daylight saving began, stay empty)
    gap = (s26.NI_price - s26.SI_price)
    days = sorted(set(gap.index.date))
    grid = {d: [None] * 48 for d in days}
    for t, v in gap.items():
        grid[t.date()][t.hour * 2 + t.minute // 30] = int(round(float(v)))
    J['heat'] = {'days': [str(d) for d in days], 'gap': [grid[d] for d in days]}
    F['heat_max_gap'] = (float(gap.max()), str(gap.idxmax()))

    # hydro by island each spring against that island's 1997-2025 spring average
    base = {i: float(np.mean([rows[y][f'{i}_hydro'] for y in YEARS if y < 2026])) for i in ('NI', 'SI')}
    J['hydro_anom'] = {i: [round(100 * (rows[y][f'{i}_hydro'] / base[i] - 1), 1) for y in YEARS] for i in ('NI', 'SI')}
    F['hydro_base'] = {i: round(v) for i, v in base.items()}
    F['hydro_anom_2026'] = {i: J['hydro_anom'][i][-1] for i in ('NI', 'SI')}
    F['hydro_anom_extremes'] = {'SI_max': max(zip(J['hydro_anom']['SI'], YEARS)), 'NI_min': min(zip(J['hydro_anom']['NI'], YEARS))}

    # ---- what filled the North Island's gap: spring 2026 against spring 2025, North Island generation by source and
    # the HVDC's net transfer north (GWh). Bioenergy and waste heat are one group (cogeneration): some plants moved
    # between the two in the history, and Glenbrook's waste heat fell when its arc furnace replaced two kilns.
    def ni(y):
        g = df[spring(df.index, y)]
        e = {k: gwh(g[f'NI_{k}'].clip(lower=0)) for k in GEN + ['bio', 'waste', 'batt']}
        return {'Hydro': e['hydro'], 'Wind': e['wind'], 'Gas and coal': e['gas'] + e['coal'] + e['diesel'],
                'Cogeneration': e['bio'] + e['waste'], 'Geothermal': e['geo'], 'Grid solar': e['solar'], 'Batteries': e['batt'],
                'HVDC import': gwh(g.NI_hvdc)}, gwh(g.NI_metered)
    a, da = ni(2025)
    b, db = ni(2026)
    J['ni_bridge'] = sorted(({'name': k, 'gwh': round(b[k] - a[k])} for k in a), key=lambda r: -r['gwh'])
    F['ni_bridge'] = {r['name']: r['gwh'] for r in J['ni_bridge']}
    F['ni_lost'] = round(sum(min(0, b[k] - a[k]) for k in a))
    F['ni_gained'] = round(sum(max(0, b[k] - a[k]) for k in a))
    F['ni_demand'] = (round(da), round(db), round(db - da))
    F['ni_supply_2025_2026'] = ({k: round(v) for k, v in a.items()}, {k: round(v) for k, v in b.items()})

    # ---- the offer stacks behind the widest gap of the season: each island's energy offers in that trading period
    # (final offers, capped by each unit's maximum output and, for wind and solar, its forecast potential, as in
    # wholesale_prices.py), with the generation each island needed and its reference price
    sys.path.insert(0, os.path.join(ROOT, 'analysis'))
    from wholesale_prices import offer_stack   # noqa: E402
    from common import island_of   # noqa: E402
    from metered import islands   # noqa: E402
    tmax = gap.idxmax()
    day = str(tmax.date())
    tp = int((tmax - pd.Timestamp(day, tz=NZ)).total_seconds() // 1800) + 1
    st = offer_stack(day, tp)
    isl_tab = islands()
    st['isl'] = [island_of(p, isl_tab) for p in st.PointOfConnection]
    row = df.loc[tmax]
    J['stacks'] = {'label': tmax.strftime('%-I:%M %p, %A %-d %B').replace('PM', 'pm').replace('AM', 'am'), 'tp': tp}
    for i in ('NI', 'SI'):
        d = st[st.isl == i].copy()
        need = float(sum(max(0.0, row[f'{i}_{k}']) for k in GEN + ['bio', 'waste', 'batt']))
        d['cum'] = d.mw.cumsum()
        at = d.iloc[min(np.searchsorted(d.cum.values, need), len(d) - 1)]
        d['pr'] = d.DollarsPerMegawattHour.round(2)
        blocks = []
        for r in d.itertuples():
            if blocks and blocks[-1][0] == r.fuel and blocks[-1][1] == r.pr:
                blocks[-1][2] += r.mw
            else:
                blocks.append([r.fuel, float(r.pr), float(r.mw)])
        price = float(row[f'{i}_price'])
        J['stacks'][i] = {'load': round(need), 'price': round(price, 2), 'blocks': [[x[0], x[1], round(x[2], 1)] for x in blocks]}
        cheap = d[d.DollarsPerMegawattHour <= price]
        F[f'stack_{i}'] = {'when': str(tmax), 'tp': tp, 'generation': round(need), 'price': round(price, 2),
                           'offer_at_generation': (round(float(at.DollarsPerMegawattHour), 2), at.plant, at.fuel),
                           'offered': round(float(d.mw.sum())), 'offered_at_or_below_price': round(float(cheap.mw.sum())),
                           'offered_under_10': round(float(d[d.DollarsPerMegawattHour < 10].mw.sum())),
                           'unused_under_price': round(float(cheap.mw.sum()) - need),
                           'by_fuel_under_10': d[d.DollarsPerMegawattHour < 10].groupby('fuel').mw.sum().round(0).to_dict()}
    F['stack_hvdc'] = round(float(row['NI_hvdc']))

    # daily average prices through spring 2026
    d = s26[['NI_price', 'SI_price']].resample('D').mean()
    J['daily'] = {'t': [int(t.timestamp() * 1000) for t in d.index], 'HAY': [round(float(v), 1) for v in d.NI_price],
                  'BEN': [round(float(v), 1) for v in d.SI_price]}

    # ---- grid solar each month since Jan 2024, and the farms behind spring's growth
    sol = df.NZ_solar['2024-01':'2026-11']
    ms = sol.resample('MS').sum() / 2 / 1000
    J['solar_months'] = [{'m': k.strftime('%Y-%m'), 'gwh': round(float(v), 1)} for k, v in ms.items()]
    ch = []
    for (name, fuel, isl) in P.columns:
        if fuel in ('wind', 'solar'):
            x = P[(name, fuel, isl)]
            a, b = gwh(x[spring(x.index, 2026)]), gwh(x[spring(x.index, 2025)])
            if abs(a - b) > 15:
                ch.append((round(a - b), name, fuel, isl, round(b), round(a)))
    F['wind_solar_changes'] = sorted(ch, reverse=True)
    dsp = s26.NZ_solar
    F['solar_max_spring'] = (int(dsp.max()), str(dsp.idxmax()))

    # ---- records set in spring 2026 (records.json): official ones on final data (generation to 31 October), and
    # November's provisional ones from dispatch data. A provisional record is listed only when records.json marks it
    # beyond the record by more than its dispatch margin ('prov', not 'near') and it beats the record by 2% or more
    # (closer ones may not survive the metered data). The 2% is on average MW, as records are kept, so months of different
    # lengths compare fairly; the table prints energy, so it also shows this margin ('by') for readers to check.
    p = os.path.join(ROOT, 'data', 'articles', 'records.json')
    fetch(f'{SITE}/records.json', p)
    rec = json.load(open(p))
    F['records_final_to'] = {k: str(pd.Timestamp(v, unit='ms', tz='UTC').tz_convert(NZ)) for k, v in rec['final_to'].items()}
    t0 = pd.Timestamp('2026-09-01', tz=NZ).timestamp() * 1000
    t1 = pd.Timestamp('2026-12-01', tz=NZ).timestamp() * 1000
    LAB = {'ren_max': 'Renewable share', 'fossil_min': 'Least fossil fuel', 'wind_max': 'Wind', 'solar_max': 'Grid solar',
           'roof_max': 'Embedded solar (estimated)', 'ren_month_max': 'Renewable share'}
    ISL = {'NZ': 'New Zealand', 'NI': 'North Island', 'SI': 'South Island'}
    ORDER = ['ren_max', 'fossil_min', 'wind_max', 'solar_max', 'roof_max']
    HOURS = lambda per, t: {'day': 24, 'week': 168}.get(per) or pd.Timestamp(t, unit='ms', tz='UTC').tz_convert(NZ).days_in_month * 24

    def when(per, t):
        x = pd.Timestamp(t, unit='ms', tz='UTC').tz_convert(NZ)
        if per == 'tp':
            return x.strftime('%-I:%M %p, %a %-d %b').replace('AM', 'am').replace('PM', 'pm')
        return {'day': x.strftime('%a %-d %b'), 'week': 'from ' + x.strftime('%a %-d %b'), 'month': x.strftime('%B')}[per]

    def value(k, per, v, t):
        if k.startswith('ren'):
            return f'{v:.1f}%'
        if per == 'tp':
            return f'{v:,.0f}\u00a0MW'
        return f'{v * HOURS(per, t) / 1000:,.1f}\u00a0GWh'   # the record's average MW as the period's energy

    def prev(k, per, x):
        return value(k, per, x['prev'][1], x['prev'][0]) if x.get('prev') else ''

    groups = [('tp', rec['records'])] + [(per, rec['periods'][per]) for per in ('day', 'week', 'month')]
    final, prov = [], []
    for per, R in groups:
        for k in ORDER:
            for r in ('NZ', 'NI', 'SI'):
                x = R.get(k, {}).get(r)
                if not isinstance(x, dict):
                    continue
                if t0 <= x['t'] < t1:
                    final.append({'per': per, 'k': k, 'r': r, 'label': f'{LAB[k]}, {ISL[r]}', 'value': value(k, per, x['v'], x['t']),
                                  'when': when(per, x['t']), 'prev': prev(k, per, x), 'v': x['v']})
                pv = x.get('prov')
                if pv and t0 <= pv['t'] < t1:
                    better = (pv['v'] - x['v']) if not k.startswith('fossil') else (x['v'] - pv['v'])
                    if better / abs(x['v']) >= 0.02:
                        prov.append({'per': per, 'k': k, 'r': r, 'label': f'{LAB[k]}, {ISL[r]}', 'value': value(k, per, pv['v'], pv['t']),
                                     'when': when(per, pv['t']), 'prev': value(k, per, x['v'], x['t']), 'v': pv['v'],
                                     'by': round(100 * better / abs(x['v']), 1)})
    J['rec_final'], J['rec_prov'] = final, prov
    F['rec_final'] = [(f['per'], f['label'], f['value'], f['when'], f['prev']) for f in final]
    F['rec_prov'] = [(f['per'], f['label'], f['value'], f['when'], 'record ' + f['prev'], f"+{f['by']}%") for f in prov]
    F['rec_near_or_close'] = [(per, k, r, x[tag]['v'], x['v']) for per, R in groups for k, rr in R.items() for r, x in rr.items()
                              if isinstance(x, dict) for tag in ('prov', 'near') if tag in x and t0 <= x[tag]['t'] < t1
                              and not any(q['per'] == per and q['k'] == k and q['r'] == r for q in prov)]

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(J, open(OUT, 'w'), ensure_ascii=False, separators=(',', ':'))
    print(json.dumps(F, indent=1, ensure_ascii=False, default=str))


if __name__ == '__main__':
    main()
