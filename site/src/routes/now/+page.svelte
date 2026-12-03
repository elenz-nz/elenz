<script lang="ts">
	import InfoTip from '#lib/site/InfoTip.svelte';
	import Preview from '#lib/site/Preview.svelte';
	import { startHeartbeat } from '#lib/site/heartbeat.js';
	import { onMount } from 'svelte';
	import { nextDue, CHECK_EVERY } from '#lib/site/poll.js';
	import Masthead from '#lib/site/Masthead.svelte';
	import KeepAwake from '#lib/now/KeepAwake.svelte';
	import StatusPill from '#lib/site/StatusPill.svelte';
	import SiteFooter from '#lib/site/SiteFooter.svelte';
	import { summarise, ring } from '#lib/home/now.js';
	import { explainNow } from '#lib/now/explain.js';
	import PriceExplainer from '#lib/now/PriceExplainer.svelte';
	import PriceButton from '#lib/now/PriceButton.svelte';
	import RecordLine from '#lib/records/RecordLine.svelte';
	import Generators from '#lib/now/Generators.svelte';
	import { loadRecords, freshLive } from '#lib/records/records.js';
	import PLANT_META from '#lib/tracker/plants.json';
	import { VIEW, NI as NI_PATH, SI as SI_PATH, PTS } from '#lib/home/nzmap.js';
	import { RING, RING_R, HV_PATH, HV_MID } from '#lib/home/maplayout.js';

	const DATA_URL = '/data/tracker.json';
	const LIVE_MINUTES = 15;

	type Fuel = { k: string; name: string; tok: string; hatch?: number; tag?: string; mw: number };
	// ren, co2, underlying, roof and roofU are null while there is no embedded solar estimate (no irradiance data)
	type Region = { fuels: Record<string, number>; gen: number; ren: number | null; co2: number | null; demand: number; underlying: number | null;
		price?: number; roof: number | null; roofU: number | null; tiwai?: number };
	type Now = { t: number; end: number; regions: { NZ: Region; NI: Region; SI: Region }; hvdc: { mid: number; ni: number; si: number }; mix: Fuel[] };

	let now = $state<Now | null>(null);
	// the price explainer (#lib/now/explain.js): null until tracker.json carries its `explain` block
	let ex = $state<ReturnType<typeof explainNow>>(null);
	let error = $state('');
	let clock = $state(Date.now());
	// records the live data has just beaten (#lib/records/records.js): provisional until the metered data confirms them
	let records: any = null;
	let lastD: any = null;
	let liveD = $state.raw<any>(null);   // the newest tracker.json, for the generator table
	let recNew = $state<ReturnType<typeof freshLive>>([]);
	// records the live data beat today (New Zealand's day): a record stays on /now only for the day it was set
	const nzDay = (t: number) => new Intl.DateTimeFormat('en-CA', { timeZone: 'Pacific/Auckland' }).format(t);
	const checkRecords = () => {
		try { recNew = records && lastD ? freshLive(records, lastD).filter((r: any) => nzDay(r.p.t) === nzDay(lastD.meta.end ?? Date.now())) : []; } catch { recNew = []; }
	};

	// the price explainer: opens by itself only at extremes; a viewer's choice holds until its state changes
	let peChoice = $state<boolean | null>(null);
	let peKey = '';
	$effect(() => {
		const k = ex ? `${ex.tier}|${ex.variant}` : '';
		if (k !== peKey) { peKey = k; peChoice = null; }
	});
	const peOpen = $derived(!!ex && (peChoice ?? ex.tier === 'open'));

	const PARTS = new Intl.DateTimeFormat('en-NZ', {
		timeZone: 'Pacific/Auckland', weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', hour12: true
	});
	const parts = (t: number) => Object.fromEntries(PARTS.formatToParts(new Date(t)).map((x) => [x.type, x.value]));
	const clockOnly = (t: number) => { const p = parts(t); return `${p.hour}:${p.minute} ${String(p.dayPeriod).toLowerCase()}`; };
	const when = (t: number) => { const p = parts(t); return `${p.hour}:${p.minute} ${String(p.dayPeriod).toLowerCase()} ${p.weekday} ${p.day} ${p.month}`; };
	const fmt = (v: number) => Math.round(v).toLocaleString('en-NZ');
	const money = (v: number) => (v < 0 ? '−$' : '$') + Math.abs(v).toLocaleString('en-NZ', { maximumFractionDigits: v >= 100 || v <= -100 ? 0 : 2, minimumFractionDigits: v >= 100 || v <= -100 ? 0 : 2 });

	let sim = $state('');
	const live = $derived(now !== null && (clock - now.end) / 60000 < LIVE_MINUTES);
	const nz = $derived(now?.regions.NZ);
	const hv = $derived(now ? now.hvdc.mid : 0);
	const hvDir = $derived(Math.abs(hv) < 1 ? '' : hv > 0 ? 'north' : 'south');

	// HVDC route and ring positions on the map (shared with the landing page's preview)
	const [bx, by] = PTS.ben, [hx, hy] = PTS.hay;
	// the map's viewBox is wider than New Zealand, leaving room for the island cards on the right; on phones the cards
	// sit below the map, so the viewBox is cropped to the land
	let narrow = $state(false);
	const W = $derived(narrow ? VIEW.w + 20 : 640);
	const pct = (x: number, y: number) => `left:${(x / W) * 100}%;top:${(y / VIEW.h) * 100}%`;
	const hvWidth = $derived(2 + Math.min(1, Math.abs(hv) / 1200) * 6);

	// each island's generation by fuel as a ring over the island, largest fuel first
	const RING_C = 2 * Math.PI * RING_R;
	const ringOf = (r: Region) => ring(now?.mix ?? [], r, RING_R);

	onMount(() => {
		const mq = matchMedia('(max-width: 640px)');
		const fit = () => (narrow = mq.matches);
		fit();
		mq.addEventListener('change', fit);
		let due = 0; // when to fetch again (#lib/site/poll)
		let stamp = 0;
		async function load() {
			const r = await fetch(DATA_URL, { cache: 'no-cache' });
			if (!r.ok) throw new Error(`The data file returned ${r.status}.`);
			const D = await r.json();
			due = nextDue(D.meta.end);
			if (D.meta.end === stamp) return;
			stamp = D.meta.end;
			// preview links only: a chosen price state for testing (#lib/now/simulate.js, NOW-08)
			const ask = new URLSearchParams(location.search).get('sim');
			if (ask && location.hostname !== 'elenz.co.nz') {
				const { simulate, SIMS } = await import('#lib/now/simulate.js');
				if (SIMS.includes(ask)) { simulate(D, ask); sim = ask; }
			}
			now = summarise(D) as Now;
			try { ex = explainNow(D, PLANT_META); } catch (e) { console.warn('price explainer left out:', e); ex = null; }   // never let it break the page
			lastD = D;
			liveD = D;
			checkRecords();
			error = '';
		}
		load().catch((e) => { console.warn('data load failed:', e); error = "Elenz can't reach its data right now. It will try again every minute."; });   // check() below retries every minute
		loadRecords().then((r) => { records = r; checkRecords(); });
		// tick every minute (clock and labels); fetch only once the next interval is due, while on screen
		const check = () => {
			clock = Date.now();
			if (document.visibilityState === 'visible' && Date.now() >= due) load().catch(() => {});
		};
		const poll = setInterval(check, CHECK_EVERY);
		document.addEventListener('visibilitychange', check);
		const stopBeat = startHeartbeat('now');
		return () => { clearInterval(poll); document.removeEventListener('visibilitychange', check); mq.removeEventListener('change', fit); stopBeat(); };
	});
