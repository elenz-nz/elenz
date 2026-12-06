<script lang="ts">
	// Installed MW over time as a staircase, from the start of the plant's history to now (or to when it closed), with
	// each step labelled. Drawn to the card's width, like Bars.svelte. A plant whose timeline gives its MW before Elenz's
	// records (`early`, from plant_pages.py; design decision, 6 Dec 2026) starts at its commissioning, the years before
	// the records dashed and lighter, with a mark where the records begin. A page with no Elenz data (`records` false) draws
	// its timeline's steps alone, to now, with no mark (design decision, 6 Dec 2026). Pointing at or tapping the chart
	// shows the step under the pointer in a small popup.
	import { monthName, monthStart } from './history.js';
	import { fmtCap as fmtMw } from './history.js';
	type Step = { from: string | null; to: string | null; mw: number };
	type Early = { from: string; date: string; mw: number };
	let { steps, early = [], first, last, records = true, endLabel = 'now', tok = '--f-hydro', label }: { steps: Step[]; early?: Early[]; first: string; last: string; records?: boolean; endLabel?: string; tok?: string; label: string } = $props();

	let w = $state(720);
	const H = 150, PAD = { l: 46, r: 10, t: 26, b: 22 };
	const day = (d: string) => Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10));
	// r0: where Elenz's records start for the plant (its first counted step); t0: the chart's start, earlier when the
	// timeline gives the MW before the records
	const r0 = $derived(records ? monthStart(first) : Math.max(monthStart(last), early.length ? day(early[early.length - 1].from) + 864e5 * 60 : 0));
	const t0 = $derived(early.length ? Math.min(day(early[0].from), r0) : r0), t1 = $derived(Math.max(monthStart(last), t0 + 864e5 * 60));
	// round ticks (1, 2, 2.5 or 5 × 10^k apart), up to the first leaving room over the highest step for its label
	const yTicks = $derived.by(() => {
		const m = Math.max(...steps.map((s) => s.mw), ...early.map((s) => s.mw), 1) * 1.15, raw = m / 3, p = 10 ** Math.floor(Math.log10(raw)), f = raw / p;
		const step = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p, out = [0];
		while (out[out.length - 1] < m) out.push(+(out[out.length - 1] + step).toPrecision(12));
		return out;
	});
	const top = $derived(yTicks[yTicks.length - 1]);
	const iw = $derived(Math.max(10, w - PAD.l - PAD.r)), ih = H - PAD.t - PAD.b;
	const X = (t: number) => PAD.l + (iw * (Math.min(Math.max(t, t0), t1) - t0)) / (t1 - t0);
	const Y = (v: number) => PAD.t + ih * (1 - v / top);
	// the steps that fall in the span shown, each from its start (or the records') to its end (or the span's)
	const segs = $derived(steps.map((s) => ({ ...s, a: s.from ? day(s.from) : r0, b: s.to ? day(s.to) + 864e5 : t1, early: false }))
		.filter((s) => s.b > t0 && s.a < t1).sort((p, q) => p.a - q.a));
	// before the records: each timeline step to the next, the last to the first counted step
	const rec = $derived(segs.length ? segs[0].a : r0);
	const pre = $derived(early.map((s, i) => ({ mw: s.mw, date: s.date, a: day(s.from), b: i + 1 < early.length ? day(early[i + 1].from) : rec, early: true }))
		.filter((s) => s.b > s.a));
	const line = (ss: any[]) => ss.map((s, i) => `${i ? 'L' : 'M'}${X(s.a).toFixed(1)},${Y(s.mw).toFixed(1)}H${X(s.b).toFixed(1)}`).join('');
	const fill = (ss: any[]) => (ss.length ? `${line(ss)}V${Y(0)}H${X(ss[0].a).toFixed(1)}Z` : '');
	const path = $derived(line(segs)), area = $derived(fill(segs));
	// the dashed part joins the counted line where the records start, so a jump between the two shows as an upright
	const prePath = $derived(pre.length ? `${line(pre)}${segs.length ? `V${Y(segs[0].mw).toFixed(1)}` : ''}` : ''), preArea = $derived(fill(pre));
	// the popup: the step under the pointer, its MW and its span
	let pick = $state<{ x: number; s: any } | null>(null);
	const all = $derived([...pre, ...segs]);
	const endOf = (s: any, i: number) => (i + 1 < all.length ? when(all[i + 1]) : s.b >= t1 ? endLabel : monthName(new Date(s.b - 864e5).toISOString().slice(0, 7), true));
	function at(e: PointerEvent) {
		const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect(), x = e.clientX - r.left;
		const t = t0 + ((x - PAD.l) / iw) * (t1 - t0), i = all.findIndex((s) => t >= s.a && t < s.b);
		pick = x >= PAD.l && x <= w - PAD.r && i >= 0 ? { x, s: { ...all[i], i } } : null;
	}
	const when = (s: any) => s.early ? (s.date.length === 4 ? s.date : monthName(s.date.slice(0, 7), true)) : monthName(s.from ? s.from.slice(0, 7) : first, true);
	const years = $derived.by(() => {
		const a = new Date(t0).getUTCFullYear(), b = new Date(t1).getUTCFullYear(), span = b - a;
		// about one label per 44 px of chart at most, on round years
		const fit = Math.max(1, (span * 44) / iw), step = [1, 2, 5, 10, 20, 25, 50].find((k) => k >= fit) ?? 50, out = [];
		for (let y = Math.ceil((a + 1) / step) * step; y <= b; y += step) out.push(y);
		return out.filter((y) => X(Date.UTC(y, 0, 1)) < w - PAD.r - 16);
	});
	// a label over each step, unless it would run into one already placed: the counted steps first, then the steps
	// before the records where there is room (those under 24 px wide go unlabelled; the ⓘ lists them all)
	const labels = $derived.by(() => {
		const taken: [number, number, number][] = [];
		const place = (s: any, text: string) => {
			// a label that would run off the right edge ends at it instead
			const len = text.length * 6.6, x = Math.min(X(s.a) + 5, w - PAD.r - len), y = Y(s.mw) - 6;
			if (x < PAD.l || taken.some(([a, b, yy]) => x < b && x + len + 8 > a && Math.abs(y - yy) < 14)) return null;
			taken.push([x, x + len + 8, y]);
			return { x, y, text };
		};
		// the first counted step needs no label where it carries on the last step before the records at the same MW
		const counted = segs.map((s, i) => i === 0 && pre.length && pre[pre.length - 1].mw === s.mw ? null
			: place(s, i === 0 && !pre.length ? `${fmtMw(s.mw)} MW` : `${fmtMw(s.mw)} MW from ${when(s)}`));
		const before = pre.filter((s) => X(s.b) - X(s.a) >= 24).map((s) => place(s, `${fmtMw(s.mw)} MW from ${when(s)}`));
		return [...before, ...counted].filter((l) => l) as { x: number; y: number; text: string }[];
	});
