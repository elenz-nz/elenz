<script lang="ts">
	// How to use the site, moved from About so that page can stay an overview (team review DOC-01, 2 Nov 2026). The
	// tracker's How to panels are one line each and link here (test reports GRP-06, CHT-13): keep them in step.
	import Preview from '#lib/site/Preview.svelte';
	import Shot from '#lib/methods/Shot.svelte';
	const DESC = 'How to use Elenz: every control on the tracker, Now, Records and the two dashboards, and the live data feed for Home Assistant.';
	// the live data feed's Home Assistant example (#feed); kept here as a string, since Svelte reads {{ }} as its own
	const HA = `rest:
  - resource: https://elenz.co.nz/data/now.json
    scan_interval: 300
    sensor:
      - name: NZ renewable share
        unique_id: elenz_nz_renewable_pct
        value_template: "{{ value_json.nz.renewable_pct }}"
        availability: "{{ value_json.nz.renewable_pct is not none }}"
        unit_of_measurement: "%"
        state_class: measurement
      - name: NZ grid emissions
        unique_id: elenz_nz_emissions
        value_template: "{{ value_json.nz.emissions_g_per_kwh }}"
        availability: "{{ value_json.nz.emissions_g_per_kwh is not none }}"
        unit_of_measurement: "g/kWh"
        state_class: measurement
      - name: North Island wholesale price
        unique_id: elenz_ni_price
        value_template: "{{ value_json.ni.price_nzd_per_mwh }}"
        availability: "{{ value_json.ni.price_nzd_per_mwh is not none }}"
        unit_of_measurement: "NZD/MWh"
        state_class: measurement
      - name: HVDC northward
        unique_id: elenz_hvdc_northward
        value_template: "{{ value_json.hvdc.northward_mw }}"
        unit_of_measurement: "MW"
        device_class: power
        state_class: measurement`;
	// Copy for the example: the text is long to select on a phone. Failing the clipboard, the example is selected for the
	// phone's own Copy.
	let copied = $state(false);
	let haPre = $state<HTMLElement>();
	async function copyHa() {
		try {
			await navigator.clipboard.writeText(HA);
			copied = true;
			setTimeout(() => (copied = false), 2000);
		} catch {
			const r = document.createRange();
			if (haPre) { r.selectNodeContents(haPre); getSelection()?.removeAllRanges(); getSelection()?.addRange(r); }
		}
	}
</script>

<svelte:head>
	<title>Guide to using the tracker · ELENZ</title>
	<meta name="description" content={DESC} />
	<Preview title="Using Elenz" description={DESC} path="/guide" />
</svelte:head>

