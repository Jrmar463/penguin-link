<script lang="ts">
  // HUD: full-screen camera with instruments, opened once the drone is up.
  // STOP, Land and Return to start are always pinned at the bottom.
  import { app } from '../lib/app.svelte';
  import { core } from '../lib/core.svelte';
  import { field } from '../lib/field.svelte';
  import { fmt } from '../lib/units';
  import { doing } from '../lib/words';
  import FieldMap from '../components/FieldMap.svelte';
  import ExactMove from '../components/ExactMove.svelte';

  let pilot = $state<'rc' | 'laptop' | 'auto'>(core.s?.radio_required ? 'rc' : 'laptop');
  let bigMap = $state(false);
  let mover = $state<ReturnType<typeof ExactMove> | null>(null);
  let stopHint = $state(false);
  let hintTimer: ReturnType<typeof setTimeout>;
  const s = $derived(core.s);
  const u = $derived(app.units);
  const heading = $derived(Math.round(s?.yaw ?? 0));
  const ticks = $derived.by(() => {
    const out: { x: number; label: string; major: boolean }[] = [];
    for (let d = -60; d <= 60; d += 10) {
      const h = (((heading + d) % 360) + 360) % 360;
      const r = Math.round(h / 10) * 10;
      const names: Record<number, string> = { 0: 'N', 90: 'E', 180: 'S', 270: 'W' };
      out.push({ x: 200 + (d - (h - r)) * 3, label: names[r % 360] ?? String(r % 360).padStart(3, '0'), major: r % 30 === 0 });
    }
    return out;
  });
  const ceiling = $derived(field.area.max_altitude);
  const hFrac = $derived(s ? Math.min(1, s.altitude / Math.max(ceiling, 0.1)) : 0);

  async function stop() {
    await core.command('stop');
    stopHint = true;
    clearTimeout(hintTimer);
    hintTimer = setTimeout(() => (stopHint = false), 3000);
  }
  function onkey(e: KeyboardEvent) {
    const t = e.target as HTMLElement;
    if (t.tagName === 'INPUT' || t.tagName === 'SELECT' || t.tagName === 'TEXTAREA') return;
    if (e.code === 'Space') {
      e.preventDefault();
      stop();
    } else if (e.key === 'Escape') {
      app.hud = false;
    } else if (pilot === 'laptop' && !e.repeat && /^[wasdqerf]$/i.test(e.key)) {
      mover?.key(e.key.toLowerCase());
    }
  }
</script>

<svelte:window onkeydown={onkey} />

