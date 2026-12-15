<script lang="ts">
  import HelpCard from '../components/help/HelpCard.svelte';
  import { app } from '../lib/app.svelte';
  import { core } from '../lib/core.svelte';
  import { field } from '../lib/field.svelte';
  import { newId } from '../lib/profiles';
  import { fmt, fromUnit } from '../lib/units';
  import FieldMap from '../components/FieldMap.svelte';
  import AreaPanel from '../components/AreaPanel.svelte';
  import MarkersPanel from '../components/MarkersPanel.svelte';
  import ExactMove from '../components/ExactMove.svelte';
  import ArmChecklist from '../components/ArmChecklist.svelte';

  let tab = $state<'fly' | 'area' | 'markers'>('fly');
  let selected = $state<string | null>(null);
  let placing = $state(false);
  let pickSpot = $state(false);
  let checklist = $state(false);
  const u = $derived(app.units);
  let takeoffFt = $state(4);

  const s = $derived(core.s);
  const pos = $derived(s && s.position_ok ? { north: s.x_north, east: s.x_east } : null);
  const toTarget = $derived(s && core.target ? Math.hypot(core.target.north - s.x_north, core.target.east - s.x_east) : null);

  // Once connected and on the ground, match the drone's area to the profile.
  let synced = $state(false);
  $effect(() => {
    if (core.connected && !synced) {
      synced = true;
      field.sync();
    }
    if (!core.connected) synced = false;
  });

  function place(p: { north: number; east: number }) {
    if (pickSpot) {
      pickSpot = false;
      const alt = core.target?.altitude ?? s?.altitude ?? 1;
      core.command('goto', { ...p, altitude: alt });
      return;
    }
    placing = false;
    const markers = app.profile?.markers ?? [];
    const id = newId();
    app.updateProfile({ markers: [...markers, { id, name: `Marker ${markers.length + 1}`, kind: 'april', tagId: markers.length, ...p, log: true, led: 'off' }] });
    selected = id;
    tab = 'markers';
  }
  const gauges = $derived(
    s
      ? [
          ['Height', fmt(s.altitude, u)],
          ['Heading', `${Math.round(s.yaw)}°`],
          ['Mode', s.mode || '–'],
          ['North', fmt(s.x_north, u)],
          ['East', fmt(s.x_east, u)],
          ['To target', toTarget == null ? '–' : fmt(toTarget, u)],
        ]
      : [],
  );
</script>

