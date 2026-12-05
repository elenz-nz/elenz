<script module lang="ts">
	export const meta = {
		title: 'Spring 2026: cleanest on record, split on price',
		dek: 'The grid was 98.1% renewable from September to November, the most of any spring in our records. With southern lakes full, northern ones low and the HVDC at its limit, North Island wholesale prices averaged twice the South’s.',
		description: "Spring 2026 in New Zealand's electricity: the most renewable spring on record, and the widest North–South price gap of any spring since 1997.",
		date: '2026-12-03',
		kind: 'Quarterly review',
		image: '/articles/spring-2026.png',
		imageLight: '/articles/spring-2026-light.png',
	} as const;
</script>

<script lang="ts">
	// Figures from analysis/spring_2026.py, which also writes the chart data in ../data/spring-2026.json.
	// Provisional: November 2026 is dispatch data until its metered data lands (mid-January 2027); rerun then.
	import Record from '#lib/articles/Record.svelte';
	import Figure from '#lib/articles/Figure.svelte';
	import Note from '#lib/articles/Note.svelte';
	import InfoTip from '#lib/site/InfoTip.svelte';
	import Stats from '#lib/articles/Stats.svelte';
	import Columns from '#lib/articles/charts/Columns.svelte';
	import Lines from '#lib/articles/charts/Lines.svelte';
	import HeatGrid from '#lib/articles/charts/HeatGrid.svelte';
	import HBars from '#lib/articles/charts/HBars.svelte';
	import OfferStack from '#lib/articles/charts/OfferStack.svelte';
	import Legend from '#lib/articles/charts/Legend.svelte';
	import { num } from '#lib/articles/charts/util.js';
	import D from '#lib/articles/data/spring-2026.json';
	import ReviewCover from '#lib/articles/ReviewCover.svelte';
	import cover from '#lib/articles/covers/spring-2026.json';

	const years = D.years.map(String);
	const yearTicks = [2000, 2005, 2010, 2015, 2020, 2025];
	const hi = (ys: number[], picks: { [y: number]: string }, rest = '--f-hvdc') => ys.map((y) => picks[y] ?? rest);
	const every5 = D.years.map((y) => (y % 5 === 0 ? String(y) : null));

	// daily prices through the season, x = day number from 1 September
	const DAY = new Intl.DateTimeFormat('en-NZ', { day: 'numeric', month: 'short', timeZone: 'Pacific/Auckland' });
	const dayX = D.daily.t.map((_, i) => i);
	const dayLabel = (i: number) => DAY.format(new Date(D.daily.t[Math.round(i)] ?? D.daily.t[0]));
	const monthStarts = D.daily.t.map((t, i) => (new Date(t).toLocaleDateString('en-NZ', { day: 'numeric', timeZone: 'Pacific/Auckland' }) === '1' ? i : -1)).filter((i) => i >= 0);

	// heat map rows: labels for the first of each month and the start of the planned HVDC outages
	const heatMarks = D.heat.days.flatMap((d, i) => d.endsWith('-01') ? [{ i, label: DAY.format(new Date(d + 'T12:00:00+13:00')) }]
		: d === '2026-10-12' ? [{ i, label: '12 Oct', line: true }] : []);
	const heatDay = (d: string) => new Intl.DateTimeFormat('en-NZ', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'Pacific/Auckland' }).format(new Date(d + 'T12:00:00+13:00'));
	const gapFmt = (v: number) => (v < 0 ? `−$${Math.abs(v)}` : `$${v}`) + '/MWh';
	const signed = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(0)}%`;

	// records tables: New Zealand-wide rows (the renewable share trading period record has its own callout)
	const PER: { [k: string]: string } = { tp: 'Trading period', day: 'Day', week: 'Week', month: 'Month' };
	const strip = (l: string) => l.replace(/, New Zealand$/, '');
	type RecRow = { per: string; k: string; label: string; value: string; when: string; prev: string; by?: number };
	// grouped by period, each row linking to its page on Records (?period= for days, weeks and months)
	const byPeriod = (rows: RecRow[]) => ['tp', 'day', 'week', 'month']
		.map((p) => ({ p, rows: rows.filter((r) => r.per === p).map((r) => ({ ...r, label: strip(r.label), href: `/records/${r.k}${p === 'tp' ? '' : `?period=${p}`}` })) }))
		.filter((g) => g.rows.length);
	const recFinal = byPeriod(D.rec_final.filter((r) => r.r === 'NZ' && !(r.per === 'tp' && r.k === 'ren_max')));
	const recProv = byPeriod(D.rec_prov.filter((r) => r.r === 'NZ'));

	// what filled the North Island's gap: change on spring 2025 by source
	const NI_TOK: { [k: string]: string } = { 'HVDC import': '--f-hvdc', Geothermal: '--f-geo', 'Grid solar': '--f-solar',
		Batteries: '--f-batt', Cogeneration: '--f-bio', Wind: '--f-wind', 'Gas and coal': '--f-gas', Hydro: '--f-hydro' };
	const niRows = D.ni_bridge.map((r) => ({ label: r.name, value: r.gwh, tok: NI_TOK[r.name] ?? '--muted' }));
	const gwhSigned = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${num(Math.abs(v))} GWh`;

	// the offer stacks at the widest gap of the season
	const STACK_FUELS = [
		{ k: 'geo', name: 'Geothermal', tok: '--f-geo' }, { k: 'hydro', name: 'Hydro', tok: '--f-hydro' },
		{ k: 'wind', name: 'Wind', tok: '--f-wind' }, { k: 'solar', name: 'Solar', tok: '--f-solar' },
		{ k: 'batt', name: 'Battery', tok: '--f-batt' }, { k: 'bio', name: 'Bioenergy', tok: '--f-bio' },
		{ k: 'waste', name: 'Waste heat', tok: '--f-waste' }, { k: 'gas', name: 'Gas', tok: '--f-gas' },
		{ k: 'coal', name: 'Coal/gas, Rankine', tok: '--f-coal' }, { k: 'diesel', name: 'Diesel', tok: '--f-diesel' },
	];
	const stackKey = STACK_FUELS.filter((f) => (['NI', 'SI'] as const).some((i) => D.stacks[i].blocks.some((b) => b[0] === f.k)))
		.map((f) => ({ name: f.name, tok: f.tok }));
	// a little room past the last 500 MW tick, so its label isn't clipped
	const stackMax = Math.ceil(Math.max(...(['NI', 'SI'] as const).map((i) => D.stacks[i].blocks.reduce((a, b) => a + (b[2] as number), 0))) / 500) * 500 + 150;

	const MON = new Intl.DateTimeFormat('en-NZ', { month: 'long', timeZone: 'UTC' });
	const monthName = (m: string) => MON.format(new Date(m + '-01T00:00:00Z'));

	const SMON = new Intl.DateTimeFormat('en-NZ', { month: 'short', year: 'numeric', timeZone: 'UTC' });
	const solarCats = D.solar_months.map((s) => SMON.format(new Date(s.m + '-01T00:00:00Z')));
	const solarX = D.solar_months.map((s) => (s.m.endsWith('-01') ? s.m.slice(0, 4) : s.m.endsWith('-07') ? 'Jul' : null));
	const solarTops = D.solar_months.map((s) => (s.m === '2026-11' || s.m === '2025-11' ? s.gwh.toFixed(1) : null));
