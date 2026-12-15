<script lang="ts">
  // Exact live commands: "forward 5 ft", "turn 90°". Students measure the
  // real move with a tape and compare, to learn (and calibrate) the drone.
  import { app } from '../lib/app.svelte';
  import { core } from '../lib/core.svelte';
  import { calibrationError, moveTarget, type MoveKind } from '../lib/moves';
  import { fromUnit, toUnit } from '../lib/units';

  let { compact = false }: { compact?: boolean } = $props();
  const u = $derived(app.units);
  let dist = $state(app.units === 'ft' ? 5 : 1.5);
  let turnBy = $state(90);
  let last = $state<null | { kind: MoveKind; commanded: number; from: { n: number; e: number } }>(null);
  let tape = $state<number | null>(null);

  const flying = $derived(!!core.s?.flying);
  async function go(kind: MoveKind) {
    const s = core.s;
    if (!s) return;
    const from = core.target ?? { north: s.x_north, east: s.x_east, altitude: s.altitude };
    const m = fromUnit(dist, u);
    const r = await core.command('goto', moveTarget(from, kind, m, s.yaw));
    if (r.ok && kind !== 'up' && kind !== 'down') {
      last = { kind, commanded: m, from: { n: s.x_north, e: s.x_east } };
      tape = null;
    }
  }
  const turn = (deg: number) => core.command('turn', { degrees: deg, relative: true });

  // How far the drone itself thinks it went since the last move started.
  const moved = $derived(last && core.s ? Math.hypot(core.s.x_north - last.from.n, core.s.x_east - last.from.e) : 0);
  const err = $derived(last && tape ? calibrationError(last.commanded, fromUnit(tape, u)) : null);
  export function key(k: string) {
    const map: Record<string, () => void> = {
      w: () => go('forward'), s: () => go('back'), a: () => go('left'), d: () => go('right'),
      r: () => go('up'), f: () => go('down'), q: () => turn(-turnBy), e: () => turn(turnBy),
    };
    map[k]?.();
  }
</script>

<div class="exact">
  <div class="row">
    <span class="label grow">Each press moves</span>
    <input type="number" min="0.5" max={u === 'ft' ? 20 : 6} step={u === 'ft' ? 1 : 0.25} bind:value={dist} aria-label="Distance per move" />
    <span class="muted">{u}</span>
    <span class="label">Turn</span>
    <input type="number" min="5" max="180" step="5" bind:value={turnBy} aria-label="Degrees per turn" />
    <span class="muted">°</span>
  </div>
  <div class="pad">
    <button class="btn" onclick={() => turn(-turnBy)} disabled={!flying} title="Q">⟲ {turnBy}°</button>
    <button class="btn" onclick={() => go('forward')} disabled={!flying} title="W">▲ Forward</button>
    <button class="btn" onclick={() => turn(turnBy)} disabled={!flying} title="E">{turnBy}° ⟳</button>
    <button class="btn" onclick={() => go('left')} disabled={!flying} title="A">◀ Left</button>
    <button class="btn" onclick={() => go('back')} disabled={!flying} title="S">▼ Back</button>
    <button class="btn" onclick={() => go('right')} disabled={!flying} title="D">Right ▶</button>
    <button class="btn" onclick={() => go('up')} disabled={!flying} title="R">▲ Up</button>
    <button class="btn" onclick={() => core.command('hold')} disabled={!flying}>Hover here</button>
    <button class="btn" onclick={() => go('down')} disabled={!flying} title="F">▼ Down</button>
  </div>
  {#if !compact}<span class="small muted">Keys in the HUD: W A S D to move, Q E to turn, R F for up and down.</span>{/if}
  {#if last}
    <div class="measure">
      <span class="label">Measure it</span>
      <span>You asked for <b>{last.kind} {Number(toUnit(last.commanded, u).toFixed(1))} {u}</b>. The drone thinks it went <b>{Number(toUnit(moved, u).toFixed(1))} {u}</b>.</span>
      <label class="row">Tape measure says <input type="number" min="0" step="0.1" bind:value={tape} aria-label="Tape measure distance" /> {u}</label>
      {#if err !== null}
        <span class={Math.abs(err) <= 5 ? 'good' : 'bad'}>
          {Math.abs(err) <= 5 ? `Within ${Math.abs(err)}%. Nice and accurate!` : `Off by ${err}%. The flow sensor may need its scale fixed.`}
        </span>
        {#if Math.abs(err) > 5}<span class="small muted">{app.view === 'teacher' ? 'Teacher: try 3 moves, then fix the flow scale in Setup › Sensors.' : 'Tell your teacher the number. Try two more moves to be sure.'}</span>{/if}
      {/if}
    </div>
  {/if}
</div>

<style>
  .exact { display: flex; flex-direction: column; gap: 8px; }
  .row { display: flex; align-items: center; gap: 6px; }
  .row input { width: 62px; }
  .grow { flex: 1; }
  .pad { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
  .pad .btn { padding: 0 6px; font-size: 13px; }
  .measure { display: flex; flex-direction: column; gap: 6px; padding: 10px; border-radius: 10px; background: var(--well); border: 1px solid var(--line); font-size: 13px; }
  .good { color: var(--green); font-weight: 700; }
  .bad { color: var(--amber); font-weight: 700; }
</style>
