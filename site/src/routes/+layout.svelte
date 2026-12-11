<script lang="ts">
	import favicon from '#lib/assets/favicon.svg';
	// the two typefaces, bundled with the site (no requests to Google): Schibsted Grotesk for text, IBM Plex Mono for figures
	import '@fontsource/schibsted-grotesk/400.css';
	import '@fontsource/schibsted-grotesk/500.css';
	import '@fontsource/schibsted-grotesk/600.css';
	import '@fontsource/schibsted-grotesk/700.css';
	import '@fontsource/schibsted-grotesk/800.css';
	import '@fontsource/ibm-plex-mono/400.css';
	import '@fontsource/ibm-plex-mono/500.css';
	import '#lib/tracker/tracker.css';
	import { page } from '$app/state';
	import { SITE_URL } from '#lib/site/viewurl.js';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
	// the scrollbar's width as --sbw, so the masthead can span the window less the scrollbar on every page and its links
	// stay put between reading pages and the full-width ones (design decision HOME-01, 31 Oct 2026; tracker.css)
	$effect(() => {
		const root = document.documentElement;
		const set = () => root.style.setProperty('--sbw', `${Math.max(0, innerWidth - root.clientWidth)}px`);
		const ro = new ResizeObserver(set);
		ro.observe(root);
		set();
		return () => ro.disconnect();
	});

	// A notice on every page when the live data is more than an hour old (design decision, 10 Dec 2026), the same limit
	// as /data/health. It reads the live data feed (/data/now.json) when a page opens and every 5 minutes after, keeps
	// the last figures on the page and says when they are from, and takes itself away when new data arrives. If a check
	// fails, the notice stays as it was; before any check has worked, nothing shows. On a wall-screen view (?kiosk=1) and
	// in a page that another site has framed, where the picture fills the window, it sits along the top edge instead.
	const DELAYED_MINUTES = 60;
	const FEED_CHECK_MS = 5 * 60 * 1000;
	const NZ_CLOCK = new Intl.DateTimeFormat('en-NZ', { timeZone: 'Pacific/Auckland', hour: 'numeric', minute: '2-digit', hour12: true });
	const NZ_DAY = new Intl.DateTimeFormat('en-NZ', { timeZone: 'Pacific/Auckland', weekday: 'short', day: 'numeric', month: 'short' });
	// null: no notice. A string: show the notice, with this as its second sentence (empty if the time can't be read)
	let delayed = $state<string | null>(null);
	let overlay = $state(false);
	// in the browser's full screen only the full-screen element shows, so the notice moves into it for as long as it lasts
	let fsEl = $state.raw<Element | null>(null);
	let statusEl = $state<HTMLElement>();
	let bannerEl = $state<HTMLElement>();

	function figuresFrom(iso: string) {
		const t = Date.parse(iso);
		if (!Number.isFinite(t)) return '';
		const p = Object.fromEntries(NZ_CLOCK.formatToParts(new Date(t)).map((x) => [x.type, x.value]));
		const clock = `${p.hour}:${p.minute} ${String(p.dayPeriod).toLowerCase()}`;
		const day = NZ_DAY.format(t) === NZ_DAY.format(Date.now()) ? '' : ` on ${NZ_DAY.format(t)}`;
		return `The figures shown are from ${clock} NZ time${day}.`;
	}

	$effect(() => {
		let framed = false;
		try { framed = window.top !== window.self; } catch { framed = true; }
		overlay = framed || new URLSearchParams(location.search).get('kiosk') === '1';
		async function check() {
			try {
				const r = await fetch('/data/now.json', { cache: 'no-cache' });
				if (!r.ok) return;
				const f = await r.json();
				delayed = f.status === 'delayed' && Number.isFinite(f.age_minutes) && f.age_minutes >= DELAYED_MINUTES ? figuresFrom(f.time) : null;
			} catch { /* leave the notice as it was */ }
		}
		const seen = () => { if (document.visibilityState === 'visible') check(); };
		check();
		const timer = setInterval(seen, FEED_CHECK_MS);
		document.addEventListener('visibilitychange', seen);
		return () => { clearInterval(timer); document.removeEventListener('visibilitychange', seen); };
	});
	$effect(() => {
		const sync = () => { fsEl = document.fullscreenElement; };
		document.addEventListener('fullscreenchange', sync);
		sync();
		return () => document.removeEventListener('fullscreenchange', sync);
	});
	$effect(() => {
		if (bannerEl) (fsEl ?? statusEl)?.appendChild(bannerEl);
	});
</script>

<svelte:head>
	<!-- favicon.ico for browsers and tools that skip SVG icons (older Safari, link unfurlers); the SVG wins where it
	     works. apple-touch-icon.png (180 px, on white: iOS fills transparency with black) for Add to Home Screen.
	     Both made from favicon.svg; see docs/architecture.md -->
	<link rel="icon" href="/favicon.ico" sizes="32x32" />
	<link rel="icon" href={favicon} type="image/svg+xml" />
	<link rel="apple-touch-icon" href="/apple-touch-icon.png" />
	<!-- one address per page for search engines: elenz.co.nz, never www. or workers.dev, and no view settings -->
	<link rel="canonical" href={SITE_URL + page.url.pathname} />
</svelte:head>

<!-- the status region is always on the page and only its contents come and go, so screen readers announce the change -->
<div role="status" bind:this={statusEl}>
	{#if delayed !== null}
		<div class="delay-banner" class:overlay={overlay || !!fsEl} bind:this={bannerEl}>
			<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M12 3 2 21h20L12 3Z M12 10v5 M12 18v.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" /></svg>
						<div class="delay-text">
			<p><strong>Live data is delayed.</strong>{#if delayed}{' '}{delayed}{/if}</p>
				<details>
					<summary>More info</summary>
					<p>Our live data feed from the Electricity Authority has stopped updating. Everything earlier, including history and records, can be used as usual. Until it is fixed, <a href="https://www.em6.co.nz" target="_blank" rel="noopener">em6</a> has live figures.</p>
				</details>
			</div>
		</div>
	{/if}
</div>

{@render children()}

<style>
	.delay-banner { display: flex; align-items: flex-start; justify-content: center; gap: 8px; padding: max(8px, env(safe-area-inset-top, 0px)) 14px 8px;
		background: var(--warn-bg); color: var(--warn-ink); border-bottom: 1px solid var(--line); font-size: 0.85rem; line-height: 1.35; }
		/* clicks pass through to the page's own buttons (Exit full screen sits at the top right); the side padding keeps the words clear of them */
	.delay-banner.overlay { position: fixed; top: 0; left: 0; right: 0; z-index: 300; pointer-events: none; padding-left: 60px; padding-right: 60px; }
	.delay-banner svg { flex: none; }
	.delay-banner p { margin: 0; }
	.delay-banner svg { margin-top: 1px; }
	.delay-text { min-width: 0; display: flex; flex-wrap: wrap; align-items: baseline; column-gap: 8px; }
	.delay-banner details[open] { flex-basis: 100%; }
	.delay-banner summary { display: inline-block; cursor: pointer; font-weight: 600; text-decoration: underline; padding: 2px 0; }
	.delay-banner details p { margin: 4px 0 0; }
	.delay-banner a { color: inherit; text-decoration: underline; }
	.delay-banner summary:focus-visible, .delay-banner a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
	/* the strip on wall screens and in full screen lets clicks through to the page; the dropdown still opens */
	.delay-banner.overlay details { pointer-events: auto; }
</style>