</script>

<svelte:head>
	<!-- topic first, as people search for it (design decision, 3 Dec 2026) -->
	<title>New Zealand electricity now: live generation, demand and prices · ELENZ</title>
	<meta name="description" content="New Zealand's electricity right now: demand, prices, the generation mix, renewable share, emissions and the HVDC link, live." />
	<Preview title="New Zealand electricity now: live generation, demand and prices · ELENZ" description="New Zealand's electricity right now: demand, prices, the generation mix, renewable share, emissions and the HVDC link, live." path="/now" />
</svelte:head>

<div class="wrap wide">
	<Masthead />

	<main class="home">
		{#if sim}<p class="sim">Simulated prices (“{sim}”). This test only shows on preview links.</p>{/if}
		<section class="hero" aria-labelledby="home-h">
			<div>
				<h1 id="home-h">New Zealand's electricity, right now</h1>
				<p class="lede">We show New Zealand's live generation mix, demand, wholesale prices, renewable share and HVDC transfer, updated every 5 minutes from Electricity Authority data.</p>
				<p class="lede">On a wall screen? Try the <a href="/dashboard">big-number dashboard</a> or the <a href="/landscape">power landscape</a> for kids.</p>
				<noscript><p class="lede">The live figures need JavaScript turned on. <a href="/methods">Data and methods</a> and <a href="/about">About</a> work without it.</p></noscript>
			</div>
			<div class="status js-only">
				{#if error}
					<span class="tstatus" role="status">{error}</span>
				{:else if !now}
					<span class="tstatus" role="status">Loading the latest data…</span>
				{/if}
				<KeepAwake />
				<StatusPill id="now-about" kind={!now ? '' : live ? 'live' : 'stale'}
					title={!now ? '' : live ? `Data to ${when(now.end)}, from the EMI real-time dispatch feed` : `The newest data is more than ${LIVE_MINUTES} minutes old`}>
					{#snippet label()}
						{#if !now || live}Live · {now ? clockOnly(now.end) : ''}{:else}Delayed · {when(now.end)}{/if}
					{/snippet}
					{#if now}<p class="asof">Data to {when(now.end)}</p>{/if}
					<p>Dispatch data from the Electricity Authority's real-time dispatch feed, updated every 5 minutes.</p>
					<a href="/methods">How each figure is built</a>
				</StatusPill>
			</div>
		</section>

		<section class="kpis js-only" aria-label="New Zealand right now">
			<div class="kpi">
				<span class="k-lbl">Demand</span>
				<span class="k-val">{nz ? fmt(nz.demand) : '–'}<small>MW</small></span>
				<!-- only while there is embedded solar to add (none at night: NOW-05) -->
				<span class="k-sub">{#if nz && nz.roof != null && nz.underlying != null && nz.roof >= 0.5}{fmt(nz.underlying)} MW with embedded generation <span class="tag">est.</span>{/if}</span>
			</div>
			<div class="kpi">
				<span class="k-lbl">Renewable share</span>
				{#if nz && nz.ren == null}
					<span class="k-val k-none">No estimate</span>
					<span class="k-sub">no embedded solar estimate</span>
				{:else}
					<span class="k-val">{nz && nz.ren != null ? nz.ren.toFixed(1) : '–'}<small>%</small></span>
					<span class="k-sub">of generation</span>
				{/if}
			</div>
			<div class="kpi" class:k-up={ex && ex.tier !== 'quiet' && (ex.variant === 'high' || ex.variant === 'split')} class:k-low={ex && ex.tier !== 'quiet' && ex.variant === 'low'}>
				<span class="k-lbl">Wholesale price</span>
				<span class="k-val prices">
					<span title="North Island reference price, Haywards"><b class="isl">HAY</b>{now ? money(now.regions.NI.price ?? 0) : '–'}<small>/MWh</small></span>
					<span title="South Island reference price, Benmore"><b class="isl">BEN</b>{now ? money(now.regions.SI.price ?? 0) : '–'}<small>/MWh</small></span>
				</span>
				{#if ex}<PriceButton x={ex} open={peOpen} onclick={() => (peChoice = !peOpen)} />{:else}<span class="k-sub"><a class="k-link" href="/methods/prices">Spot market, every 5 minutes</a></span>{/if}
			</div>
			<div class="kpi">
				<span class="k-lbl">HVDC</span>
				<span class="k-val">{now ? fmt(Math.abs(hv)) : '–'}<small>MW {hvDir}</small></span>
				<span class="k-sub">{hvDir === 'north' ? 'South Island to North Island' : hvDir === 'south' ? 'North Island to South Island' : 'between the islands'}</span>
			</div>
			<div class="kpi">
				<span class="k-lbl">Emissions intensity</span>
				{#if nz && nz.co2 == null}<span class="k-val k-none">No estimate</span>{:else}<span class="k-val">{nz && nz.co2 != null ? fmt(nz.co2) : '–'}<small>g CO₂e/kWh</small></span>{/if}
				<span class="k-sub"><a class="k-link" href="/methods/emissions">CO₂ per kWh generated</a></span>
			</div>
			<div class="kpi">
				<span class="k-lbl">Embedded solar <span class="tag">est.</span></span>
				{#if nz && nz.roof == null}
					<span class="k-val k-none">No estimate</span>
					<span class="k-sub">no irradiance data at the moment</span>
				{:else}
					<span class="k-val">{nz && nz.roof != null ? fmt(nz.roof) : '–'}<small>MW{nz && nz.roofU && nz.roofU > 0.5 ? ` ± ${fmt(nz.roofU)}` : ''}</small></span>
					<span class="k-sub">rooftops and small arrays on local networks</span>
				{/if}
			</div>
		</section>

		{#if ex}<PriceExplainer x={ex} open={peOpen} onclose={() => (peChoice = false)} />{/if}

		<div class="below js-only">
		<div class="grid">
			<section class="panel map-panel" aria-label="The two islands">
				<div class="map" style="aspect-ratio: {W} / {VIEW.h}">
					<svg viewBox="0 0 {W} {VIEW.h}" role="img"
						aria-label={now ? `Map of New Zealand. North Island: generation ${fmt(now.regions.NI.gen)} MW, demand ${fmt(now.regions.NI.demand)} MW, price ${money(now.regions.NI.price ?? 0)} per MWh. South Island: generation ${fmt(now.regions.SI.gen)} MW, demand ${fmt(now.regions.SI.demand)} MW, price ${money(now.regions.SI.price ?? 0)} per MWh. HVDC ${fmt(Math.abs(hv))} MW ${hvDir}.` : 'Map of New Zealand'}>
						<path class="land" d={NI_PATH} />
						<path class="land" d={SI_PATH} />
						<path class="hv-line" d={HV_PATH} style="stroke-width:{hvWidth}" />
						{#if hvDir}
							<path class="hv-flow {hvDir}" d={HV_PATH} style="stroke-width:{hvWidth}" />
							{#if hvDir === 'north'}
								<circle class="hv-end" cx={hx} cy={hy} r={hvWidth + 2} />
							{:else}
								<circle class="hv-end" cx={bx} cy={by} r={hvWidth + 2} />
							{/if}
						{/if}
						<circle class="node" cx={bx} cy={by} r="4" /><text class="node-lbl" x={bx + 9} y={by + 16}>Benmore</text>
						<circle class="node" cx={hx} cy={hy} r="4" /><text class="node-lbl" x={hx + 8} y={hy - 9}>Haywards</text>
						{#if now}
							<!-- each island's generation mix as a ring, its total in the middle -->
							{#each [[RING.NI, now.regions.NI, 'North Island'], [RING.SI, now.regions.SI, 'South Island']] as [pos, r, name]}
								{@const P = pos as { x: number; y: number }}
								{@const R = r as Region}
								<g class="ring" transform="translate({P.x},{P.y})">
									<circle class="ring-bg" r={RING_R} />
									{#each ringOf(R) as f}
										<circle class="seg" r={RING_R} transform="rotate(-90)"
											style="stroke:{f.hatch ? `url(#hatch-${f.k})` : `var(${f.tok})`};stroke-dasharray:{f.len} {RING_C - f.len};stroke-dashoffset:{-f.start}">
											<title>{`${name}: ${f.name} ${fmt(f.mw)} MW (${f.pct.toFixed(1)}%)`}</title>
										</circle>
									{/each}
									<text class="ring-v" y="2" text-anchor="middle">{fmt(R.gen)}</text>
									<text class="ring-u" y="15" text-anchor="middle">MW</text>
								</g>
							{/each}
						{/if}
						<defs>
							{#each ['roof', 'oemb'] as k}
								<pattern id="hatch-{k}" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)" style="--c:var({k === 'roof' ? '--f-solar' : '--f-oemb'})">
									<rect width="4" height="4" class="hatch-bg" /><rect width="2" height="4" class="hatch-fg" />
								</pattern>
							{/each}
						</defs>
					</svg>
					{#if now}
						<div class="hv-tag" style={pct(HV_MID.x + 14, HV_MID.y)}>
							<b>HVDC</b> {fmt(Math.abs(hv))} MW {hvDir === 'north' ? '↑ north' : hvDir === 'south' ? '↓ south' : ''}
						</div>
						{#each [['North Island', 'HAY', 'ni', now.regions.NI], ['South Island', 'BEN', 'si', now.regions.SI]] as [name, node, cls, r]}
							{@const R = r as Region}
							<div class="icard {cls}">
								<h3>{name}</h3>
								<dl>
									<dt>Generation</dt><dd>{fmt(R.gen)} <small>MW</small></dd>
									<dt>Demand</dt><dd>{fmt(R.demand)} <small>MW</small></dd>
									<dt>Price <span class="node-code">{node}</span></dt><dd>{money(R.price ?? 0)} <small>/MWh</small></dd>
									<dt>Renewables</dt><dd>{#if R.ren == null}No estimate{:else}{R.ren.toFixed(1)}<small>%</small>{/if}</dd>
								</dl>
							</div>
						{/each}
					{/if}
				</div>
			</section>

			<div class="now-side">
			{#if recNew.length}<RecordLine items={recNew} />{/if}
			<section class="panel mix-panel" aria-labelledby="mix-h">
				<div class="p-head"><h2 id="mix-h">Generation now</h2><span class="p-info"><InfoTip label="About this table"><p>This shows how much electricity each type of generation is supplying to New Zealand right now.</p><ul><li>Figures are the market's dispatch: the output each power station is told to run at, updated every 5 minutes.</li><li>Embedded solar (rooftops and small solar farms) is estimated from satellite cloud data.</li><li>Other embedded generation (small hydro, landfill gas and more on local networks) is a typical day from recent months.</li></ul><p><a href="/methods/generation">How generation is built</a></p></InfoTip></span></div>
				{#if now && nz}
					<div class="stack" aria-hidden="true">
						{#each now.mix as f}<span class:hatch={f.hatch} style="--c:var({f.tok});width:{(f.mw / nz.gen) * 100}%" title="{f.name} {fmt(f.mw)} MW"></span>{/each}
					</div>
					<table class="mixtab">
						<thead><tr><th scope="col">Source</th><th scope="col" class="n">MW</th><th scope="col" class="n">Share</th></tr></thead>
						<tbody>
							{#each now.mix as f}
								<tr>
									<td><span class="sw" class:hatch={f.hatch} style="--c:var({f.tok})"></span>{f.name}{#if f.tag} <span class="tag">{f.tag}</span>{/if}</td>
									<td class="n">{fmt(f.mw)}</td>
									<td class="n"><span class="share"><span>{((f.mw / nz.gen) * 100).toFixed(1)}%</span><span class="bar" style="--c:var({f.tok});transform:scaleX({f.mw / now.mix[0].mw})"></span></span></td>
								</tr>
							{/each}
						</tbody>
						<tfoot><tr><th scope="row">Total</th><td class="n">{fmt(nz.gen)}</td><td class="n">100%</td></tr></tfoot>
					</table>
					<a class="cta" href="/tracker">See the last 24 hours in the tracker →</a>
				{:else}
					<p class="mix-note">{error || 'Loading…'}</p>
				{/if}
			</section>
			</div>
		</div>

		{#if liveD && now}<Generators D={liveD} when={clockOnly(now.t)} />{/if}
		</div>
	</main>

	<SiteFooter />
</div>

<style>
	.home { display: grid; gap: 14px; }
	.sim { margin: 0; padding: 6px 12px; border: 1px dashed var(--warn-ink); border-radius: 4px; color: var(--warn-ink); font-size: 0.84rem; }
	.hero { display: flex; align-items: flex-end; justify-content: space-between; gap: 10px 20px; flex-wrap: wrap; padding-block: 6px 2px; }
	.hero h1 { margin: 0; font-size: 1.6rem; letter-spacing: -0.02em; line-height: 1.15; }
	.lede { margin: 6px 0 0; color: var(--ink-2); max-width: 70ch; }
	.lede + .lede { margin-top: 2px; }
	.lede a, .cta { color: var(--accent); font-weight: 600; }
	/* on the right, and when the heading wraps, on its own row against the right edge, so its panel opens on screen (test report TRK-11, 6 Nov 2026) */
	.status { margin-left: auto; }

	.kpis { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 10px; }
	.kpi { background: var(--surface); border: 1px solid var(--line); border-radius: 4px; padding: 12px 14px; display: grid; gap: 3px; align-content: start; min-width: 0; container-type: inline-size; }
	.k-lbl { color: var(--ink-2); font-size: 0.8rem; font-weight: 600; }
	.k-val { font-family: var(--font-data); font-size: 1.7rem; font-weight: 600; letter-spacing: -0.02em; line-height: 1.15; white-space: nowrap; }
	.k-val small { font-family: var(--font-ui); font-size: 0.78rem; font-weight: 500; color: var(--muted); margin-left: 5px; letter-spacing: 0; }
	.k-val.prices { display: grid; gap: 2px; font-size: 1.25rem; }
	.k-val .isl { font-family: var(--font-ui); font-size: 0.72rem; font-weight: 700; color: var(--muted); margin-right: 7px; letter-spacing: 0.04em; }
	.k-sub { color: var(--muted); font-size: 0.76rem; }
	/* no embedded solar estimate: said in words, at a size that fits the tile */
	.k-val.k-none { font-family: var(--font-ui); font-size: 1.1rem; font-weight: 500; color: var(--muted); letter-spacing: 0; }
	/* the price tile follows the explainer when it is highlighted or open */
	.kpi.k-up { border-color: color-mix(in srgb, var(--warn-ink) 45%, var(--line)); background: color-mix(in srgb, var(--warn-bg) 55%, var(--surface)); }
	.kpi.k-low { border-color: color-mix(in srgb, var(--accent) 40%, var(--line)); }
	.k-link { color: inherit; text-decoration: underline dotted; text-underline-offset: 2px; }
	.k-link:hover { color: var(--accent); }
	.k-val.prices small { font-size: 0.72rem; margin-left: 3px; }
	.tag { font-size: 0.68rem; color: var(--muted); letter-spacing: 0.04em; font-weight: 500; margin-left: 4px; }

	.grid { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); gap: 14px; align-items: start; }
	.below { display: grid; gap: 14px; }
	.now-side { display: grid; gap: 10px; min-width: 0; align-content: start; }
	/* big screens: every generator beside the map and the mix rather than under them */
	@media (min-width: 1600px) {
		.below { grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr); align-items: start; }
		.below > .grid { position: sticky; top: 12px; }   /* the map and the mix stay in view beside the long generator list */
	}
	.panel { background: var(--surface); border: 1px solid var(--line); border-radius: 4px; padding: 14px; min-width: 0; }
	.p-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 8px; }
	.p-head h2 { margin: 0; font-size: 1rem; }
	.p-info { margin-left: -6px; align-self: center; }
	.unit { color: var(--muted); font-size: 0.8rem; font-family: var(--font-data); }

	.map { position: relative; width: 100%; max-width: 680px; margin-inline: auto; }
	.map svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
	.land { fill: var(--land, var(--grid)); stroke: var(--line); stroke-width: 1; stroke-linejoin: round; }
	.hv-line { fill: none; stroke: color-mix(in srgb, var(--f-hvdc) 45%, transparent); stroke-linecap: round; }
	.hv-flow { fill: none; stroke: var(--f-hvdc); stroke-linecap: round; stroke-dasharray: 2 14; animation: flow 1.6s linear infinite; }
	.hv-flow.south { animation-direction: reverse; }
	@keyframes flow { to { stroke-dashoffset: -32; } }
	@media (prefers-reduced-motion: reduce) { .hv-flow { animation: none; } }
	.hv-end { fill: var(--f-hvdc); }
	.node { fill: var(--surface); stroke: var(--ink-2); stroke-width: 1.5; }
	.node-lbl { fill: var(--ink-2); font-size: 12px; font-family: var(--font-ui); }
	.hv-tag { position: absolute; transform: translateY(-50%); font-size: 0.78rem; color: var(--ink-2); background: color-mix(in srgb, var(--surface) 85%, transparent); padding: 1px 6px; border-radius: 3px; white-space: nowrap; font-family: var(--font-data); }
	.hv-tag b { font-family: var(--font-ui); color: var(--ink); }

	.icard { position: absolute; width: 35%; background: var(--surface); border: 1px solid var(--line); border-radius: 4px; padding: 10px 12px; box-shadow: 0 4px 14px rgb(0 0 0 / 0.06); display: grid; gap: 7px; }
	.icard.ni { left: 65%; top: 6%; }
	.icard.si { left: 65%; top: 58%; }
	.icard h3 { margin: 0; font-size: 0.92rem; }
	.icard dl { display: grid; grid-template-columns: 1fr auto; gap: 3px 10px; margin: 0; font-size: 0.84rem; }
	.icard dt { color: var(--ink-2); }
	.icard dd { margin: 0; text-align: right; font-family: var(--font-data); }
	.icard dd small, .mixtab small { color: var(--muted); font-family: var(--font-ui); }
	.node-code { color: var(--muted); font-size: 0.7rem; letter-spacing: 0.04em; margin-left: 3px; }
	.ring-bg { fill: color-mix(in srgb, var(--surface) 82%, transparent); stroke: none; }
	.seg { fill: none; stroke-width: 13; }
	.seg:hover { stroke-width: 16; }
	.ring-v { fill: var(--ink); font-family: var(--font-data); font-size: 14px; font-weight: 600; }
	.ring-u { fill: var(--muted); font-family: var(--font-ui); font-size: 10px; }
	.hatch-bg { fill: color-mix(in srgb, var(--c) 30%, transparent); }
	.hatch-fg { fill: var(--c); }
	.stack { display: flex; height: 8px; border-radius: 2px; overflow: hidden; background: var(--grid); }
	.stack { height: 14px; margin: 2px 0 10px; }
	.stack span { background: var(--c); height: 100%; }
	.hatch { background: repeating-linear-gradient(135deg, var(--c) 0 2px, color-mix(in srgb, var(--c) 30%, transparent) 2px 4px) !important; }

	.mixtab { width: 100%; border-collapse: collapse; font-size: 0.86rem; }
	.mixtab th { text-align: left; color: var(--muted); font-weight: 600; font-size: 0.72rem; letter-spacing: 0.06em; text-transform: uppercase; padding: 4px 0; border-bottom: 1px solid var(--line); }
	.mixtab td { padding: 6px 0; border-bottom: 1px solid var(--grid); }
	.mixtab tfoot th, .mixtab tfoot td { padding-top: 8px; border: 0; font-weight: 700; color: var(--ink); text-transform: none; letter-spacing: 0; font-size: 0.86rem; }
	.mixtab .n { text-align: right; font-family: var(--font-data); }
	.mixtab th.n { font-family: var(--font-ui); }
	.sw { display: inline-block; width: 11px; height: 11px; border-radius: 3px; background: var(--c); margin-right: 8px; vertical-align: -1px; }
	.share { display: inline-grid; justify-items: end; gap: 2px; min-width: 70px; }
	.bar { height: 3px; border-radius: 2px; background: var(--c); justify-self: stretch; transform-origin: right; }
	.mix-note { color: var(--muted); font-size: 0.76rem; margin: 10px 0 6px; }
	.cta { display: inline-block; font-size: 0.86rem; }

	@media (max-width: 1100px) {
		.kpis { grid-template-columns: repeat(3, minmax(0, 1fr)); }
	}
	@media (max-width: 920px) {
		.grid { grid-template-columns: minmax(0, 1fr); }
	}
	@media (max-width: 640px) {
		.hero h1 { font-size: 1.3rem; }
		.kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
		.k-val { font-size: 1.35rem; }
		.k-val.prices { font-size: 1.05rem; }
		/* on phones the island cards sit below the map instead of over the sea */
		.map { aspect-ratio: auto !important; display: grid; gap: 10px; }
		.map svg { position: static; width: 100%; height: auto; aspect-ratio: 440 / 607; max-height: 70vh; }
		.icard { position: static; width: auto; box-shadow: none; }
		.hv-tag { position: static; transform: none; justify-self: start; }
	}
</style>
