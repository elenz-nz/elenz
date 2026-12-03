<script lang="ts">
	import Preview from '#lib/site/Preview.svelte';
	import InfoTip from '#lib/site/InfoTip.svelte';
	import { onMount } from 'svelte';
	import { nextDue, CHECK_EVERY } from '#lib/site/poll.js';
	import { mountTracker } from '#lib/tracker/tracker.js';
	import Masthead from '#lib/site/Masthead.svelte';
	import TrackerTabs from '#lib/site/TrackerTabs.svelte';
	import SiteFooter from '#lib/site/SiteFooter.svelte';
	import GenLower from '#lib/generation/GenLower.svelte';
	import ShareLink from '#lib/site/ShareLink.svelte';
	import StatusPill from '#lib/site/StatusPill.svelte';
	import DownloadMenu from '#lib/site/DownloadMenu.svelte';
	import { barHeight } from '#lib/site/sticky.js';
	import ResetButton from '#lib/site/ResetButton.svelte';
	import { FOLD_DEFAULT, describe } from '#lib/site/viewurl.js';

	const TITLE = `${describe('generation', {})} · ELENZ`;

	type Meta = { intervals: number; expected: number; end: number; api_from: number | null; built: number };

	const DATA_URL = '/data/tracker.json';
	const LIVE_MINUTES = 15; // data newer than this counts as live

	type View = { range: string; kind: string; past: boolean; loading: boolean; error: string; liveEnd: number; histFirst: number | null; histEnd: number | null };

	let meta = $state<Meta | null>(null);
	let error = $state('');
	let view = $state<View | null>(null);
	let lower = $state.raw<any>(null);   // the window the charts show, for the section under them (GenLower)
	let now = $state(Date.now());
	let helpOpen = $state(false);
	let helpBtn = $state<HTMLButtonElement>();
	let tracker: ReturnType<typeof mountTracker> | undefined;   // the charts (#lib/tracker/tracker.js), once the data has loaded

	const PARTS = new Intl.DateTimeFormat('en-NZ', {
		timeZone: 'Pacific/Auckland', weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit', hour12: true
	});
	function when(t: number) {
		const p = Object.fromEntries(PARTS.formatToParts(new Date(t)).map((x) => [x.type, x.value]));
		return `${p.hour}:${p.minute} ${String(p.dayPeriod).toLowerCase()} ${p.weekday} ${p.day} ${p.month}`;
	}
	const clockOnly = (t: number) => {
		const p = Object.fromEntries(PARTS.formatToParts(new Date(t)).map((x) => [x.type, x.value]));
		return `${p.hour}:${p.minute} ${String(p.dayPeriod).toLowerCase()}`;
	};
	const dayOnly = (t: number) => new Intl.DateTimeFormat('en-NZ', { timeZone: 'Pacific/Auckland', day: 'numeric', month: 'short' }).format(new Date(t));
	const dayYear = (t: number) => {
		const p = Object.fromEntries(new Intl.DateTimeFormat('en-NZ', { timeZone: 'Pacific/Auckland', day: 'numeric', month: 'numeric', year: 'numeric' }).formatToParts(new Date(t)).map((x) => [x.type, x.value]));
		return `${p.day} ${'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[+p.month - 1]} ${p.year}`;
	};

	// the chart notes (ⓘ) name the region and interval shown (team rules for notes, 1 Nov 2026)
	const regionOf = $derived(({ NI: 'the North Island', SI: 'the South Island' } as Record<string, string>)[lower?.region] ?? 'New Zealand');
	const regionPos = $derived(regionOf === 'New Zealand' ? "New Zealand's" : `${regionOf}'s`);
	const island = $derived(lower?.region === 'NI' || lower?.region === 'SI');
	const periodWord = $derived(({ '1d': 'day', '1w': 'week', '1mo': 'month', '1yr': 'year' } as Record<string, string>)[lower?.int] ?? '');

	const age = $derived(meta ? (now - meta.end) / 60000 : 0);
	const live = $derived(meta !== null && age < LIVE_MINUTES);
	const pastView = $derived(!!view && (view.kind !== 'live' || view.past) && !view.error);
	// The info button says only where the data comes from; how each series is built is on the About page.
	const notice = $derived.by(() => {
		if (!meta) return '';
		if (view && view.kind !== 'live') {
			if (view.histFirst == null || view.histEnd == null || !Number.isFinite(view.histFirst) || !Number.isFinite(view.histEnd)) return '';   // an empty window has no dates to name
			const days = `${dayYear(view.histFirst)} to ${dayYear(view.histEnd)}`;
			return view.past
				? `History from the Electricity Authority, ${days}: metered data where it has been published, then its daily dispatch files.`
				: `History from the Electricity Authority, ${days}: metered data where it has been published, then its daily dispatch files. After that, its real-time dispatch feed to ${when(view.liveEnd)}.`;
		}
		const mixed = meta.api_from !== null && meta.api_from > meta.end - 7 * 864e5 + 3e5;
		return mixed
			? `Dispatch data from the Electricity Authority: its daily dispatch files to ${dayOnly(meta.api_from! - 864e5)}, then its real-time dispatch feed, updated every 5 minutes.`
			: "Dispatch data from the Electricity Authority's real-time dispatch feed, updated every 5 minutes.";
	});

	// the Download button's choices (#lib/site/DownloadMenu.svelte); tracker.js makes the files
	const downloads = () => {
		const t = tracker;
		if (!t) return [];
		return [
			{ label: 'Generation chart', sub: 'Image with title, dates, sources and credit', kind: 'PNG' as const, run: () => t.image('gen') },
			{ label: 'All charts shown', sub: 'Generation and each chart open under it', kind: 'PNG' as const, run: () => t.image('all') },
			{ label: 'Data for this view', sub: 'Every source shown, prices, demand, HVDC and emissions', kind: 'CSV' as const, run: () => t.csv() },
		];
	};
	const status = $derived(error || (view?.loading ? 'Loading history…' : view?.error) || (meta ? '' : 'Loading the latest data…'));

	// one of the smaller charts enlarged over the page (Esc, the button again or a click outside closes it)
	let popped = $state<string | null>(null);
	function togglePop(id: string) { popped = popped === id ? null : id; }
	function popKey(e: KeyboardEvent) { if (popped && e.key === 'Escape') popped = null; }

	function closeInfo(e: Event) {
		if (helpOpen && e instanceof KeyboardEvent && e.key === 'Escape' && helpBtn?.parentElement?.parentElement?.contains(document.activeElement)) {
			helpOpen = false; helpBtn?.focus();
		}
	}

	onMount(() => {
		let due = 0; // when to fetch again (#lib/site/poll)
		let stamp = 0;
		async function load() {
			const r = await fetch(DATA_URL, { cache: 'no-cache' });
			if (!r.ok) throw new Error(`The data file returned ${r.status}.`);
			const D = await r.json();
			due = nextDue(D.meta.end);
			if (D.meta.end === stamp) return;
			stamp = D.meta.end;
			meta = D.meta;
			error = '';
			if (tracker) tracker.update(D);
			else tracker = mountTracker(D, { status: (v: View) => (view = v), view: (v: any) => (lower = v) });
		}
		load().catch((e) => { console.warn('data load failed:', e); error = "Elenz can't reach its data right now. It will try again every minute."; });   // check() below retries every minute
		// tick every minute (clock and labels); fetch only once the next interval is due, while on screen
		const check = () => {
			now = Date.now();
			if (document.visibilityState === 'visible' && Date.now() >= due) load().catch(() => {});
		};
		const poll = setInterval(check, CHECK_EVERY);
		document.addEventListener('visibilitychange', check);
		return () => {
			clearInterval(poll);
			document.removeEventListener('visibilitychange', check);
			tracker?.destroy();
		};
	});
