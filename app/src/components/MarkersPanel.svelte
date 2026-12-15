<script lang="ts">
  import HelpCard from './help/HelpCard.svelte';
  import { app } from '../lib/app.svelte';
  import { core } from '../lib/core.svelte';
  import type { Marker, MarkerKind } from '../lib/profiles';
  import { fromUnit, toUnit, snap, fmt } from '../lib/units';

  let {
    selected = $bindable(null),
    placing = $bindable(false),
    area,
  }: { selected: string | null; placing: boolean; area: { half_width_north: number; half_width_east: number } } = $props();

  const u = $derived(app.units);
  const markers = $derived(app.profile?.markers ?? []);
  const sel = $derived(markers.find((m) => m.id === selected) ?? null);
  const IMAGES = ['Penguin logo', 'Fire symbol', 'Water drop', 'Landing H', 'Package'];
  const COLORS = [['Red', '#FF4D4D'], ['Orange', '#FF9A4D'], ['Yellow', '#FFE14D'], ['Green', '#5BE37D'], ['Blue', '#4DA3FF']];
  const LEDS = ['off', 'red', 'orange', 'yellow', 'green', 'blue', 'white'];
  const KINDS: [MarkerKind, string][] = [['april', 'AprilTag'], ['image', 'Trained image'], ['color', 'Colour']];

  function update(id: string, change: Partial<Marker>) {
    app.updateProfile({ markers: markers.map((m) => (m.id === id ? { ...m, ...change } : m)) });
  }
  function remove(id: string) {
    app.updateProfile({ markers: markers.filter((m) => m.id !== id) });
    selected = null;
  }
  const outside = (m: Marker) => Math.abs(m.north) > area.half_width_north || Math.abs(m.east) > area.half_width_east;
  const kindText = (m: Marker) => (m.kind === 'april' ? `AprilTag ${m.tagId ?? '?'}` : m.kind === 'image' ? m.image ?? 'Image' : 'Colour');
  const where = (m: Marker) => `${fmt(Math.abs(m.north), u)} ${m.north >= 0 ? 'N' : 'S'}, ${fmt(Math.abs(m.east), u)} ${m.east >= 0 ? 'E' : 'W'}`;
  async function flyTo(m: Marker) {
    const s = core.s;
    if (s) await core.command('goto', { north: m.north, east: m.east, altitude: core.target?.altitude ?? s.altitude });
  }
</script>

