<script lang="ts">
  import HelpCard from './help/HelpCard.svelte';
  import { app } from '../lib/app.svelte';
  import { PRESETS_FT, presetBox, within } from '../lib/area';
  import type { Box } from '../lib/core.svelte';
  import { fromSpeed, fromUnit, toSpeed, toUnit, snap } from '../lib/units';
  import { prefs } from '../lib/prefs.svelte';

  let {
    area,
    limit,
    locked,
    teacher,
    hasOwn,
    onapply,
    onclear,
  }: {
    area: Box;
    limit: Box;
    locked: boolean;
    teacher: boolean;
    hasOwn: boolean;
    onapply: (b: Box) => void;
    onclear: () => void;
  } = $props();

  const u = $derived(app.units);
  const step = $derived(u === 'ft' ? 1 : 0.25);
  const dims = $derived([
    { key: 'w', label: 'Width (side to side)', val: 2 * area.half_width_east, max: 2 * limit.half_width_east, hint: 'East to west, centred on the take-off spot.' },
    { key: 'l', label: 'Length (front to back)', val: 2 * area.half_width_north, max: 2 * limit.half_width_north, hint: 'North to south, centred on the take-off spot.' },
    { key: 'h', label: 'Ceiling (how high)', val: area.max_altitude, max: limit.max_altitude, hint: 'Leave room under lights and beams.' },
  ]);
  const show = (m: number) => Number(toUnit(m, u).toFixed(u === 'ft' ? 0 : 2));

  function set(key: string, v: number) {
    if (!Number.isFinite(v) || v <= 0) return;
    const m = snap(fromUnit(v, u), u);
    const b = { ...area };
    if (key === 'w') b.half_width_east = m / 2;
    if (key === 'l') b.half_width_north = m / 2;
    if (key === 'h') b.max_altitude = Math.max(m, b.min_altitude + 0.3);
    onapply(within(b, limit));
  }
  function setSpeed(v: number) {
    if (Number.isFinite(v) && v > 0) onapply(within({ ...area, max_speed: fromSpeed(v, prefs.p.speed) }, limit));
  }
</script>

<div class="area">
  <div class="row">
    <b class="grow">{teacher ? 'Class flight area (the limit)' : 'My flight area'}</b>
    <div class="seg units" role="group" aria-label="Units">
      <button aria-pressed={u === 'ft'} onclick={() => prefs.set({ length: 'ft' })}>ft</button>
      <button aria-pressed={u === 'm'} onclick={() => prefs.set({ length: 'm' })}>m</button>
    </div>
  </div>
  {#if locked}
    <HelpCard compact help={{ level: 'info', what: 'Locked while the drone is flying.', why: 'Changing the area in the air could suddenly put the drone outside it.', steps: ['Land first, then change the area.'], learn: 'flight-area' }} />
  {/if}
  {#each dims as d (d.key)}
    <div class="dim">
      <div class="row">
        <span class="grow lbl">{d.label}</span>
        <input type="number" min={step} max={show(d.max)} {step} value={show(d.val)} disabled={locked}
          onchange={(e) => set(d.key, +(e.target as HTMLInputElement).value)} aria-label="{d.label} in {u}" />
        <span class="muted">{u}</span>
      </div>
      <input type="range" min={step} max={show(d.max)} {step} value={show(d.val)} disabled={locked}
        onchange={(e) => set(d.key, +(e.target as HTMLInputElement).value)} aria-label="{d.label} slider" />
      <span class="small muted">{d.hint}</span>
    </div>
  {/each}
  {#if teacher}
    <div class="row">
      <span class="grow lbl">Top speed</span>
      <input type="number" min="0.1" step="0.1" value={Number(toSpeed(area.max_speed, prefs.p.speed).toFixed(1))} disabled={locked}
        onchange={(e) => setSpeed(+(e.target as HTMLInputElement).value)} aria-label="Top speed" />
      <span class="muted">{prefs.p.speed}</span>
    </div>
    <div class="presets">
      {#each PRESETS_FT as p}
        <button class="pill" disabled={locked} onclick={() => onapply(within(presetBox(p, area.max_speed), limit))}>{p.label}</button>
      {/each}
    </div>
    <span class="small muted">The most any lesson can set is 40 × 40 × 40 ft. Students can only make their own area smaller than this one.</span>
  {:else}
    <div class="presets">
      {#if hasOwn}<button class="pill" disabled={locked} onclick={onclear}>Use the whole class area</button>{/if}
    </div>
    <span class="small muted">You can make your area smaller than your teacher's (the orange dashed box), never bigger. Drag the white handles on the map, too.</span>
    <button class="pill bigger" onclick={() => app.setView('teacher')}>Need a bigger area? Teacher view sets the limit, up to 40 × 40 × 40 ft</button>
  {/if}
</div>

<style>
  .area { display: flex; flex-direction: column; gap: 10px; }
  .row { display: flex; align-items: center; gap: 8px; }
  .grow { flex: 1; }
  .lbl { font-weight: 700; }
  .dim { display: flex; flex-direction: column; gap: 3px; }
  .units { width: 90px; }
  .presets { display: flex; gap: 6px; flex-wrap: wrap; }
  .bigger { align-self: flex-start; color: #ff9a4d; border-color: #ff9a4d; text-align: left; padding: 6px 10px; }
  .pill { min-height: 32px; padding: 0 10px; border-radius: 999px; border: 1px solid var(--line2); background: var(--panel); font-weight: 700; font-size: 12px; }
</style>
