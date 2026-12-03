<script lang="ts">
	// A chart, table or image with a caption and its data source (in the ⓘ beside the caption, as on the tracker). The
	// caption sits inside the figure's card, above the chart, as its title, so the chart's words read apart from the
	// article's (design decision, 3 Dec 2026).
	//   <Figure caption="Haywards price, 9 August 2021" source="EMI final energy prices">…chart…</Figure>
	// `caption` is the chart's title (bold); `note` is an optional line under it saying what to read it with (plain).
	import type { Snippet } from 'svelte';
	import InfoTip from '#lib/site/InfoTip.svelte';
	let { caption = '', note = '', source = '', wide = false, children }: { caption?: string; note?: string; source?: string; wide?: boolean; children: Snippet } = $props();
</script>

<figure class:wide>
	{#if caption || source}
		<figcaption>
			{#if caption}<span><b>{caption}</b>{#if note}<span class="f-note">{note}</span>{/if}</span>{/if}
			{#if source}<InfoTip label="Source">Source: {source}</InfoTip>{/if}
		</figcaption>
	{/if}
	<div class="f-body">{@render children()}</div>
</figure>

<style>
	figure { margin: 14px 0 20px; background: var(--surface); border: 1px solid var(--line); border-radius: 4px; padding: 12px; display: grid; gap: 10px; min-width: 0; }
	.f-body { overflow-x: auto; min-width: 0; }
	figcaption { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; font-size: 0.82rem; font-weight: 400; line-height: 1.4; color: var(--ink); padding-bottom: 8px; border-bottom: 1px solid var(--line); }
	figcaption > span { max-width: 74ch; padding-top: 3px; }
	figcaption b { font-weight: 600; }
	.f-note { display: block; margin-top: 2px; color: var(--ink-2); }
</style>