</script>

<div class="box" bind:clientWidth={w}>
	<svg width={w} height={H} role="img" aria-label={label} onpointermove={at} onpointerdown={at} onpointerleave={(e) => { if (e.pointerType === 'mouse') pick = null; }}>
		{#each yTicks as t}
			<line x1={PAD.l} x2={w - PAD.r} y1={Y(t)} y2={Y(t)} class="grid" />
			<text x={PAD.l - 6} y={Y(t) + 4} text-anchor="end" class="ax">{fmtMw(t)}</text>
		{/each}
		{#if pre.length}
			<path d={preArea} fill="var({tok})" opacity="0.06" class="pre" />
			<path d={prePath} fill="none" stroke="var({tok})" stroke-width={records ? 1.6 : 2.2} stroke-dasharray={records ? '4 3' : undefined} opacity={records ? 0.8 : 1} class="pre" />
			{#if records}<line x1={X(rec)} x2={X(rec)} y1={PAD.t - 22} y2={Y(0)} class="rec" />
			{#if X(rec) - PAD.l >= 120}<text x={X(rec) - 4} y={PAD.t - 12} text-anchor="end" class="ax note">Before our records</text>
			{:else}<text x={X(rec) + 4} y={PAD.t - 12} class="ax note">Our records start</text>{/if}{/if}
		{/if}
		<path d={area} fill="var({tok})" opacity="0.14" />
		<path d={path} fill="none" stroke="var({tok})" stroke-width="2.2" />
		{#each labels as l}<text x={l.x} y={l.y} class="lb">{l.text}</text>{/each}
		<line x1={PAD.l} x2={w - PAD.r} y1={Y(0)} y2={Y(0)} class="base" />
		{#each years as y}<text x={X(Date.UTC(y, 0, 1))} y={H - 6} text-anchor="middle" class="ax">{y}</text>{/each}
		{#if pick}
			<line x1={pick.x} x2={pick.x} y1={PAD.t} y2={Y(0)} class="hair" />
			<circle cx={pick.x} cy={Y(pick.s.mw)} r="3.5" fill="var({tok})" />
		{/if}
	</svg>
	{#if pick}
		<div class="pop" style="{pick.x < w / 2 ? `left: ${pick.x + 10}px` : `right: ${w - pick.x + 10}px`}; top: {Math.max(0, Y(pick.s.mw) - 56)}px" aria-live="polite">
			<b>{fmtMw(pick.s.mw)} MW</b>
			<span>{when(pick.s)} to {endOf(pick.s, pick.s.i)}</span>
			{#if pick.s.early && records}<span class="src">Before our records, from the Timeline</span>{:else if pick.s.early}<span class="src">From the Timeline</span>{/if}
		</div>
	{/if}
</div>

<style>
	.box { min-width: 0; position: relative; }
	svg { display: block; overflow: visible; touch-action: pan-y; }
	.hair { stroke: var(--ink-2); stroke-dasharray: 2 2; opacity: 0.6; }
	.pop { position: absolute; pointer-events: none; background: var(--surface); border: 1px solid var(--line);
		border-radius: 4px; padding: 4px 8px; font-size: 0.78rem; line-height: 1.35; white-space: nowrap; display: grid; box-shadow: 0 2px 6px rgb(0 0 0 / 0.12); }
	.pop b { font-family: var(--font-data); font-weight: 600; color: var(--ink); }
	.pop span { color: var(--ink-2); }
	.pop .src { color: var(--muted); font-size: 0.72rem; }
	.grid { stroke: var(--grid); }
	.base { stroke: var(--line); }
	.ax, .lb { font-family: var(--font-data); font-size: 11px; fill: var(--muted); }
	.lb { fill: var(--ink-2); font-weight: 500; }
	.rec { stroke: var(--line); stroke-dasharray: 2 3; }
	.note { font-size: 10px; }
</style>