</script>

<ReviewCover data={cover} season="Spring" year={2026} range="1 September – 30 November 2026" />

<p class="provisional"><strong>Provisional:</strong> we'll update this in mid&#8209;January, once November's metered data is in.
	<InfoTip label="About the provisional figures">September and October use the Electricity Authority's metered data. November uses dispatch data, the figures the market runs on in real time, with final prices. Generation, hydro and HVDC figures for November may move a little when the metered data arrives; prices won't.</InfoTip></p>

<p>This review covers spring 2026, from 1 September to 30 November, and compares it with every spring since our records began in 1997. Figures are averaged over trading periods, the half-hours the wholesale market is settled in.</p>

<Stats items={[
	{ label: 'Renewable share', value: '98.1%', note: 'of grid generation, the most of any spring', tok: '--g-ren' },
	{ label: 'Haywards price', value: '$47', unit: '/MWh', note: 'average, North Island reference node', tok: '--p-ni' },
	{ label: 'Benmore price', value: '$22', unit: '/MWh', note: 'average, South Island reference node', tok: '--p-si' },
	{ label: 'Grid solar', value: '302', unit: 'GWh', note: 'three times last spring', tok: '--f-solar' },
]} />

<h2>Two islands, two prices</h2>
<p>Wholesale power at Haywards, near Wellington, averaged <strong>$47.41/MWh</strong> this spring. At Benmore, in the Waitaki valley, it averaged <strong>$22.22/MWh</strong>. North Island power cost 2.1 times as much, the widest ratio of any spring in our records. The next widest was spring 2012, at 2.0.</p>