</script>

<svelte:window onclick={closeInfo} onkeydown={(e) => { closeInfo(e); popKey(e); }} />

<!-- each chart's ⓘ: what it shows and how it's made (the notes that used to sit under the charts) -->
{#snippet chartInfo(id: string)}
	{#if id === 'gen'}
		<p>This shows where {regionPos} electricity came from over the dates chosen.</p>
		<ul>
			<li>Choose dates in the bar above or drag across the chart to zoom. Hover to read every source; click to pin the time line.</li>
			<li>The menu beside the title changes the grouping. Click a name in the summary to drill down to its fuels and plants; Back steps out.</li>
			<li>Chart buttons switch between MW and share, and between stacked and lines. “$ Price” adds the island price on a right-hand axis.</li>
			{#if periodWord}<li>Each {periodWord} shows the energy produced, not average MW; a faded end is only partly covered.</li>{/if}
			{#if island}<li>HVDC arriving sits on top. HVDC leaving and battery charging go below zero.</li>{/if}
			<li>Hatched layers are estimated: embedded solar, and other embedded generation (small hydro, landfill gas and more on local networks, from 2009).</li>
			<li>The live week is the market's 5-minute dispatch; earlier dates are metered output, which the EA publishes about six weeks behind.</li>
		</ul>
		<p id="gen-note" hidden></p>
		<p><a href="/methods/generation">How generation is built</a> · <a href="/methods/other-embedded">Other embedded generation</a></p>
	{:else if id === 'price'}
		<p>This shows the wholesale price of electricity at each island's reference point: Haywards for the North Island and Benmore for the South.</p>
		<ul>
			<li>Prices are in $/MWh. $100/MWh is 10c a kWh, before lines and retail charges.</li>
			{#if periodWord}<li>Each point is the {periodWord}'s average.</li>{/if}
			<li>The live week uses 5-minute dispatch prices; earlier dates use the EA's final prices, published the next day.</li>
			<li>The Prices tab has six nodes, the island spread, price spikes and prices by time of day.</li>
		</ul>
		<p><a href="/methods/prices">How prices are shown</a></p>
	{:else if id === 'demand'}
		<p>This shows how much electricity {regionOf} used over the dates chosen.</p>
		<ul>
			<li>Solid line: electricity taken from the national grid, Tiwai smelter included.</li>
			<li>Dashed line: with estimated embedded generation added back (embedded solar, and other plant on local networks from 2009), closer to what homes and businesses actually used. The band around it is embedded solar's uncertainty.</li>
			{#if periodWord}<li>The summary gives each day's peak half-hour.</li>{/if}
		</ul>
		<p><a href="/methods/demand">How demand is worked out</a></p>
	{:else if id === 'hvdc'}
		<p>This shows power flowing between the islands on the HVDC link, which runs from Benmore to Haywards.</p>
		<ul>
			<li>Above zero: flowing north. Below zero: flowing south.</li>
			<li>Metered once the EA publishes it, about two weeks after each month ends.</li>
			<li>Newer dates are estimated from each island's generation and demand, usually within about 10 MW.</li>
		</ul>
		<p><a href="/methods/hvdc">How HVDC is worked out</a></p>
	{:else if id === 'co2'}
		<p>This shows how much greenhouse gas {regionPos} electricity released for each unit generated. Lower is cleaner.</p>
		<ul>
			<li>Grams of CO₂-equivalent per kWh: each plant's output times its fuel's emission factor, divided by all generation.</li>
			<li>Huntly's Rankine units can burn coal or gas, so they use Genesis's quarterly coal share.</li>
			<li>Each geothermal station has its own factor.</li>
			<li>Battery output is left out, as it stores power made elsewhere.</li>
		</ul>
		<p><a href="/methods/emissions">How emissions are worked out</a></p>
	{:else}
		<p>This shows how much of {regionPos} electricity came from renewable sources such as hydro, geothermal, wind and solar.</p>
		<ul>
			<li>Embedded solar and other embedded generation are included (its unclassified part counts as not renewable).</li>
			<li>Geothermal counts as renewable, although it releases some CO₂.</li>
			<li>Battery output is left out, as it stores power made elsewhere.</li>
		</ul>
		<p><a href="/methods/groupings#renewable">How shares are worked out</a></p>
	{/if}
{/snippet}

{#snippet info(id: string)}
	<InfoTip label="About this chart">{@render chartInfo(id)}</InfoTip>
{/snippet}

<!-- a lower chart's title folds it to one line (title, ⓘ, the value at the time line) or opens it; tracker.js keeps
     the state (address key fold) and sets aria-expanded -->
{#snippet foldTitle(id: string, title: string)}
	<h2 class="fold-h"><button type="button" class="fold-btn" data-fold={id} aria-expanded={!FOLD_DEFAULT.includes(id)} aria-controls={`cv-${id}`}>
		<svg class="chev" width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 4.5 6 7.5l3-3" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" /></svg>{title}
	</button></h2>
{/snippet}

{#snippet popBtn(id: string, name: string)}
	<button type="button" class="pop-btn" onclick={() => togglePop(id)} aria-pressed={popped === id}
		aria-label={popped === id ? `Shrink the ${name} chart` : `Enlarge the ${name} chart`} title={popped === id ? 'Close' : 'Enlarge'}>
		{#if popped === id}
			<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" /></svg>
		{:else}
			<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M9.5 2.5h4v4M6.5 13.5h-4v-4M13.5 2.5L9 7M2.5 13.5L7 9" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" /></svg>
		{/if}
	</button>
{/snippet}

<svelte:head>
	<!-- the default view's own title (describe in #lib/site/viewurl.js), so the title before and after the page starts and
	     the link preview's all match; a linked view gets its own from the Worker -->
	<title>{TITLE}</title>
	<meta name="description" content="New Zealand's electricity generation by fuel, plant, owner or hydro scheme, with prices, demand, HVDC transfer and emissions, live and back to 1997." />
	<Preview title={TITLE} description="New Zealand's electricity generation by fuel, plant, owner or hydro scheme, with prices, demand, HVDC transfer and emissions, live and back to 1997." path="/tracker" />
</svelte:head>

<div class="wrap wide">
	<Masthead />
	<!-- what the tab shows, in plain words and prerendered, for readers and search (design decision, 3 Dec 2026) -->
	<header class="tab-intro">
		<h1>New Zealand electricity generation, live and since 1997</h1>
		<p>Where New Zealand's electricity comes from, by fuel, plant, owner or hydro scheme. We update it every 5 minutes, with prices, demand, HVDC transfer and emissions, and history back to August 1997.</p>
	</header>
	<TrackerTabs>
		<div class="status js-only">
			<span class="tstatus" role="status">{status}</span>
			<ResetButton />
			<DownloadMenu items={downloads} />
			<ShareLink links={() => tracker?.links() ?? null} />
			<!-- History also while that history loads: it flashed Live on every step through 30 days (TRK-05, 26 Oct 2026) -->
			<StatusPill id="about-data" kind={!meta ? '' : pastView ? 'hist' : live ? 'live' : 'stale'}
				title={!meta ? '' : pastView ? "History from the EA's metered data and daily dispatch files" : live ? `Data to ${when(meta.end)}. Updated from the EMI real-time dispatch feed every 5 minutes` : `The newest data is more than ${LIVE_MINUTES} minutes old`}>
				{#snippet label()}
					{#if !meta || live && !pastView}<span class="pword">Live · </span>{meta ? clockOnly(meta.end) : ''}{:else if pastView}History{:else}Delayed<span class="ptime"> · {clockOnly(meta.end)}</span><span class="pday">{when(meta.end).slice(clockOnly(meta.end).length)}</span>{/if}
				{/snippet}
				<p class="asof" id="asof"></p>
				<p>{notice || 'Loading the latest data…'}</p>
				<a href="/methods">How each chart is built</a>
			</StatusPill>
		</div>
	</TrackerTabs>

	<nav class="toolbar js-only" aria-label="View controls" use:barHeight>
		<div class="ctl">
			<label for="sel-region" class="vh">Region</label>
			<select class="pick" id="sel-region">
				<option value="NZ">New Zealand</option>
				<option value="NI">North Island</option>
				<option value="SI">South Island</option>
			</select>
		</div>
		<div class="ctl">
			<span id="lb-range">Range</span>
			<div class="seg" role="group" aria-labelledby="lb-range" id="seg-range">
				<button type="button" data-v="1d" title="24 hours">1D</button>
				<button type="button" data-v="3d" title="3 days">3D</button>
				<button type="button" data-v="7d" title="7 days">7D</button>
				<button type="button" data-v="30d" title="30 days">30D</button>
				<button type="button" data-v="1y" title="1 year">1Y</button>
				<button type="button" data-v="all" title="All history, from August 1997">ALL</button>
			</div>
			<div class="span-wrap">
				<button type="button" class="span-btn" id="btn-span" aria-haspopup="true" aria-expanded="false" aria-controls="span-menu" title="Shorter than a day" aria-label="Shorter ranges">
					<svg width="12" height="12" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" /></svg>
				</button>
			</div>
		</div>
		<div class="ctl ctl-int">
			<span id="lb-int">Interval</span>
			<div class="seg" role="group" aria-labelledby="lb-int" id="seg-int">
				<button type="button" data-v="5m">5m</button>
				<button type="button" data-v="30m">30m</button>
			</div>
		</div>
		<div class="ctl">
			<span id="lb-date" class="ctl-lbl">24 hours ending</span>
			<div class="datebox">
				<button type="button" class="step" id="tb-prev" aria-label="Previous 24 hours"><svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M10 3 5 8l5 5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" /></svg></button>
				<!-- the site's own calendar (#lib/site/datepick.js, TRK-07), not the browser's -->
				<date-pick id="in-date" aria-labelledby="lb-date" title="Shows the selected range ending on this date"></date-pick>
				<button type="button" class="step" id="tb-next" aria-label="Next 24 hours"><svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="m6 3 5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" /></svg></button>
				<button type="button" class="latest" id="btn-latest" title="Back to the latest data" hidden><svg width="13" height="13" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 3 5 5-5 5M12 3v10" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" /></svg>Latest</button>
			</div>
		</div>
		<button type="button" class="zoom-chip" id="zoom-reset" title="Back to the whole range (Escape)" hidden>
			<svg width="13" height="13" viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="4.5" fill="none" stroke="currentColor" stroke-width="1.6" /><path d="m10.5 10.5 3.5 3.5M5 7h4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" /></svg>
			<b>Reset zoom</b>
		</button>
		<!-- the pinned time, the one place it's named; a tap lets it go (tracker.js syncPinChip, ZM-02) -->
		<button type="button" class="zoom-chip pin-chip" id="pin-chip" title="Let go of the pinned time (Escape)" hidden>
			<svg width="13" height="13" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.8v12.4" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" /><circle cx="8" cy="5" r="2.4" fill="currentColor" /></svg>
			<span>Pinned</span><b id="pin-chip-txt"></b><span class="pin-x" aria-hidden="true">×</span><span class="vh">: let go</span>
		</button>
	</nav>
	<!-- the 1D menu sits outside the sticky bar; placed by tracker.js -->
	<div class="span-menu" id="span-menu" role="group" aria-label="Show the last part of the day" hidden>
		<span class="span-hd">Zoom</span>
		<button type="button" role="menuitemradio" aria-checked="false" data-h="3">3 hours</button>
		<button type="button" role="menuitemradio" aria-checked="false" data-h="6">6 hours</button>
		<button type="button" role="menuitemradio" aria-checked="false" data-h="12">12 hours</button>
		<button type="button" role="menuitemradio" aria-checked="false" data-h="24">24 hours</button>
		<span class="span-tip">Or drag across any chart to zoom</span>
	</div>

	<noscript><p class="notice">The charts need JavaScript turned on. <a href="/methods">Data and methods</a> and <a href="/about">About</a> work without it.</p></noscript>

	<div class="layout js-only waiting">
		<!-- The chart panel takes arrow keys to move the time cursor, so it needs to be focusable. -->
		<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
		<section class="charts" id="charts" tabindex="0" aria-label="Generation chart. Hover or use the left and right arrow keys to read values at a point in time, Page Up and Page Down to move by the range; Escape returns to range totals.">
			<div class="chart gen" class:popped={popped === 'gen'}>
				<div class="ch-head">
					<h2 class="crumbs" id="gen-title">Generation</h2>{@render info('gen')}
					<div class="legends">
						<span class="lg" id="lg-tot">Total <b id="v-gen"></b></span>
						<select class="grp" id="sel-view" aria-label="Group the generation sources" style="width: 89px"> <!-- Detailed's width: as wide as its longest option, the header would wrap until fit() runs -->
							<option value="detailed">Detailed</option>
							<option value="simple">Simplified</option>
							<option value="site">By site</option>
							<option value="scheme">By hydro scheme</option>
							<option value="owner">By owner</option>
							<option value="flex">Flexibility</option>
							<option value="rf">Renewable vs fossil</option>
							<option value="vre">Inverter vs synchronous</option>
						</select>
						<div class="seg" role="group" aria-label="Show generation as an amount (MW, or energy on long ranges) or as a share of total generation" id="seg-unit">
							<button type="button" data-v="mw" aria-pressed="true">MW</button>
							<button type="button" data-v="pct" aria-pressed="false">%</button>
						</div>
						<div class="seg" role="group" aria-label="Chart type: stacked areas, or one line per source to compare them" id="seg-chart">
							<button type="button" data-v="stacked" aria-pressed="true" aria-label="Stacked" title="Stacked: sources piled up to the total"><svg width="16" height="14" viewBox="0 0 16 14" aria-hidden="true"><path d="M1 13V9l4-2 5 1 5-3v8z" fill="currentColor" opacity="0.45" /><path d="M1 9V5l4-3 5 2 5-3v4l-5 3-5-1z" fill="currentColor" /></svg></button>
							<button type="button" data-v="lines" aria-pressed="false" aria-label="Lines" title="Lines: each source on its own, to compare them"><svg width="16" height="14" viewBox="0 0 16 14" aria-hidden="true"><path d="M1 11l4-3 4 2 6-6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" /><path d="M1 5l4 2 4-3 6 5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" opacity="0.5" /></svg></button>
						</div>
						<button type="button" class="tgl" id="btn-price" aria-pressed="false" title="Draw the wholesale price over this chart, on a right axis">$ Price</button>
					</div>
					{@render popBtn('gen', 'generation')}
				</div>
				<div class="plot">
					<!-- svelte-ignore a11y_no_interactive_element_to_noninteractive_role -->
					<canvas id="cv-gen" role="img" aria-label="Stacked area chart of generation by fuel"></canvas>
					<button type="button" class="nav prev" id="nav-prev" aria-label="Previous 24 h"><svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M10 3 5 8l5 5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" /></svg></button>
					<button type="button" class="nav next" id="nav-next" aria-label="Next 24 h"><svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="m6 3 5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" /></svg></button>
				</div>
				<div class="tslider" id="gen-slider" role="group" aria-label="Time slider"></div>
			</div>
		</section>

		<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
		<section class="charts" id="charts-more" tabindex="0" aria-label="Price, renewable share, demand, HVDC and emissions charts, on the same time axis as generation.">
			<div class="chart folded" class:popped={popped === 'price'}>
				<div class="ch-head">
					{@render foldTitle('price', 'Wholesale price')}{@render info('price')}
					<div class="legends">
						<span class="lg" id="lg-pni"><i style="--c:var(--p-ni)"></i>North Island · Haywards <b id="v-pni"></b></span>
						<span class="lg" id="lg-psi"><i style="--c:var(--p-si)"></i>South Island · Benmore <b id="v-psi"></b></span>
					</div>
					{@render popBtn('price', 'wholesale price')}
				</div>
				<!-- svelte-ignore a11y_no_interactive_element_to_noninteractive_role -->
				<canvas id="cv-price" role="img" aria-label="Line chart of reference node prices"></canvas>
			</div>
			<div class="chart folded" class:popped={popped === 'ren'}>
				<div class="ch-head">{@render foldTitle('ren', 'Renewable share')}{@render info('ren')}<div class="legends"><span class="lg"><i style="--c:var(--accent)"></i>Renewables <b id="v-ren"></b></span></div>{@render popBtn('ren', 'renewable share')}</div>
				<!-- svelte-ignore a11y_no_interactive_element_to_noninteractive_role -->
				<canvas id="cv-ren" role="img" aria-label="Line chart of renewable share with the time axis"></canvas>
			</div>
			<div class="chart folded" class:popped={popped === 'demand'}>
				<div class="ch-head">
					{@render foldTitle('demand', 'Demand')}{@render info('demand')}
					<div class="legends">
						<span class="lg"><i style="--c:var(--ink)"></i>Metered <b id="v-met"></b></span>
						<span class="lg"><i class="dash" style="--c:var(--ink-2)"></i>With embedded generation <b id="v-und"></b></span>
					</div>
					{@render popBtn('demand', 'demand')}
				</div>
				<!-- svelte-ignore a11y_no_interactive_element_to_noninteractive_role -->
				<canvas id="cv-demand" role="img" aria-label="Line chart of metered and underlying demand"></canvas>
			</div>
			<div class="chart folded" class:popped={popped === 'hvdc'}>
				<div class="ch-head">{@render foldTitle('hvdc', 'HVDC transfer')}{@render info('hvdc')}<div class="legends"><span class="lg"><i class="area" style="--c:var(--f-hvdc)"></i>Benmore ⇄ Haywards <b id="v-hv"></b></span></div>{@render popBtn('hvdc', 'HVDC transfer')}</div>
				<!-- svelte-ignore a11y_no_interactive_element_to_noninteractive_role -->
				<canvas id="cv-hvdc" role="img" aria-label="Area chart of HVDC transfer between the islands"></canvas>
			</div>
			<div class="chart folded" class:popped={popped === 'co2'}>
				<div class="ch-head">{@render foldTitle('co2', 'Emissions intensity')}{@render info('co2')}<div class="legends"><span class="lg"><i class="area" style="--c:var(--co2)"></i>Generation mix <b id="v-co2"></b></span></div>{@render popBtn('co2', 'emissions intensity')}</div>
				<!-- svelte-ignore a11y_no_interactive_element_to_noninteractive_role -->
				<canvas id="cv-co2" role="img" aria-label="Area chart of emissions intensity"></canvas>
			</div>
		</section>
		{#if popped}<button type="button" class="pop-backdrop" aria-label="Close the enlarged chart" onclick={() => (popped = null)}></button>{/if}

		<div class="side">
			<aside class="summary" id="summary" aria-label="Generation for the selected time">
				<div class="sum-head">
					<div>
						<div class="sum-when" id="sum-when"></div>
						<div class="sum-sub" id="sum-sub"></div>
						</div>
					<button type="button" class="ctl-btn" bind:this={helpBtn} aria-expanded={helpOpen} aria-controls="sum-help" title="How to use the charts and this list" onclick={() => (helpOpen = !helpOpen)}>
						<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M2 4h7M12 4h2M2 12h3M8 12h6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" /><circle cx="10.5" cy="4" r="1.8" fill="none" stroke="currentColor" stroke-width="1.5" /><circle cx="6.5" cy="12" r="1.8" fill="none" stroke="currentColor" stroke-width="1.5" /></svg>How to
					</button>
				</div>
				<div class="help" id="sum-help" role="note" hidden={!helpOpen}>
					<!-- what works across the tab, one line each; each chart's own ⓘ says what it shows, and /guide#generation has the
					     full descriptions (test reports GRP-06, CHT-13) -->
					<p>These work across every chart on this tab. The ⓘ beside a chart's title says what that chart shows.</p>
					<ul>
						<li><b>Hover or touch a chart:</b> this list shows that time.</li>
						<li><b>Click or tap a chart:</b> pins the time. ← → move it, with Shift to go further. Click it again, or use the Pinned chip or Escape, to let go.</li>
						<li><b>Range buttons:</b> open around a pinned or zoomed time.</li>
						<li><b>‹ › and the date:</b> move through history. Latest comes back to now.</li>
						<li><b>Slider under the chart:</b> drag its window to move through time. A date picked sits in its middle.</li>
						<li><b>Drag across a chart:</b> zooms in. The arrow beside 1D picks recent hours, and Reset zoom goes back.</li>
						<li><b>A name in this list:</b> breaks it down into plants and units. ‹ Back steps out.</li>
						<li><b>Colour squares:</b> hide a layer. Double-click, Shift-click or press and hold shows only that one.</li>
						<li><b>Chart titles:</b> open or fold the charts under generation.</li>
					</ul>
					<p><a href="/guide#generation">Every control in detail</a> · <a href="/methods">How the figures are worked out</a></p>
				</div>
				<div class="sum-level" id="sum-level" hidden><span id="sum-level-txt"></span><button type="button" class="back" id="sum-back">‹ Back</button></div>
				<div class="plant-note" id="plant-note" hidden></div>
				<input type="search" class="mix-filter" id="mix-filter" aria-label="Filter the list" placeholder="Filter" hidden />
				<div class="mix-tools" id="mix-tools" role="group" aria-label="Show in the chart" hidden><span>Show</span><button type="button" id="mix-all">All</button><button type="button" id="mix-none">None</button></div>
				<table class="mix">
					<thead><tr><th scope="col" id="col-name">Source</th><th scope="col" class="n" id="col-q">GWh</th><th scope="col" class="n" id="col-s">Share</th></tr></thead>
					<tbody id="mix-body"></tbody>
					<tfoot><tr><td id="tot-lbl">Total generation</td><td class="n" id="tot-q"></td><td class="n" id="tot-s">100%</td></tr></tfoot>
				</table>
			</aside>
			<section class="stats" aria-label="Prices, demand and emissions for the selected time">
				<dl class="sys" id="sys"></dl>
			</section>
		</div>
	</div>

	<GenLower v={lower} />

	<!-- follows the mouse over the charts; the summary panel carries the same values for keyboard and screen readers -->
	<div class="tip" id="tip" aria-hidden="true" hidden></div>

	<section class="tab-about" aria-labelledby="about-gen">
		<h2 id="about-gen">About the generation figures</h2>
		<p>The live week comes from the market's 5-minute dispatch. Earlier dates use metered output, which the Electricity Authority (EA) publishes about six weeks behind. Hatched layers are calculated estimates: embedded solar, and other embedded generation on local networks from 2009.</p>
		<p>For the last 12 months in figures, read <a href="/articles/electricity-generation-nz">Electricity generation in New Zealand</a>. <a href="/methods/generation">How generation is built</a> has the method.</p>
	</section>

	<SiteFooter />
</div>