<main class="mt-page" aria-labelledby="mt-h">
	<header class="mt-head">
		<p class="mt-kicker">Elenz</p>
		<h1 id="mt-h">Using Elenz</h1>
		<p class="mt-lede">Everything you can do on the site, page by page. The ⓘ beside any chart or card says what it shows; this page covers how to move around.</p>
	</header>

	<div class="mt-body">
		<h2 id="generation">Tracker: Generation</h2>
		<p>The How to panel beside the charts has a short version of this.</p>
		<Shot name="tracker-pin" alt="The Generation tab on 7 days with a time pinned: the Pinned chip in the bar, a line through the chart, and the list showing that time." caption="A pinned time: the chip in the bar, the line on the chart, and the list beside it showing that moment." />
		<dl>
			<dt>Live, History or Delayed</dt>
			<dd>The button at the end of the tabs line says what you’re looking at: the live week, history, or live data that has fallen behind. Select it for the time of the newest data and where it comes from. The Now page has the same button.</dd>
			<dt>Read a time</dt>
			<dd>Hover a chart, or touch and slide on a phone. The list beside the charts shows every source at that time.</dd>
			<dt>Pin it</dt>
			<dd>Click a chart to hold the time line there. The bar then shows “Pinned” and the time; select it, click the line again or press Escape to let go. On a phone the line stays where your finger lifts; tap it again to let go. While a line is pinned, ← → move it one point (Shift: further), and Home and End jump to the ends. The pin is the anchor: it stays when you change the grouping, region or chart type, and a range button opens the new range around it, still pinned (a pinned day opened on 1D shows that whole day instead). The ‹ › arrows step away from it, and it lets go once it leaves the chart. Share can mark the pinned time.</dd>
			<dt>Move through history</dt>
			<dd>Range, interval and region are in the bar at the top. The ‹ › arrows beside the date, on the generation chart, or Page Up and Page Down step back and forward by the range. The date opens a calendar: select the month name to jump to another year, then pick a day. Latest comes back to now, or moves a zoomed stretch to the newest data.</dd>
			<dt>Move through time</dt>
			<dd>Drag the window on the slider under the chart and the charts move with it. The slider is eight times as long as the window, whichever range or zoom you’re on, so it covers 8 days on 1D, 8 months on 30D and 8 years on 1Y; on All it covers the whole history. The range buttons set how much the window shows. Select a spot on the slider to go straight there. To go further, pick a date: it sits in the middle of the slider, and Latest takes you back to its end. The small picture in it is total generation.</dd>
			<dt>Zoom in</dt>
			<dd>Drag across any chart to zoom into that stretch; every chart follows. The arrow beside 1D picks the last 3, 6 or 12 hours. While zoomed, the calendar also shows the time the stretch ends: select it, then pick the hour and the minutes, to move the stretch so it ends then (NZ time), or the ‹ › arrows step by the zoom’s length. Hover over the date for the time it ends. Reset zoom in the bar, or Escape twice, shows the whole range again, and choosing another range while zoomed opens that range around what you zoomed into.</dd>
		</dl>
		<Shot name="tracker-zoom" alt="A drag across the generation chart, with the stretch being zoomed into shaded." caption="Drag across any chart to zoom into that stretch." />
		<dl>
			<dt>Break it down</dt>
			<dd>Select a name in the list to go from a fuel to its plants and their grid connections; ‹ Back above the list, or the browser’s Back, steps out. The menu above the generation chart groups it other ways: by site, hydro scheme, owner, flexibility, renewable vs fossil, inverter vs synchronous. MW/% switches to shares.</dd>
			<dt>Compare sources</dt>
			<dd>The two chart buttons beside MW/% switch between stacked areas and lines, one per source, so plants or fuels can be compared on one scale: drill into a fuel or choose By site, then hide what you don’t need. Up to eight lines get their own colours, chosen to stay distinguishable with colour-blindness. $ Price draws the island prices over the chart on a right axis (spike-proof: linear to about $100, compressed above).</dd>
			<dt>Spot the estimates</dt>
			<dd>Embedded solar and other embedded generation are calculated estimates, so both are hatched and marked “est.” in the list. On the demand chart, the dashed line is With embedded generation, grid demand with both layers added back.</dd>
			<dt>Hide and show</dt>
			<dd>Select a colour square to hide that layer; the address keeps what’s hidden, so a shared link shows the same. Double-click it, Shift+click it or press and hold it to show only that one (again to show everything); All and None above the list do the rest. In long lists, type in Filter (it also finds a plant by its other names, such as Taranaki Combined Cycle for Stratford), and select a fuel heading to fold its plants. A plant's own view lists its other names and, where its metered history counts something different from the dispatch data, says what.</dd>
			<dt>Open more charts</dt>
			<dd>The charts under generation (price, renewable share, demand, HVDC, emissions) start folded to one line each, showing their value at the time line or for the whole range. Select a title to open that chart, and again to fold it.</dd>
			<dt>Enlarge, share, download</dt>
			<dd>The corner button on each chart enlarges it, and ⓘ beside its title says what it shows and how it’s made. Share copies a link to this view, live or for the dates shown; Download gives the charts as a picture or the data as a spreadsheet file. The address always holds the whole view, so it can be bookmarked.</dd>
		</dl>

		<div class="shots3">
			<Shot name="tracker-plants" alt="The list showing wind plants, with a back link, a filter box and colour squares." caption="A fuel’s plants in the list." />
			<Shot name="tracker-controls" alt="The How to panel: a line on what it covers, then a short list of what you can do." caption="The How to panel." />
			<Shot name="tracker-phone" alt="The Generation tab on a phone: region, range and interval over the chart." caption="The same tab on a phone." />
		</div>

		<h2 id="prices">Tracker: Prices</h2>
		<dl>
			<dt>Read and pin</dt>
			<dd>As on Generation: hover or touch to read a time, click to pin it, ← → to move a pinned line.</dd>
			<dt>Move through time</dt>
			<dd>Drag the window on the slider under the price chart. The range buttons set how much it shows. To go further, pick a date: it sits in the middle of the slider.</dd>
			<dt>Zoom in</dt>
			<dd>From 1D to 30D, drag across any chart to zoom into that stretch, or pick the last 3, 6 or 12 hours from the arrow beside 1D. Reset zoom, Escape or a range button goes back. 1Y and ALL show each period’s range of prices rather than every half-hour, so they don’t zoom.</dd>
			<dt>Nodes and scales</dt>
			<dd>Select a node’s colour square in the list to hide or show its line. The menu beside the price chart’s title changes its scale (Spike-proof, Capped or Linear); on long ranges, choose the island whose price range is shown.</dd>
		</dl>

		<Shot name="prices-range" alt="The price range chart on 1Y: each day’s lowest to highest price, with the Haywards and Benmore buttons above it." caption="On 1Y and ALL, each period’s range of prices, for Haywards or Benmore." />

		<h2 id="reset">Back to the default charts</h2>
		<p>The tracker remembers your last region, range, interval and chart settings in this browser. Reset, on the tabs line of either tab (an arrow on a phone), clears them, once you’ve confirmed.</p>

		<h2 id="now">Now</h2>
		<dl>
			<dt>Why is the price high?</dt>
			<dd>The button in the wholesale price tile opens the price explainer: whether the price is usual for the time of week, and what is different when it isn’t. The button lights up when there’s something to see.</dd>
			<dt>Every generator right now</dt>
			<dd>Select a column heading to sort by it, and again to reverse it. On a computer, Shift-click another heading to sort within it, such as island then MW. On a phone, use the Sort and Then menus. Filter by fuel, island or owner, or type a plant’s name; each plant links to its history on the tracker, and the Plant pages link above the list opens the list of plants, each with its own page. The address keeps these settings, so a view can be linked.</dd>
			<dt>Keep screen on</dt>
			<dd>Stops your screen going to sleep while the page is open, for leaving it up on a spare display.</dd>
		</dl>

		<Shot name="now-generators" alt="Every generator right now, sorted by island and then by MW." caption="Sorted by island, then MW." />

		<h2 id="records">Records</h2>
		<Shot name="records-list" alt="Heading for a record: tiles for records that could fall soon, with a Show all button." caption="Heading for a record, at the top of the page." />
		<dl>
			<dt>The lists</dt>
			<dd>Heading for a record and New and provisional sit at the top. Under them, All-time records has the region picker and the period buttons, from a <a href="/methods#trading-period">trading period</a> to a year; Milestones and By month show New Zealand and each island side by side, and By month’s TP and Day buttons switch between trading periods and whole days. Point at a row to light up the same record in each region’s card, and click to hold it.</dd>
			<dt>A record’s page</dt>
			<dd>Hover a chart to read it, and click to pin a point: the pin stays while you hover elsewhere, so two points can be compared. Click it again or press Escape to let go. Drag across a chart to zoom in; Reset zoom goes back.</dd>
			<dt>Share and Download</dt>
			<dd>Share sends the record’s link (on a phone, with its image), and Download saves the image in the page’s light or dark colours.</dd>
		</dl>

		<Shot name="record-compare" alt="How the record grew, with a pinned point and its tooltip beside a second point under the pointer." caption="A pinned point, in the accent colour, beside the point under the pointer." />

		<h2 id="dashboard">Dashboard</h2>
		<p>The <a href="/dashboard">dashboard</a> shows one or two large live values and up to four small ones over a background, for a wall screen, a spare tablet or a phone. Its figures are the Now page’s, updated every 5 minutes.</p>
		<Shot name="dashboard" alt="The dashboard: two large values and four small ones over the Horizon background, with the Layout, Background and Values settings under it." caption="The dashboard with its settings open." />
		<dl>
			<dt>Customise it</dt>
			<dd>Customise shows or hides the settings under the screen. In Layout, choose how many large and small values to show, and Simple (the numbers alone) or Detailed (the time, and a line under each value). In Background, pick a scene or a plain colour; the last dot mixes any colour.</dd>
			<dt>Pick the values</dt>
			<dd>In Values, select one to choose another, from System, Prices, By fuel, Groupings, Plants or Fun facts. Groupings has the tracker’s ways of grouping generation: renewable vs fossil, inverter vs synchronous, flexibility, thermal, each owner and each hydro scheme. Some then offer a region (NZ, NI, SI) or how to show them: MW, % of generation or % of capacity.</dd>
			<dt>Keep it and share it</dt>
			<dd>This browser keeps your layout. Copy link to this layout gives an address that opens it anywhere, or bookmark the page.</dd>
			<dt>Put it on a wall screen</dt>
			<dd>Copy wall-screen link gives the screen alone, with no buttons: open it in the wall screen’s browser and turn on that browser’s full screen (F11 on most computers). On the page itself, Full screen does the same; the X in the corner leaves it, and fades after 3 seconds. Keep screen on stops the display sleeping while the page is open; with a wall-screen link, set the device’s own screen timeout instead.</dd>
			<dt id="dashboard-embed">Show it inside another page</dt>
			<dd>The dashboard and the power landscape can be shown inside another page or app, such as a Home Assistant dashboard. Copy the wall-screen link and paste it as the page’s address: in Home Assistant, add a Webpage card and paste it as the URL. The link carries the layout, so it shows the same values wherever it opens. For the figures as Home Assistant sensors, use the <a href="#feed">live data feed</a>.</dd>
		</dl>

		<h2 id="landscape">Power landscape</h2>
		<p>The <a href="/landscape">power landscape</a> is New Zealand’s electricity for kids: a storybook landscape where the turbines turn with the wind, the river runs with hydro, the sun hides behind cloud as embedded solar drops and the chimneys smoke when gas and coal are running. Everything in the picture follows the live data.</p>
		<Shot name="landscape" alt="The power landscape: wind turbines on a ridge, a hydro dam and river, a geothermal station, solar panels and a town, with the mode buttons above it." caption="The power landscape on Right now." />
		<dl>
			<dt>Right now, Replay 24 h, Play with dials</dt>
			<dd>Right now shows the latest data. Replay 24 h plays the last day back: Pause stops it, the slider moves through it, and A day in sets how long the day takes, 1, 3 or 10 minutes. Play with dials hands the picture over: move the sliders under it and watch the scene change.</dd>
			<dt>The dials behind the scene</dt>
			<dd>Under the picture, each part of the scene has its dial and its value. On Play with dials they become sliders, just under the picture, which shrinks so the picture and the sliders fit on the screen together.</dd>
			<dt>Picture options</dt>
			<dd>Picture options opens a list of switches: Place names, Numbers, Pop-up cards (the little notes about what’s happening) and Birds, each ticked while it’s on, and Low motion, which slows everything down. In full screen, the ☰ button in the corner has the same switches.</dd>
			<dt>Keep screen on</dt>
			<dd>Stops the display sleeping while the page is open, as on Now and the dashboard; with a wall-screen link, set the device’s own screen timeout instead.</dd>
			<dt>Share and wall screens</dt>
			<dd>Share copies a link to this view (the mode, what’s on the picture and the replay speed), or a wall-screen link that shows the picture alone. A wall-screen link on Replay 24 h plays the day again each time it ends. This browser keeps your view too.</dd>
		</dl>

		<h3 id="landscape-dials">What each dial changes</h3>
		<p>Each dial runs from its minimum to its maximum, worked out from the live data; the picture changes as it moves.</p>
		<div class="tbl">
			<table>
				<thead><tr><th>Dial</th><th>What it changes in the picture</th><th>Minimum and maximum</th></tr></thead>
				<tbody>
					<tr><td>Wind</td><td>How fast the turbines turn, how fast the clouds drift and how much the grass sways. In a strong wind the birds start to struggle, and near the maximum the kererū is blown away; the tūī rides back downwind faster.</td><td>No wind to 1,270 MW, about the most the wind farms reach.</td></tr>
					<tr><td>Hydro</td><td>How fast and wide the river runs, and the spray at the dam.</td><td>1,400–4,600 MW, the range hydro output really moves in.</td></tr>
					<tr><td>Geothermal</td><td>How much steam rises from the station, steady day and night.</td><td>Halfway at 900 MW and full at 1,180 MW: always a healthy plume, with none only if the stations stop.</td></tr>
					<tr><td>Cloud cover</td><td>How many clouds there are, how grey they are, and how bright the sun is.</td><td>Clear sky to overcast, from embedded solar against what a clear sky would give at that time of day. The last daytime value holds overnight.</td></tr>
					<tr><td>Time of day</td><td>Where the sun or moon is, the colour of the sky and the lit windows. House lights go out one by one from 9:30 pm, leaving one window lit by 1 am.</td><td>NZ clock time; the sun’s height is worked out for the middle of New Zealand.</td></tr>
					<tr><td>Solar</td><td>The shine on the solar farm’s panels and on the house roofs.</td><td>None to 1,360 MW of grid-connected and embedded solar together; the farm and the roofs each follow their own part.</td></tr>
					<tr><td>Gas and coal</td><td>Smoke from the chimneys, with none at the minimum.</td><td>30 MW or less (the small plants that never stop) to 600 MW.</td></tr>
					<tr><td>Battery</td><td>The arrow and sparks, running in while the batteries charge and out while they discharge.</td><td>Left: charging at full power. Middle: resting. Right: discharging at full power.</td></tr>
					<tr><td>Season</td><td>Snow, the braided river and the lake level; spring flowers, brown summer paddocks, autumn leaves, Matariki in winter and Christmas lights in December.</td><td>Summer, autumn, winter, spring or December, from the date.</td></tr>
				</tbody>
			</table>
		</div>

		<h2 id="feed">Live data feed</h2>
		<p>The newest 5-minute figures, as a small file for Home Assistant and other apps that check a web address on a timer: <a href="https://elenz.co.nz/data/now.json" rel="external"><code>https://elenz.co.nz/data/now.json</code></a>. Its figures are the Now page’s. It’s free and needs no key.</p>
		<dl>
			<dt>Add it to Home Assistant</dt>
			<dd>Paste the example below into your <code>configuration.yaml</code> and restart Home Assistant, then add the new sensors to a dashboard. Change the names, or add sensors for any figure in the table further down, using its path (such as <code>value_json.si.fuels_mw.hydro</code>). New to this? The step-by-step guide under the example walks through it.</dd>
			<dt>How often to check</dt>
			<dd>New figures arrive every 5 minutes, about 2 minutes after each 5-minute mark, so check every 5 minutes (<code>scan_interval: 300</code>). Checking more often won’t bring them sooner.</dd>
			<dt>When a figure is missing</dt>
			<dd>A figure we can’t work out is <code>null</code>. The renewable share, emissions and the inverter and synchronous shares need the embedded solar estimate, so they are <code>null</code> when it isn’t available. The <code>availability</code> lines in the example then show the sensor as unavailable rather than as an error. <code>status</code> reads <code>delayed</code> once the newest figures are more than 15 minutes old.</dd>
			<dt>Credit</dt>
			<dd>The figures come from the Electricity Authority’s data under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. If you show them to other people, such as on a public page or in an app, include the line in <code>credit</code>. For your own dashboard, nothing more is needed.</dd>
		</dl>
		<div class="ha">
			<button type="button" class="ha-copy js-only" onclick={copyHa}>{copied ? 'Copied' : 'Copy'}</button>
			<pre class="formula" aria-label="Home Assistant example" bind:this={haPre}><code>{HA}</code></pre>
		</div>

		<p id="feed-example">Our full example has 15 sensors and a ready-made dashboard in Elenz’s fuel colours, with gauges, a tile for each fuel and 24-hour graphs: <a href="/guide/home-assistant/elenz.yaml" download>download the sensors (<code>elenz.yaml</code>)</a> and <a href="/guide/home-assistant/elenz-dashboard.yaml" download>the dashboard (<code>elenz-dashboard.yaml</code>)</a>. Each file says at the top how to use it, and the steps are under Using the full example, below.</p>

		<details class="fold" id="feed-steps">
			<summary>Step by step: adding it to Home Assistant</summary>
			<ol>
				<li><strong>Get a file editor.</strong> In Home Assistant, open Settings → Apps (called Add-ons in older versions), find File editor in the store and install it. Turn on Show in sidebar, then Start.</li>
				<li><strong>Open <code>configuration.yaml</code>.</strong> In File editor, click the folder icon and pick it. Leave the lines already there as they are.</li>
				<li><strong>Look for a line starting <code>rest:</code></strong> at the far left. If there is one, paste the example’s lines from <code>- resource:</code> down under it instead of adding a second <code>rest:</code>.</li>
				<li><strong>Paste the example at the end.</strong> Click after the last line and press Enter. The editor may indent the new line, so press Backspace until the cursor sits at the left edge, then paste. <code>rest:</code> should line up with <code>default_config:</code>. Save.</li>
				<li><strong>Check the configuration.</strong> Open Developer tools (in the sidebar or under Settings), then the YAML tab, and click Check configuration. It should say the configuration won’t prevent Home Assistant from starting. If it shows an error, see the troubleshooting list below before going on.</li>
				<li><strong>Restart Home Assistant.</strong> On the same tab, click Restart. New sensors need a full restart; reloading isn’t enough.</li>
				<li><strong>Find the sensors.</strong> Open Settings → Devices &amp; services → Entities and search for a word in their names, such as “renewable” or “price”. Their figures appear within a minute or two.</li>
				<li><strong>Put them on a dashboard.</strong> Open a dashboard, click the pencil, then Add card → Entities and pick them. On the newer automatic Overview page, which has no Add card, use the pencil → Favorite entities → Add favorite instead.</li>
				<li><strong>Tidy the decimals (optional).</strong> MW figures may show as “3,275.00”. Click a sensor, then the cog, and set Display precision to whole numbers.</li>
			</ol>
			<p>If your <code>configuration.yaml</code> has <code>packages: !include_dir_named packages</code> under <code>homeassistant:</code>, you can save the example as a file of its own instead, such as <code>packages/elenz.yaml</code>, and leave <code>configuration.yaml</code> alone. Then check the configuration and restart as above.</p>
		</details>

		<details class="fold" id="feed-full">
			<summary>Using the full example</summary>
			<ol>
				<li><strong>Install ApexCharts card.</strong> The dashboard’s three graphs use it; everything else is Home Assistant’s own cards. In HACS, search for ApexCharts Card, download it, then reload the page. Without HACS, see <a href="https://github.com/RomRider/apexcharts-card">its own instructions</a>.</li>
				<li><strong>Add the sensors.</strong> If your <code>configuration.yaml</code> loads a packages folder, save <code>elenz.yaml</code> there; otherwise paste it at the end of <code>configuration.yaml</code> as in the steps above. It includes the four sensors in the short example, so use it instead of that example, not as well. Check the configuration and restart.</li>
				<li><strong>Make the dashboard.</strong> Open Settings → Dashboards → Add dashboard → New dashboard from scratch and give it a name. Open it, click the pencil, then the three dots → Raw configuration editor. Replace everything there with <code>elenz-dashboard.yaml</code> and save.</li>
				<li><strong>Give it a day.</strong> The gauges and tiles fill in straight away; the graphs build up as Home Assistant records the sensors, so they’re full after 24 hours.</li>
			</ol>
		</details>

		<details class="fold" id="feed-troubleshooting">
			<summary>If it doesn’t work</summary>
			<dl>
				<dt>“'rest' is an invalid option for 'homeassistant'”</dt>
				<dd>The example was pasted indented, under <code>homeassistant:</code>. Move it so <code>rest:</code> starts at the left edge, with the lines under it indented as in the example.</dd>
				<dt>Another error when checking the configuration</dt>
				<dd>The error names a line number. Look there for a tab instead of spaces, a line out of step with the ones around it, or a second <code>rest:</code> (keep one and put both sets of sensors under it). Don’t restart until the check passes; Home Assistant keeps running on the old configuration meanwhile.</dd>
				<dt>Every sensor reads Unknown</dt>
				<dd>Home Assistant isn’t getting the feed. Open Settings → System → Logs and search for “rest”: the message says why. “Status 404” means the address in <code>resource:</code> is wrong; a timeout or “cannot connect” means Home Assistant can’t reach elenz.co.nz, often because of an ad blocker or DNS filter on your network.</dd>
				<dt>Only renewable share and emissions are unavailable</dt>
				<dd>The embedded solar estimate isn’t available for the newest figures, so those figures are <code>null</code> (see When a figure is missing, above). They come back on their own.</dd>
				<dt>Every sensor is unavailable, or <code>status</code> reads delayed</dt>
				<dd>Our data is late. The <a href="/now">Now</a> page shows whether the newest figures are delayed; the sensors catch up when it does.</dd>
				<dt>The dashboard’s graphs say “Custom element doesn’t exist: apexcharts-card”</dt>
				<dd>ApexCharts card isn’t installed yet, or the page needs reloading after installing it.</dd>
				<dt>A sensor doesn’t show up in a search</dt>
				<dd>Search for a word in its name, not “Elenz”: “north” finds North Island wholesale price.</dd>
			</dl>
		</details>

		<h3 id="feed-fields">What’s in it</h3>
		<p>Every region (<code>nz</code>, <code>ni</code>, <code>si</code>) has the same figures; only the islands have a price. MW are whole numbers, percentages have one decimal place.</p>
		<div class="tbl">
			<table>
				<thead><tr><th>Field</th><th>What it is</th></tr></thead>
				<tbody>
					<tr><td><code>time</code></td><td>When the 5-minute interval began, NZ time with its offset (<code>+13:00</code> in daylight saving time).</td></tr>
					<tr><td><code>status</code>, <code>age_minutes</code></td><td><code>live</code>, or <code>delayed</code> once the figures are more than 15 minutes old; and how many minutes old they are.</td></tr>
					<tr><td><code>generation_mw</code></td><td>All generation, including embedded solar, other embedded generation and battery discharge.</td></tr>
					<tr><td><code>demand_mw</code></td><td><a href="/methods/demand">Grid demand</a>: the electricity taken from the national grid.</td></tr>
					<tr><td><code>renewable_pct</code></td><td>The <a href="/methods/groupings">renewable share</a> of generation (battery discharge left out).</td></tr>
					<tr><td><code>inverter_pct</code>, <code>synchronous_pct</code></td><td>Shares of generation: <a href="/methods/groupings">inverter-based</a> (wind, solar and battery discharge) and synchronous (everything else).</td></tr>
					<tr><td><code>emissions_g_per_kwh</code></td><td><a href="/methods/emissions">Emissions intensity</a> of generation, in grams of CO₂e a kilowatt-hour.</td></tr>
					<tr><td><code>price_nzd_per_mwh</code></td><td>The island’s wholesale price, in dollars a megawatt-hour: Haywards for the North Island, Benmore for the South.</td></tr>
					<tr><td><code>fuels_mw</code></td><td>Generation by fuel: <code>hydro</code>, <code>geothermal</code>, <code>wind</code>, <code>solar_grid</code>, <code>solar_embedded</code> (a calculated estimate), <code>other_embedded</code> (estimated), <code>bioenergy</code>, <code>waste_heat</code>, <code>gas</code>, <code>coal_gas_rankine</code> (Huntly’s Rankine units), <code>diesel</code> and <code>battery</code> (discharge).</td></tr>
					<tr><td><code>prices_nzd_per_mwh</code></td><td>Wholesale prices at the six nodes on the Prices tab, north to south: Ōtāhuhu, Whakamaru, Haywards, Benmore, Islington and Invercargill.</td></tr>
					<tr><td><code>hvdc</code></td><td>The HVDC link between the islands: <code>mw</code> and <code>direction</code> (<code>north</code>, <code>south</code> or <code>none</code>), and <code>northward_mw</code>, negative when power flows south.</td></tr>
					<tr><td><code>version</code></td><td>The feed’s version. We add new fields as the site grows but don’t rename or remove any; a change that would break a sensor gets a new version number.</td></tr>
				</tbody>
			</table>
		</div>

		<h2 id="everywhere">Everywhere</h2>
		<dl>
			<dt>Light and dark</dt>
			<dd>The button at the top of each page switches between them; the site remembers your choice in this browser.</dd>
			<dt>Something looks wrong?</dt>
			<dd>Report a problem, at the foot of every page, starts an email with the page’s address filled in.</dd>
		</dl>
	</div>
</main>

<style>
	.fold { margin: 12px 0; border: 1px solid var(--line); border-radius: 6px; padding: 0 14px; background: var(--surface); }
	.fold summary { cursor: pointer; font-weight: 600; padding: 10px 0; color: var(--accent); }
	.fold[open] summary { border-bottom: 1px solid var(--line); margin-bottom: 8px; }
	.fold ol { padding-left: 1.3em; margin: 8px 0; }
	.fold li { margin: 6px 0; }
	.fold dl { margin: 8px 0; }
	.ha { position: relative; min-width: 0; max-width: 100%; }
	.ha pre { max-width: 100%; }
	.ha-copy { position: absolute; top: 8px; right: 8px; font: inherit; font-size: 0.8rem; font-weight: 600; min-height: 32px; padding: 0 12px; border-radius: 4px; border: 1px solid var(--accent); background: var(--surface); color: var(--accent); cursor: pointer; }
	.ha-copy:hover { background: var(--accent-soft); }
	pre.formula { white-space: pre; }
	pre.formula code { background: none; padding: 0; border: 0; font-size: inherit; }
	.shots3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; align-items: start; }
	@media (max-width: 640px) { .shots3 { grid-template-columns: minmax(0, 1fr); max-width: 300px; } }
</style>
