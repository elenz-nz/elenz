"""Geothermal emission factors before 2010 (GEO_SCALE in site/src/lib/tracker/emissions.js), and a check of every
year against the national figures.

The NZ Geothermal Association's station figures start in 2010 (McLean et al. 2024, NZGW, Table 3). Before that, each
station keeps its earliest figure and the whole fleet is scaled each year so the history's geothermal intensity
(generation-weighted over the metered history's geothermal plants) equals the national one:

  national intensity (g/kWh) = inventory geothermal emissions (kt CO2e, category 1.B.2.d, fugitive)
                               / MBIE geothermal generation (GWh) x 1000
  scale(year) = national intensity / history intensity with the stations' earliest figures

Inputs (download them by hand; MBIE's site refuses scripted requests from some networks):
  - the site's plant history: https://elenz.co.nz/data/history/plants.json
  - MBIE, energy sector greenhouse gas emissions, annual data table (sheet 'CO2-e', row 'Geothermal' under
    'Fugitive Emissions'; the inventory's 1.B.2.d series, 289.9 kt in 1990 and 478.4 kt in 2024 as in the
    inventory's Volume 1): https://www.mbie.govt.nz/assets/Data-Files/Energy/annual-emissions-data-table-2026.xlsx
  - MBIE, electricity data tables (sheet '2 - Annual GWh', row 'Geothermal'):
    https://www.mbie.govt.nz/assets/Data-Files/Energy/nz-energy-quarterly-and-energy-in-nz/electricity-quarterly-webtable-june-2026.xlsx

  python3 analysis/geothermal_history.py plants.json annual-emissions-data-table-2026.xlsx electricity-quarterly-webtable-june-2026.xlsx

Prints the scale for each year before 2010 (to paste into GEO_SCALE), then every year's history intensity with the
site's factors against the national one. The factors come from emissions.js itself (run through node), so rerun
after changing them.
"""
import json, os, subprocess, sys
import openpyxl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEO = ['Wairakei', 'Te Mihi', 'Poihipi', 'Ōhaaki', 'Te Huka', 'Te Huka 3', 'Tauhara', 'Rotokawa', 'Ngā Awa Pūrua',
       'Mokai', 'Ngā Tamariki', 'Kawerau', 'Kawerau (Te Ahi O Maui)', 'Kawerau (TOPP2)', 'Kawerau (Onepu)',
       'Kawerau TG1/TG2', 'Ngāwhā']   # the metered history's geothermal plants (metered_plants.csv, fuel geo)
FIRST, LAST = 1997, 2024


def row(path, sheet, label, after=None):
    """{year: value} for the first row labelled `label` (below a row labelled `after`, if given)."""
    ws = openpyxl.load_workbook(path, data_only=True)[sheet]   # read_only misses the CO2-e sheet's rows
    rows = [r for r in ws.iter_rows(values_only=True) if r and any(c is not None for c in r)]
    years = next(r for r in rows if any(isinstance(c, int) and c == 1990 for c in r))
    seen = after is None
    for r in rows:
        name = str(r[0] or '').strip()
        seen = seen or name == after
        if seen and name == label:
            return {int(y): float(v) for y, v in zip(years[1:], r[1:]) if isinstance(y, (int, float)) and v is not None}
    raise SystemExit(f'{label} not found in {path}')


def site_factors():
    """{plant: {year: (factor g/kWh by NZ month, as a 12-list), scale}} from emissions.js, via node."""
    js = f"""
import {{ geoEf, geoScale }} from '{ROOT}/site/src/lib/tracker/emissions.js';
const out = {{}};
for (const p of {json.dumps(GEO, ensure_ascii=False)}) {{
  out[p] = {{}};
  for (let y = {FIRST}; y <= {LAST}; y++)
    out[p][y] = Array.from({{ length: 12 }}, (_, m) => geoEf(p, Date.UTC(y, m, 15) - 13 * 3600e3) * 1000);
}}
const scale = {{}};
for (let y = {FIRST}; y <= {LAST}; y++) scale[y] = geoScale(y);
console.log(JSON.stringify({{ out, scale }}));
"""
    r = subprocess.run(['node', '--input-type=module', '-e', js], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def main(plants_path, ghg_path, elec_path):
    inv = row(ghg_path, 'CO2-e', 'Geothermal', after='Fugitive Emissions')
    gwh = row(elec_path, '2 - Annual GWh', 'Geothermal')
    P = json.load(open(plants_path))
    months = P['months']
    f = site_factors()
    print('year  inventory kt  MBIE GWh  national g/kWh  history GWh  history g/kWh  unscaled  scale')
    for y in range(FIRST, LAST + 1):
        mwh = em = em0 = 0.0
        for p in GEO:
            if p not in P['plants']:
                continue
            q = P['plants'][p]
            for k, v in enumerate(q['g']):
                ym = months[q['i'] + k]
                if int(ym[:4]) != y or not v or v < 0:
                    continue
                ef = f['out'][p][str(y)][int(ym[5:7]) - 1]
                mwh += v; em += v * ef; em0 += v * ef / f['scale'][str(y)]
        nat = inv[y] / gwh[y] * 1000
        print(f'{y}  {inv[y]:12.1f}  {gwh[y]:8.0f}  {nat:14.1f}  {mwh / 1000:11.0f}  {em / mwh:13.1f}'
              f'  {em0 / mwh:8.1f}  {nat / (em0 / mwh):5.2f}' if mwh else f'{y}  no history')


if __name__ == '__main__':
    main(*sys.argv[1:4])
