<script lang="ts">
	// A reference table on a method page, closed until asked for (design decision, 3 Dec 2026): the page reads in words,
	// and the button says what the table holds ("Show the factor for every source"). Status tables and "How far to
	// trust it" stay open (style guide, Tables). A native <details> styled like Calculations, so it works without
	// JavaScript.
	import type { Snippet } from 'svelte';
	let { label, children }: { label: string; children: Snippet } = $props();
</script>

<details class="calc table-toggle">
	<summary>
		<svg width="12" height="12" viewBox="0 0 16 16" aria-hidden="true"><path d="m3 6 5 5 5-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" /></svg>
		<span class="to-show">Show {label}</span><span class="to-hide">Hide {label}</span>
	</summary>
	<div class="calc-body">{@render children()}</div>
</details>