<div class="hudview keep-dark" role="dialog" aria-label="HUD view">
  <!-- camera stand-in: artificial horizon until the Pi camera stream lands -->
  <div class="cam">
    <div class="horizon" style="transform: rotate({-(s?.roll ?? 0)}deg) translateY({(s?.pitch ?? 0) * 4}px)"></div>
    <svg class="reticle" viewBox="-50 -20 100 40" aria-hidden="true"><path d="M-40 0h25l5 8 5-8h25" /></svg>
    <span class="camnote">Camera not connected. The Pi camera stream comes in a later build.</span>
  </div>

  <svg class="tape" viewBox="0 0 400 44" aria-label="Heading {heading} degrees">
    {#each ticks as t}
      <line x1={t.x} x2={t.x} y1="0" y2={t.major ? 14 : 8} />
      {#if t.major && Math.abs(t.x - 200) > 20}<text x={t.x} y="27">{t.label}</text>{/if}
    {/each}
    <rect x="178" y="30" width="44" height="14" rx="3" /><text x="200" y="41" class="hd">{heading}°</text>
  </svg>

  <div class="alt" aria-label="Height">
    <span class="label">HEIGHT</span>
    <div class="col"><div class="ceil" title="Ceiling"></div><div class="fill" style="height: {hFrac * 100}%"></div></div>
    <b>{s ? fmt(s.altitude, u) : '–'}</b>
    <span class="small muted">ceiling {fmt(ceiling, u)}</span>
  </div>

  <div class="topleft">
    <button class="btn" onclick={() => (app.hud = false)}>‹ Exit HUD</button>
    <span class="chip">{doing(s)}</span>
    {#if s}<span class="chip">Battery {s.battery_percent ?? '–'}% · {s.battery_voltage.toFixed(1)} V</span><span class="chip">{s.mode}</span>{/if}
    {#if s?.practice}<span class="chip">Practice drone</span>{/if}
  </div>

  <div class="pilot hud">
    <div class="seg" role="group" aria-label="Who's flying">
      <button aria-pressed={pilot === 'rc'} onclick={() => (pilot = 'rc')}>Controller</button>
      <button aria-pressed={pilot === 'laptop'} onclick={() => (pilot = 'laptop')}>Laptop</button>
      <button aria-pressed={pilot === 'auto'} onclick={() => (pilot = 'auto')}>Autonomous</button>
    </div>
    {#if pilot === 'rc'}
      <p><b>Flying with the radio.</b> Change flight modes with the switch on the radio. The app shows what the drone is doing; STOP still works.</p>
      <span class="muted">Flight mode now: <b>{s?.mode ?? '–'}</b></span>
      {#if s?.no_controller}<span class="warn">This drone is set up with no radio controller.</span>{/if}
    {:else if pilot === 'laptop'}
      <ExactMove bind:this={mover} compact />
    {:else}
      <p><b>No program running.</b> Programs you write in Code run here, with their steps shown live. Coming in a later build.</p>
    {/if}
  </div>

  <div class="map hud" class:big={bigMap}>
    <FieldMap limit={field.limit} area={field.area} markers={app.profile?.markers ?? []} pos={s ? { north: s.x_north, east: s.x_east } : null}
      yaw={s?.yaw ?? 0} trail={core.trail} target={core.target} unit={u} compact={!bigMap} />
    <button class="btn mapbtn" onclick={() => (bigMap = !bigMap)}>{bigMap ? 'Smaller map' : 'Bigger map'}</button>
  </div>

  {#if core.note}<div class="note warn">{core.note.text}</div>{/if}

  <footer>
    <span class="keys">Space = Stop and hover · twice = Land · Esc = exit HUD (keeps flying){pilot === 'laptop' ? ' · W A S D move, Q E turn, R F up/down' : ''}</span>
    <button class="btn" onclick={() => core.command('goto', { north: 0, east: 0, altitude: core.target?.altitude ?? s?.altitude ?? 1 })}>Return to start</button>
    <button class="btn land" onclick={() => core.command('land')}>Land</button>
    <button class="stop" onclick={stop}>STOP <small>{stopHint ? 'again to land' : 'hover'}</small></button>
  </footer>
</div>

<style>
  .hudview { position: fixed; inset: 0; z-index: 40; background: #02060c; color: var(--text); overflow: hidden; --ws: var(--cyan); }
  .cam { position: absolute; inset: 0; overflow: hidden; background: radial-gradient(ellipse at center, #0c1f36 0%, #030a14 75%); }
  .horizon { position: absolute; left: -50%; right: -50%; top: 50%; height: 200%; background: linear-gradient(#1a2a1a, #0d160d); border-top: 2px solid rgba(63, 224, 255, 0.6); transform-origin: 50% 0; opacity: 0.55; transition: transform 0.2s; }
  .reticle { position: absolute; left: 50%; top: 50%; width: 220px; transform: translate(-50%, -50%); fill: none; stroke: var(--cyan); stroke-width: 2; }
  .camnote { position: absolute; left: 50%; top: 70px; transform: translateX(-50%); padding: 6px 12px; border-radius: 8px; background: rgba(5, 11, 20, 0.75); color: var(--dim); font-size: 13px; }
  .tape { position: absolute; left: 50%; top: 10px; width: 420px; transform: translateX(-50%); stroke: var(--cyan); fill: var(--cyan); }
  .tape text { stroke: none; font: 700 12px var(--head); text-anchor: middle; }
  .tape rect { fill: #06101e; stroke: var(--cyan); }
  .tape .hd { fill: #fff; }
  .alt { position: absolute; right: 18px; top: 70px; display: flex; flex-direction: column; align-items: center; gap: 6px; padding: 10px; border-radius: 12px; background: rgba(5, 11, 20, 0.75); }
  .alt .col { position: relative; width: 16px; height: 200px; border: 1px solid var(--cyan); border-radius: 8px; overflow: hidden; }
  .alt .fill { position: absolute; bottom: 0; left: 0; right: 0; background: var(--cyan); opacity: 0.7; }
  .alt .ceil { position: absolute; top: 0; left: 0; right: 0; height: 3px; background: #ff9a4d; }
  .alt b { font: 700 18px var(--head); }
  .topleft { position: absolute; left: 16px; top: 12px; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; max-width: calc(50% - 230px); }
  .pilot { position: absolute; left: 16px; bottom: 96px; width: 380px; padding: 12px; display: flex; flex-direction: column; gap: 10px; background: rgba(16, 36, 61, 0.92); }
  .pilot p { margin: 0; }
  .map { position: absolute; right: 16px; bottom: 96px; width: 300px; height: 240px; overflow: hidden; transition: all 0.2s; }
  .map.big { width: calc(56vw / var(--zoom, 1)); height: calc(100vh / var(--zoom, 1) - 250px); }
  .mapbtn { position: absolute; right: 8px; top: 8px; min-height: 30px; font-size: 12px; }
  .note { position: absolute; left: 50%; bottom: 100px; transform: translateX(-50%); }
  footer { position: absolute; left: 0; right: 0; bottom: 0; height: 84px; display: flex; align-items: center; gap: 10px; padding: 0 16px; background: rgba(6, 16, 30, 0.95); border-top: 1px solid var(--line); }
  .keys { flex: 1; color: var(--dim); font-size: 13px; }
  footer .btn { min-height: 56px; font-size: 16px; padding: 0 20px; }
  .stop { min-height: 64px; min-width: 200px; border-radius: 14px; border: 2px solid #ff9a9a; background: #d92d2d; color: #fff; font: 700 26px var(--head); letter-spacing: 2px; }
  .stop small { font: 600 13px Inter, sans-serif; letter-spacing: 0; }
</style>