<div class="markers">
  <button class="add" onclick={() => (placing = !placing)}>{placing ? 'Click the map where the marker is… (cancel)' : '+ Add a marker on the map'}</button>
  {#each markers as m (m.id)}
    <button class="rowbtn" class:on={selected === m.id} onclick={() => (selected = selected === m.id ? null : m.id)}>
      <span class="ico" style="background: {m.kind === 'color' ? m.color : m.kind === 'image' ? '#B79BFF' : '#EAF3FF'}">{m.kind === 'april' ? m.tagId : m.kind === 'image' ? 'IMG' : ''}</span>
      <span class="txt"><b>{m.name}</b><span class="small muted">{kindText(m)} · {where(m)}</span></span>
      {#if outside(m)}<span class="badge">outside</span>{/if}
    </button>
  {/each}
  {#if sel}
    <div class="edit">
      <b>Edit marker: {sel.name}</b>
      <div class="seg" role="group" aria-label="Marker type">
        {#each KINDS as [k, label]}<button aria-pressed={sel.kind === k} onclick={() => update(sel.id, { kind: k })}>{label}</button>{/each}
      </div>
      <label class="field"><span class="label">Name (used in missions, code and the log)</span>
        <input value={sel.name} maxlength="40" onchange={(e) => update(sel.id, { name: (e.target as HTMLInputElement).value.trim() || sel.name })} /></label>
      {#if sel.kind === 'image'}
        <label class="field"><span class="label">Image the camera looks for</span>
          <select value={sel.image ?? IMAGES[0]} onchange={(e) => update(sel.id, { image: (e.target as HTMLSelectElement).value })}>
            {#each IMAGES as im}<option>{im}</option>{/each}
          </select></label>
        <span class="small muted">Images come from "Teach the camera" (coming in a later build).</span>
      {:else if sel.kind === 'color'}
        <div class="row"><span class="label grow">Marker colour</span>
          {#each COLORS as [n, c]}<button class="sw" class:on={sel.color === c} style="background: {c}" aria-label={n} onclick={() => update(sel.id, { color: c })}></button>{/each}
        </div>
      {/if}
      <div class="trio">
        {#if sel.kind === 'april'}
          <label class="field"><span class="label">AprilTag ID</span>
            <input type="number" min="0" max="586" value={sel.tagId ?? 0} onchange={(e) => update(sel.id, { tagId: Math.max(0, Math.round(+(e.target as HTMLInputElement).value)) })} /></label>
        {/if}
        <label class="field"><span class="label">East ({u})</span>
          <input type="number" step={u === 'ft' ? 1 : 0.25} value={Number(toUnit(sel.east, u).toFixed(2))} onchange={(e) => update(sel.id, { east: snap(fromUnit(+(e.target as HTMLInputElement).value, u), u) })} /></label>
        <label class="field"><span class="label">North ({u})</span>
          <input type="number" step={u === 'ft' ? 1 : 0.25} value={Number(toUnit(sel.north, u).toFixed(2))} onchange={(e) => update(sel.id, { north: snap(fromUnit(+(e.target as HTMLInputElement).value, u), u) })} /></label>
      </div>
      <label class="row toggle"><input type="checkbox" checked={sel.log} onchange={(e) => update(sel.id, { log: (e.target as HTMLInputElement).checked })} /> Log it when the camera sees it</label>
      <label class="row"><span class="grow">When seen, set LEDs to</span>
        <select value={sel.led} onchange={(e) => update(sel.id, { led: (e.target as HTMLSelectElement).value })}>
          {#each LEDS as l}<option>{l}</option>{/each}
        </select></label>
      {#if outside(sel)}
        <HelpCard compact help={{ level: 'warn', what: `${sel.name} is outside the flight area.`, why: "The drone stops at the edge, so it can't reach this marker.", steps: ['Drag the marker inside the dashed area.', 'Or ask your teacher to make the area bigger.'], learn: 'flight-area' }} />
      {/if}
      <div class="row">
        <button class="btn danger" onclick={() => remove(sel.id)}>Remove</button>
        <div class="grow"></div>
        {#if core.s?.flying}<button class="btn" onclick={() => flyTo(sel)} disabled={outside(sel)}>Fly to it</button>{/if}
        <button class="btn primary" onclick={() => (selected = null)}>Done</button>
      </div>
      <span class="small muted">Tip: measure from the take-off spot. Drag markers on the map; they snap to the grid.</span>
    </div>
  {/if}
</div>

<style>
  .markers { display: flex; flex-direction: column; gap: 8px; }
  .add { min-height: 42px; border-radius: 10px; border: 2px dashed var(--link); background: var(--panel); color: var(--link); font-weight: 700; }
  .rowbtn { display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 10px; border: 1px solid var(--line); background: var(--well); text-align: left; }
  .rowbtn.on { border-color: var(--cyan); }
  .ico { width: 30px; height: 30px; border-radius: 6px; display: grid; place-items: center; color: #06101e; font: 800 12px var(--head); flex: none; }
  .txt { display: flex; flex-direction: column; flex: 1; min-width: 0; }
  .badge { font-size: 11px; font-weight: 800; color: var(--amber); }
  .edit { display: flex; flex-direction: column; gap: 12px; padding: 14px; border-radius: 12px; background: var(--well); }
  .field { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
  .field input, .field select { width: 100%; }
  .trio { display: grid; grid-template-columns: repeat(auto-fit, minmax(80px, 1fr)); gap: 10px; }
  .row { display: flex; align-items: center; gap: 8px; }
  .grow { flex: 1; }
  .toggle input { width: 18px; min-height: 0; accent-color: var(--cyan); }
  .sw { width: 26px; height: 26px; border-radius: 50%; border: 2px solid transparent; }
  .sw.on { border-color: #fff; }
</style>