{#if !app.profile}
  <div class="hud empty">
    <h2>Pick a drone first</h2>
    <p class="muted">Choose a saved profile or the practice drone on Home.</p>
    <button class="btn primary" onclick={() => app.go('home')}>Go to Home</button>
  </div>
{:else}
  <div class="fly">
    <div class="mapcol hud keep-dark">
      <FieldMap
        limit={field.limit}
        max={field.max}
        area={field.area}
        markers={app.profile.markers}
        {selected}
        {pos}
        yaw={s?.yaw ?? 0}
        trail={core.trail}
        target={core.target}
        unit={u}
        editable={!field.locked}
        placing={placing || pickSpot}
        onarea={(b) => field.apply(b)}
        onmarker={(id, p) => app.updateProfile({ markers: app.profile!.markers.map((m) => (m.id === id ? { ...m, ...p } : m)) })}
        onpick={(id) => { selected = id; if (id) tab = 'markers'; }}
        onplace={place}
      />
      <div class="maptools">
        <button class="btn hudbtn" disabled={!s?.flying} onclick={() => (app.hud = true)} title={s?.flying ? 'Full-screen camera and instruments' : 'Opens once the drone is flying'}>HUD</button>
      </div>
      {#if s}
        <div class="track">
          <span class="chip live">{pos ? `Live: ${fmt(Math.abs(s.x_north), u)} ${s.x_north >= 0 ? 'N' : 'S'}, ${fmt(Math.abs(s.x_east), u)} ${s.x_east >= 0 ? 'E' : 'W'} of H` : 'Position not known yet'}</span>
          {#if toTarget != null}<span class="chip">{toTarget < 0.15 ? 'On target ✓' : `${fmt(toTarget, u)} from the target`}</span>{/if}
        </div>
      {/if}
      {#if placing || pickSpot}
        <div class="placebar">
          <span>{pickSpot ? 'Click the map where the drone should fly.' : 'Click the map where the marker is in the room.'}</span>
          <button class="btn" onclick={() => { placing = false; pickSpot = false; }}>Cancel</button>
        </div>
      {/if}
    </div>

    <div class="side">
      {#if s}
        <div class="hud gauges">
          {#each gauges as [k, v]}<div><span class="label">{k}</span><b>{v}</b></div>{/each}
        </div>
      {/if}
      <div class="hud panel">
        <div class="seg" role="group" aria-label="Panel">
          <button aria-pressed={tab === 'fly'} onclick={() => (tab = 'fly')}>Fly</button>
          <button aria-pressed={tab === 'area'} onclick={() => (tab = 'area')}>Area</button>
          <button aria-pressed={tab === 'markers'} onclick={() => (tab = 'markers')}>Markers</button>
        </div>
        {#if tab === 'fly'}
          {#if !core.connected}
            <p class="muted">Waiting for the drone… {core.problem}</p>
          {:else if s && !s.armed}
            <button class="btn primary big" onclick={() => (checklist = true)}>Arm (pre-flight checklist)</button>
            <span class="small muted">The motors switch off by themselves if you don't take off within 15 seconds.</span>
          {:else if s && s.armed && !s.flying}
            <div class="row">
              <span class="grow">Take off to</span>
              <input type="number" min="1" max={u === 'ft' ? 40 : 12} step="1" bind:value={takeoffFt} aria-label="Take-off height" /> <span class="muted">{u}</span>
            </div>
            <button class="btn primary big" onclick={() => core.command('takeoff', { altitude: fromUnit(takeoffFt, u) })}>Take off</button>
            <button class="btn" onclick={() => core.command('disarm')}>Motors off</button>
          {:else if s}
            <ExactMove />
            <div class="row">
              <button class="btn grow" onclick={() => (pickSpot = !pickSpot)}>Fly to a spot on the map</button>
              <button class="btn grow" onclick={() => core.command('goto', { north: 0, east: 0, altitude: core.target?.altitude ?? s.altitude })}>Return to start</button>
            </div>
          {/if}
        {:else if tab === 'area'}
          {#if field.teacher && field.classPending && app.profile.classBox}
            <HelpCard compact help={{ level: 'info', what: "This profile's class area is different from the drone's.", why: 'The drone uses its own area. The profile has the one saved for this room.', fix: { label: 'Apply it to the drone', run: () => field.pushClass() }, learn: 'flight-area' }} />
          {/if}
          <AreaPanel area={field.area} limit={field.max} locked={field.locked} teacher={field.teacher} hasOwn={!!field.ownBox}
            onapply={(b) => field.apply(b)} onclear={() => field.clearOwn()} />
        {:else}
          <MarkersPanel bind:selected bind:placing area={field.area} />
        {/if}
      </div>
    </div>
  </div>
  {#if checklist}<ArmChecklist onclose={() => (checklist = false)} />{/if}
{/if}

<style>
  .fly { flex: 1; display: grid; grid-template-columns: minmax(0, 1fr) 340px; gap: 12px; min-height: 0; }
  .mapcol { position: relative; overflow: hidden; min-height: 520px; }
  .maptools { position: absolute; right: 12px; top: 12px; display: flex; gap: 6px; }
  .hudbtn { border-color: var(--cyan); color: var(--cyan); font-family: var(--head); letter-spacing: 1px; }
  .track { position: absolute; left: 12px; bottom: 12px; display: flex; flex-direction: column; gap: 4px; align-items: flex-start; pointer-events: none; }
  .live { background: rgba(5, 11, 20, 0.85); color: var(--orange); }
  .placebar { position: absolute; left: 12px; right: 12px; bottom: 12px; display: flex; align-items: center; gap: 10px; padding: 10px 14px; border-radius: 12px; background: #1e3d66; font-weight: 600; }
  .placebar span { flex: 1; }
  .side { display: flex; flex-direction: column; gap: 12px; min-height: 0; overflow: auto; }
  .gauges { padding: 12px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .gauges div { display: flex; flex-direction: column; padding: 8px; background: var(--well); border-radius: 10px; min-width: 0; }
  .gauges b { font: 700 16px var(--head); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .panel { padding: 12px; display: flex; flex-direction: column; gap: 10px; }
  .big { min-height: 52px; font-size: 16px; }
  .row { display: flex; align-items: center; gap: 6px; }
  .grow { flex: 1; }
  .empty { padding: 28px; max-width: 520px; display: flex; flex-direction: column; gap: 10px; align-items: flex-start; }
</style>
