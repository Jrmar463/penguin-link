<script lang="ts">
  import { app } from '../lib/app.svelte';
  import { core } from '../lib/core.svelte';
  import { fmt } from '../lib/units';
  import { doing } from '../lib/words';
  import { helpForError } from '../lib/help';
  import HelpCard from './help/HelpCard.svelte';
  import { connect } from '../lib/connect.svelte';

  const s = $derived(core.s);
  const u = $derived(app.units);
  let stopHint = $state(false);
  let hintTimer: ReturnType<typeof setTimeout>;

  async function stop() {
    await core.command('stop');
    stopHint = true;
    clearTimeout(hintTimer);
    hintTimer = setTimeout(() => (stopHint = false), 3000);
  }
  const battColor = $derived(!s || s.battery_percent == null ? 'var(--faint)' : s.battery_percent > 40 ? 'var(--green)' : s.battery_percent > 20 ? 'var(--amber)' : 'var(--red)');
</script>

<aside aria-label="Live drone">
  <div class="top">
    <h2>Live drone</h2>
    {#if core.connected && core.noDrone}
      <span class="state">{doing(s)}</span>
      <span class="small muted">{s?.link?.status === 'identified' ? `Found ${s.link.board?.name ?? 'a board'}, but Penguin Link can't fly it yet.` : s?.link?.auto ? 'Plug in the flight controller with USB and it connects by itself.' : 'Pick a drone to connect.'}</span>
      <button class="btn" onclick={() => (connect.open = true)}>{s?.link?.status === 'identified' ? 'See why' : 'Connect a drone'}</button>
    {:else if core.connected && s}
      <span class="state">{doing(s)}</span>
      <div class="tags">
        {#if s.practice}<span class="chip">Practice drone</span>{/if}
        <span class="chip" title={s.no_controller ? 'No radio controller set up: smaller area and slower speed.' : 'The teacher radio can take over at any time.'}>
          {s.no_controller ? 'No controller mode' : 'Radio controller'}
        </span>
      </div>
      <div class="grid">
        <div><span class="label">Battery</span><b style="color: {battColor}">{s.battery_percent ?? '–'}%</b><span class="small muted">{s.battery_voltage.toFixed(1)} V</span></div>
        <div><span class="label">Height</span><b>{fmt(s.altitude, u)}</b></div>
        <div><span class="label">From start</span><b>{fmt(Math.hypot(s.x_north, s.x_east), u)}</b></div>
        <div><span class="label">Heading</span><b>{Math.round(s.yaw)}°</b></div>
      </div>
      <div class="bar"><span style="width: {s.battery_percent ?? 0}%; background: {battColor}"></span></div>
      {#if s.flying}
        <button class="btn hudbtn" onclick={() => (app.hud = true)}>Open HUD view</button>
      {/if}
    {:else if core.status === 'connecting' || core.status === 'lost'}
      <span class="state warnc">{core.status === 'lost' ? 'Connection lost. Reconnecting…' : 'Connecting…'}</span>
      {#if core.problem}<span class="small muted">{core.problem}</span>{/if}
    {:else}
      <span class="muted">No drone yet. Pick one on Home.</span>
      {#if app.screen !== 'home'}<button class="btn" onclick={() => app.go('home')}>Go to Home</button>{/if}
    {/if}

    {#if core.note}
      <HelpCard help={helpForError(core.note.text)} compact onclose={() => (core.note = null)} />
    {/if}

    {#if s?.events?.length}
      <div class="events">
        <span class="label">Safety log</span>
        {#each s.events.slice().reverse() as e}
          <span class="small">{new Date(e.t * 1000).toLocaleTimeString()} · {e.text}</span>
        {/each}
      </div>
    {/if}
  </div>

  <div class="pinned">
    <button class="stop" onclick={stop} disabled={!core.connected} title="Stop and hover. Press again within 3 seconds to land.">
      STOP
      <small>{stopHint ? 'Press again to land' : 'Stop and hover'}</small>
    </button>
    <button class="btn land" onclick={() => core.command('land')} disabled={!core.connected}>Land</button>
  </div>
</aside>

<style>
  aside { width: 280px; border-left: 1px solid var(--line); background: var(--rail); display: flex; flex-direction: column; }
  .top { flex: 1; overflow: auto; padding: 16px; display: flex; flex-direction: column; gap: 10px; }
  h2 { font-size: 18px; }
  .state { font-size: 16px; font-weight: 800; color: var(--cyan); }
  .warnc { color: var(--amber); }
  .tags { display: flex; gap: 6px; flex-wrap: wrap; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .grid div { display: flex; flex-direction: column; padding: 8px; border-radius: 10px; background: var(--well); }
  .grid b { font: 700 18px var(--head); }
  .bar { height: 6px; border-radius: 3px; background: var(--well); overflow: hidden; }
  .bar span { display: block; height: 100%; }
  .hudbtn { border-color: var(--cyan); color: var(--cyan); }
  .events { display: flex; flex-direction: column; gap: 4px; padding: 10px; border-radius: 10px; background: var(--well); }
  .pinned { padding: 12px 16px 16px; border-top: 1px solid var(--line); display: flex; flex-direction: column; gap: 8px; }
  .stop { min-height: 72px; border-radius: 14px; border: 2px solid #ff9a9a; background: #d92d2d; color: #fff; font: 700 26px var(--head); letter-spacing: 2px; display: flex; flex-direction: column; align-items: center; justify-content: center; }
  .stop small { font: 600 12px Inter, sans-serif; letter-spacing: 0; }
  .stop:hover:not(:disabled) { background: #f03a3a; }
</style>
