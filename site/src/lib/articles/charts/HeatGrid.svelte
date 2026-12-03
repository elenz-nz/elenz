<script lang="ts">
	// Heat map for articles: one row per day, one column per trading period from midnight, each cell shaded by a value
	// in bands (`bands` are the upper edges; the last band is open). One sequential ramp from faint to strong that
	// follows the site's theme: pale to dark blue in light mode, dark to bright blue in dark mode, so the faintest band
	// sits close to the page either way. Drawn on a canvas (4,000+ cells would bloat the prerendered page); hover or tap
	// a cell for its value. `marks` labels rows on the left and can draw a dashed line across (e.g. where something began).
	import { onMount } from 'svelte';
	import { tapAway, leaveFor } from './tap.js';
	import Tip from './Tip.svelte';

	type RowMark = { i: number; label: string; line?: boolean };
	let {
		days, values, bands, fmt = (v: number) => String(v), bandLabel = (lo: number | null, hi: number | null) => `${lo ?? ''}–${hi ?? ''}`,
		marks = [], rowH = 4, label = 'Heat map', valueName = 'Value', dayFmt = (d: string) => d,
	}: {
		days: string[]; values: (number | null)[][]; bands: number[]; fmt?: (v: number) => string;
		bandLabel?: (lo: number | null, hi: number | null) => string; marks?: RowMark[]; rowH?: number;
		label?: string; valueName?: string; dayFmt?: (d: string) => string;
	} = $props();

	const cols = 48;
	const m = { l: 52, r: 6, t: 20, b: 4 };
	let w = $state(680);
	let canvas = $state<HTMLCanvasElement>();
	let dark = $state(false);
	const height = $derived(m.t + days.length * rowH + m.b);
	const cw = $derived((w - m.l - m.r) / cols);

	// ramp stops (RGB), faint to strong, per theme: through a full blue in the middle, so the bands stay blue all the
	// way to the near-black (light) or near-white (dark) top band
	const RAMP = {
		light: [[234, 242, 251], [55, 138, 221], [4, 16, 34]],
		dark: [[30, 46, 66], [55, 138, 221], [240, 247, 255]],
	};
	const steps = $derived(bands.length + 1);
	const colours = $derived.by(() => {
		const st = dark ? RAMP.dark : RAMP.light;
		return Array.from({ length: steps }, (_, k) => {
			const t = (steps === 1 ? 1 : k / (steps - 1)) * (st.length - 1);
			const i = Math.min(st.length - 2, Math.floor(t)), f = t - i;
			return `rgb(${st[i].map((c, j) => Math.round(c + (st[i + 1][j] - c) * f)).join(',')})`;
		});
	});
	const bandOf = (v: number) => { let k = 0; while (k < bands.length && v > bands[k]) k++; return k; };
	const legend = $derived(colours.map((c, k) => ({ c, name: bandLabel(k ? bands[k - 1] : null, k < bands.length ? bands[k] : null) })));

	function themeIsDark() {
		const set = document.documentElement.dataset.theme;
		return set ? set === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
	}
	onMount(() => {
		dark = themeIsDark();
		const mq = matchMedia('(prefers-color-scheme: dark)');
		const upd = () => (dark = themeIsDark());
		mq.addEventListener('change', upd);
		const mo = new MutationObserver(upd);
		mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
		return () => { mq.removeEventListener('change', upd); mo.disconnect(); };
	});

	$effect(() => {
		if (!canvas) return;
		const dpr = window.devicePixelRatio || 1;
		canvas.width = Math.round(w * dpr);
		canvas.height = Math.round(height * dpr);
		const x = canvas.getContext('2d');
		if (!x) return;
		x.setTransform(dpr, 0, 0, dpr, 0, 0);
		x.clearRect(0, 0, w, height);
		values.forEach((row, i) => row.forEach((v, j) => {
			if (v === null || v === undefined) return;
			x.fillStyle = colours[bandOf(v)];
			x.fillRect(m.l + j * cw, m.t + i * rowH, Math.max(0.5, cw - 0.5), Math.max(0.5, rowH - 0.5));
		}));
	});

	let hover = $state<{ i: number; j: number; px: number; py: number } | null>(null);
	function pick(e: PointerEvent) {
		const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
		const px = e.clientX - r.left, py = e.clientY - r.top;
		const j = Math.floor((px - m.l) / cw), i = Math.floor((py - m.t) / rowH);
		hover = i >= 0 && i < days.length && j >= 0 && j < cols && values[i][j] !== null ? { i, j, px, py } : null;
	}
	const clock = (j: number) => {
		const h = Math.floor(j / 2), mm = j % 2 ? '30' : '00';
		return `${h % 12 || 12}:${mm} ${h < 12 ? 'am' : 'pm'}`;
	};
	const xticks = [[0, 'midnight'], [12, '6 am'], [24, 'noon'], [36, '6 pm']] as const;
</script>

<div class="ch" bind:clientWidth={w} use:tapAway={() => (hover = null)}>
	<div class="ch-legend hg-legend">
		{#each legend as l}<span><i style="background:{l.c}"></i>{l.name}</span>{/each}
	</div>
	<div class="ch-plot" style="height:{height}px">
		<div role="img" aria-label={label}>
			<canvas bind:this={canvas} style="width:{w}px; height:{height}px" aria-hidden="true"
				onpointermove={pick} onpointerdown={pick} onpointerleave={leaveFor(() => (hover = null))}></canvas>
		</div>
		<svg class="hg-axes" width={w} {height} aria-hidden="true">
			{#each xticks as [j, t]}<text class="ch-tick" x={m.l + j * cw} y={m.t - 7}>{t}</text>{/each}
			{#each marks as mk}
				<text class="ch-tick" x={m.l - 6} y={m.t + mk.i * rowH + rowH / 2} dy="0.32em" text-anchor="end">{mk.label}</text>
				{#if mk.line}<line class="hg-mark" x1={m.l - 3} x2={w - m.r} y1={m.t + mk.i * rowH} y2={m.t + mk.i * rowH} />{/if}
			{/each}
		</svg>
		{#if hover}
			<Tip x={hover.px} y={hover.py - 10} {w} title="{dayFmt(days[hover.i])}, {clock(hover.j)}"
				rows={[{ tok: '', name: valueName, value: fmt(values[hover.i][hover.j] as number) }]} />
		{/if}
	</div>
</div>

<style>
	.ch-plot { position: relative; }
	canvas { display: block; touch-action: pan-y; }
	.hg-axes { position: absolute; inset: 0; pointer-events: none; overflow: visible; }
	.hg-mark { stroke: var(--ink); stroke-width: 1; stroke-dasharray: 3 3; opacity: 0.7; }
	.hg-legend { display: flex; flex-wrap: wrap; gap: 4px 12px; margin-bottom: 6px; }
	.hg-legend span { display: inline-flex; align-items: center; gap: 4px; }
	.hg-legend i { width: 10px; height: 10px; border-radius: 2px; display: inline-block; }
</style>