<p>The gap grew through the season. In September and October Benmore held at about $23/MWh while Haywards climbed. In November Haywards averaged $59.26/MWh, 2.9 times Benmore's $20.43, the widest monthly gap since November 2012.</p>

<Figure caption="Daily average wholesale price, Haywards and Benmore" note="1 September to 30 November 2026." source="EA final energy prices (EMI), averaged over each day's trading periods">
	<Lines xs={dayX} xzero xticks={monthStarts} xfmt={dayLabel} titleFmt={dayLabel} unit="$/MWh" height={260}
		series={[{ name: 'Haywards (North Island)', tok: '--p-ni', values: D.daily.HAY }, { name: 'Benmore (South Island)', tok: '--p-si', values: D.daily.BEN }]}
		fmt={(v) => `$${v.toFixed(0)}/MWh`} ytick={(v) => `$${num(v)}`}
		legend={[{ name: 'Haywards (North Island)', tok: '--p-ni', kind: 'line' }, { name: 'Benmore (South Island)', tok: '--p-si', kind: 'line' }]} />
</Figure>

<Figure caption="Spring 2026 month by month" note="Separated: Haywards more than 30% and more than $5 above Benmore." source="EA final energy prices; a trading period counts as separated when Haywards is more than 30% and more than $5 above Benmore">
	<table>
		<thead><tr><th>Month</th><th class="n">Haywards</th><th class="n">Benmore</th><th class="n">Trading periods separated</th></tr></thead>
		<tbody>
			{#each D.months as m}
				<tr><td>{monthName(m.m)}</td><td class="n">${m.HAY.toFixed(2)}/MWh</td><td class="n">${m.BEN.toFixed(2)}/MWh</td><td class="n">{m.sep}%</td></tr>
			{/each}
		</tbody>
	</table>
</Figure>

<p>We count a trading period as separated when Haywards is more than 30% and more than $5 above Benmore. The islands were separated in <strong>46%</strong> of this spring's trading periods, against 1% last spring. Only spring 2012 had more (50%), when the HVDC link between the islands was running on a single pole at a little over half of today's capacity: its oldest pole had been retired that August, and its replacement entered service in May 2013.</p>

<Figure caption="Trading periods with the islands' prices separated, each spring" note="Spring 2012 and spring 2026 picked out." source="EA final energy prices; separated: Haywards more than 30% and more than $5 above Benmore">
	<Columns cats={years} xlabels={every5} series={[{ name: 'Separated', tok: '--f-hvdc', values: D.sep }]}
		colors={hi(D.years, { 2026: '--accent', 2012: '--f-gas' })} tops={D.years.map((y, i) => (y === 2026 || y === 2012 ? `${D.sep[i].toFixed(0)}%` : null))}
		unit="% of trading periods" height={230} fmt={(v) => `${v.toFixed(1)}%`} label="Spring" />
</Figure>

<p>Seen trading period by trading period, the split started in daytime and evening runs in late September, grew longer and wider after 12 October, and by late November often lasted all day.</p>

<Figure caption="How much dearer Haywards was than Benmore, every trading period" note="1 September (top) to 30 November 2026. The dashed line marks 12 October, when planned outages began reducing the HVDC's capacity." source="EA final energy prices (EMI); outages from the EA's weekly trading conduct reports" wide>
	<HeatGrid days={D.heat.days} values={D.heat.gap} bands={[5, 15, 30, 50, 75, 100, 150]} rowH={6} marks={heatMarks} dayFmt={heatDay}
		fmt={gapFmt} valueName="Haywards minus Benmore" bandLabel={(lo, hi) => (lo === null ? `$${hi} or less` : hi === null ? `over $${lo}` : `$${lo}–${hi}`)}
		label="Price gap between Haywards and Benmore by day and time of day, spring 2026: small in early September, appearing in daytime and evening runs from late September, and wider and longer from 12 October." />
</Figure>

<h2>Water in the south, not the north</h2>
<p>The split followed the water. South Island hydro stations generated <strong>5,096 GWh</strong> this spring, 19% above its average spring and the most in our records. North Island hydro gave <strong>1,277 GWh</strong>, 30% below its average and the least in our records. By 9 November South Island storage was 140% of its historical average and North Island storage 83%, according to Meridian's operating report for October.</p>

<Figure caption="Hydro generation by island, against each island's average spring" note="Averages for 1997–2025: North Island 1,817 GWh, South Island 4,291 GWh." source="EA metered generation (November 2026 from dispatch)">
	<Columns cats={years} xlabels={every5} dividers emph={D.years.length - 1}
		series={[{ name: 'North Island', tok: '--p-ni', values: D.hydro_anom.NI }, { name: 'South Island', tok: '--p-si', values: D.hydro_anom.SI }]}
		unit="% against average" height={260} fmt={(v) => signed(v)} label="Spring" />
</Figure>

<p>North Island wind didn't make up for it. It fell from 1,083 GWh last spring to 954 GWh, with Harapaki, Waipipi and Tararua all down, though Kaiwaikawe in Northland added 19 GWh.</p>

<p>So what filled the gap? Against last spring, North Island hydro, wind, gas and coal, and cogeneration made 1,043 GWh less between them, while the island's demand rose 58 GWh. The HVDC brought 839 GWh more north than last spring, a net 1,442 GWh in all, the most of any spring except 2002. The North Island's own geothermal, grid solar and batteries made up the rest.</p>

<Figure caption="What changed in the North Island's supply" note="Spring 2026 against spring 2025. HVDC import is the net transfer north; cogeneration is bioenergy and waste heat." source="EA metered generation and HVDC flows (November 2026 from dispatch, its HVDC estimated); HVDC import is the net transfer north; cogeneration is bioenergy and waste heat together">
	<HBars rows={niRows} fmt={gwhSigned} label="Source" valueLabel="Change on spring 2025" />
</Figure>

<h2>A link at its limit</h2>
<p>Two things held the link back. Through September and early October it was simply full: the EA's weekly trading conduct reports describe northward flow at or near its limit, at times with only 30 MW to spare. Then from 12 October, planned outages of transmission equipment near the Haywards and Benmore substations reduced its northward capacity in most weeks to the end of November. The EA put the price separation of 22–28 November down to those outages. Prices were separated in 40% of trading periods before 12 October and 51% from then on.</p>

<p>When the link is full, cheap South Island water can't get across, and the North Island price is set by what the North Island has left. The widest gap of the season, at 7:30 pm on Wednesday 4 November, shows how. In the South Island, hydro offered at $10/MWh or less covered all of the island's own demand plus about 840 MW sent north, 2,897 MW in all, and Benmore cleared at $10.04/MWh, with another 128 MW offered at that price left unused. In the North Island, 2,535 MW had to come from the island's own plant. The offer that met the last of it was Aratiatia's hydro at $280/MWh, and the Haywards price cleared at $252.53/MWh.</p>

<Figure caption="Every energy offer in each island, cheapest first" note="7:30 pm on Wednesday 4 November 2026, with the generation each island needed and its price." source="EA final offers (Wholesale/BidsAndOffers), capped at each unit's maximum output and, for wind and solar, its forecast potential; generation from dispatch data. Prices come from the market model, reserves included, so they don't always equal a single offer." wide>
	<div class="stacks">
	<Legend items={stackKey} />
	<OfferStack title="North Island" blocks={D.stacks.NI.blocks as [string, number, number][]} fuels={STACK_FUELS} load={D.stacks.NI.load} price={D.stacks.NI.price} priceName="Haywards" xmax={stackMax} ymax={400} />
	<OfferStack title="South Island" blocks={D.stacks.SI.blocks as [string, number, number][]} fuels={STACK_FUELS} load={D.stacks.SI.load} price={D.stacks.SI.price} priceName="Benmore" xmax={stackMax} ymax={400} />
	</div>
</Figure>

<h2>The most renewable spring in our records</h2>
<p>Renewables supplied <strong>98.1%</strong> of grid generation this spring, up from 96.0% last spring and 95.4% in 2022, the previous best springs. Of every season in our records, only last summer, December 2025 to February 2026, was more renewable, at 98.4%.</p>

<Figure caption="Renewable share of grid generation each spring" note="With fossil generation as a line." source="EA metered generation (November 2026 from dispatch); fossil: gas, Huntly's coal/gas Rankine units and diesel">
	<Columns cats={years} xlabels={every5} series={[{ name: 'Renewable share', tok: '--g-ren', values: D.ren }]}
		colors={hi(D.years, { 2026: '--accent' }, '--g-ren')} tops={D.years.map((y, i) => (y === 2026 ? `${D.ren[i]}%` : null))}
		line={{ name: 'Fossil generation', tok: '--f-gas', values: D.fossil, unit: 'GWh', fmt: (v) => `${num(v)} GWh`, front: true }}
		unit="%" legendUnits height={250} fmt={(v) => `${v.toFixed(1)}%`} label="Spring" />
</Figure>

<p>Fossil generation fell to <strong>199 GWh</strong>, half of last spring's 412 GWh and the least of any spring in our records. Huntly's Rankine units made 36 GWh of it. On 30 of the 91 days, gas, coal and diesel together averaged under 50 MW.</p>

<p>Demand barely moved, at 9,976 GWh against 10,036 GWh last spring, so the growth went into replacing fossil fuel and North Island hydro:</p>

<ul>
	<li><strong>Geothermal</strong> rose 158 GWh to 2,293 GWh, 22% of generation and the most of any spring.</li>
	<li><strong>Grid solar</strong> tripled, from 99 GWh to 302 GWh. Tauhei (61 GWh) and Omeheu (16 GWh) in the North Island and Kōwhai Park (56 GWh) in the South Island weren't running last spring.</li>
	<li><strong>Wind</strong> held at 1,215 GWh, just ahead of last spring. Kaiwera Downs stage 2 in Southland added 153 GWh, more than doubling South Island wind to 261 GWh, while North Island farms gave less.</li>
	<li><strong>Batteries</strong> discharged 32 GWh, four times last spring's 8 GWh.</li>
</ul>

<Figure caption="Grid solar generation each month since January 2024" note="Solar farms only, not rooftops." source="EA metered generation (dispatched solar farms only, not rooftops; November 2026 from dispatch)">
	<Columns cats={solarCats} xlabels={solarX} series={[{ name: 'Grid solar', tok: '--f-solar', values: D.solar_months.map((s) => s.gwh) }]} tops={solarTops}
		unit="GWh" height={230} fmt={(v) => `${v.toFixed(1)} GWh`} label="Month" />
</Figure>

<h2>Records</h2>
<p>New Zealand's renewable share reached <strong>99.4%</strong> at 9:00 am on Saturday 5 September, a trading period record. Saturday 3 October was the most renewable day in our records, at 99.2%, the week from 28 September the most renewable week and September the most renewable month. These records count rooftop solar and other embedded generation, as our <a href="/records">Records</a> page does, so their shares differ a little from the grid-only figures above.</p>

<Record label="Renewable share, New Zealand" value="99.4" unit="%" when="9:00 am Saturday 5 September 2026" previous="99.3% at 3:30 am on 20 September 2024" fuel="--g-ren" />

<Figure caption="New Zealand records set in September and October" note="On final data." source="Elenz records, from EA metered generation; daily, weekly and monthly records as energy (the Records page shows them as average MW)">
	<table class="rec-table">
		<thead><tr><th>Record</th><th>Value</th><th>When</th><th>Previous record</th></tr></thead>
		{#each recFinal as g}
			<tbody>
				<tr class="rec-sub"><th colspan="4" scope="rowgroup">{PER[g.p]}</th></tr>
				{#each g.rows as r}
					<tr><td><a href={r.href}>{r.label}</a></td><td>{r.value}</td><td>{r.when}</td><td>{r.prev}</td></tr>
				{/each}
			</tbody>
		{/each}
	</table>
</Figure>

<p>November's dispatch data points to more solar records: grid solar's best day, week and month, and its best trading period in the South Island, 221 MW at 1:00 pm on Friday 27 November. We list only those at least 2% beyond the record, as closer ones may not survive the metered data. Records compare average power, so a 30-day month isn't measured against a 31-day one; the table shows each as energy, and its last column gives the margin on average power.</p>

<Figure caption="Provisional New Zealand records in November" note="From dispatch data, to be confirmed in mid-January. Values are energy; Beyond the record compares average power." source="Elenz records, from EA dispatch data; records as energy (the Records page shows them as average MW)">
	<table class="rec-table">
		<thead><tr><th>Record</th><th>Value</th><th>When</th><th>Previous record</th><th>Beyond the record</th></tr></thead>
		{#each recProv as g}
			<tbody>
				<tr class="rec-sub"><th colspan="5" scope="rowgroup">{PER[g.p]}</th></tr>
				{#each g.rows as r}
					<tr><td><a href={r.href}>{r.label}</a></td><td>{r.value}</td><td>{r.when}</td><td>{r.prev}</td><td>+{r.by?.toFixed(1)}%</td></tr>
				{/each}
			</tbody>
		{/each}
	</table>
</Figure>

<p>Island records are on <a href="/records">Records</a>.</p>

<Note title="How these figures are measured">
	<p>Generation is grid generation: dispatched and metered power stations, not rooftop solar. The renewable share counts geothermal, hydro, wind and solar against those plus gas, Huntly's coal/gas Rankine units and diesel, as in our Winter 2026 review. Prices are averages of the EA's final prices over every trading period, in dollars of the day. HVDC figures are metered flows for September and October and our estimate from the South Island's dispatch balance for November.</p>
</Note>

<h2>Sources</h2>
<ul>
	<li>Electricity Authority, <a href="https://www.emi.ea.govt.nz/Wholesale/Datasets">EMI wholesale datasets</a> (CC BY 4.0): metered and dispatched generation, final prices, HVDC flows</li>
	<li>Meridian Energy, <a href="https://www.nzx.com/announcements/483776">monthly operating report for October 2026</a> (NZX, 16 November 2026): hydro storage by island</li>
	<li>Electricity Authority, <a href="https://www.ea.govt.nz/data-and-insights/trading-conduct-reports/">weekly trading conduct reports</a>, 30 August to 28 November 2026: HVDC flow and capacity, and the planned outages from 12 October (<a href="https://www.ea.govt.nz/documents/11097/Trading_conduct_report_-_11_October_2026.pdf">11–17 October</a>, <a href="https://www.ea.govt.nz/documents/11295/Trading_conduct_report_-_22_November_2026.pdf">22–28 November</a>)</li>
	<li>Transpower and Wikipedia's <a href="https://en.wikipedia.org/wiki/HVDC_Inter-Island">HVDC Inter-Island</a> history: Pole 1 retired 1 August 2012, Pole 3 in service 29 May 2013</li>
</ul>

<style>
	.provisional { width: fit-content; max-width: 100%; padding: 0.4rem 0.75rem; font-size: 0.85em; border: 1px solid var(--line); border-radius: 4px; }
	.rec-table td, .rec-table th { text-align: left; }
	.rec-table .rec-sub th { padding-top: 0.9rem; font-size: 0.78rem; letter-spacing: 0.04em; text-transform: uppercase; color: var(--muted); border-bottom: 1px solid var(--grid); }
	.rec-table tbody:first-of-type .rec-sub th { padding-top: 0.4rem; }
	.rec-table td { font-family: inherit; }
	.rec-table td:nth-child(2), .rec-table td:nth-child(4), .rec-table td:nth-child(5) { white-space: nowrap; }
	.stacks { display: grid; gap: 22px; }
</style>
