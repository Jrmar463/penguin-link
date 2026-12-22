<script lang="ts">
  // One port: what is plugged in, its speed, and (for teachers) the rest.
  // Nothing changes on the drone until Save, which is one step in History.
  import { app } from '../../../lib/app.svelte';
  import type { SettingsReply } from '../../../lib/core.svelte';
  import type { Help } from '../../../lib/help';
  import HelpCard from '../../../components/help/HelpCard.svelte';
  import LearnMore from '../../../components/help/LearnMore.svelte';
  import Problems from '../../../components/settings/Problems.svelte';
  import { DEVICES, assign, bpsText, device, movedFrom, portName, wires, type Device, type Edits, type Live, type PortRow } from './model';

  let { row, rows, live, speeds, others, appPort, save }: {
    row: PortRow;
    rows: PortRow[];
    live: Live | null;
    speeds: number[];
    /** Jobs without a friendly name, for the long list. */
    others: Device[];
    /** The app may be talking to the drone through this port. */
    appPort: boolean;
    save: (edits: Edits, label: string) => Promise<SettingsReply>;
  } = $props();

  const teacher = $derived(app.view === 'teacher');
  let picked = $state<string | null>(null);
  let speed = $state<number | null>(null);
  let all = $state(false);
  let sure = $state(false);
  let busy = $state(false);
  let reply = $state<SettingsReply | null>(null);

  const id = $derived(picked ?? row.device.id);
  const dev = $derived(device(id) ?? others.find((o) => o.id === id) ?? row.device);
  const bps = $derived(speed ?? (picked && picked !== row.device.id ? (dev.speed?.bps ?? row.bps) : row.bps));
  const hasSpeed = $derived(id !== 'none' && !dev.autoSpeed);
  const changed = $derived(id !== row.device.id || (hasSpeed && bps !== row.bps));
  const moving = $derived(movedFrom(rows, row.n, id));
  const lookLike = $derived<PortRow>({ ...row, device: dev, bps });
  const lines = $derived(wires(lookLike));
  const options = $derived([...new Set([...speeds, row.bps, bps])].sort((a, b) => a - b));
  const groups = ['Penguin parts', 'Radio and position', 'Video', 'Other'] as const;
  const extra = $derived(all || others.some((o) => o.id === id));

  const risky = $derived<Help | null>(
    appPort && changed
      ? {
          id: 'ports:cut', level: 'warn', what: 'The app may be talking to the drone through this port.',
          why: 'If this change is wrong, the app loses the drone after the restart. Then you need a USB cable to fix it.',
          steps: ['Have a USB cable ready.', ...(row.device.id === 'pi' ? ['If you change the speed, change it on the Pi too (in the mavlink-router file).'] : [])],
          learn: 'link',
        }
      : null,
  );

  function pick(v: string) {
    picked = v;
    speed = null;
    sure = false;
    reply = null;
  }
  function forget() {
    picked = speed = reply = null;
    sure = false;
  }
  async function go() {
    busy = true;
    const edits: Edits = id !== row.device.id ? assign(rows, row.n, id, bps) : { [row.n]: { bps } };
    const what = id === 'none' ? `nothing on ${row.name}` : id !== row.device.id ? `${dev.short} on ${row.name}` : `${row.name} speed ${bpsText(bps)}`;
    reply = await save(edits, `Ports: ${what}`);
    busy = false;
    if (reply.ok) forget();
  }
</script>

<section class="editor" aria-label="Port {row.name}">
  <div class="top">
    <h2>{portName(row)}</h2>
    <span class="small muted mono">{row.uart}{row.tx ? ` · TX ${row.tx}` : ''}{row.rx ? ` · RX ${row.rx}` : ''}</span>
    <span class="grow"></span>
    {#if live}
      <span class="live" class:on={live.rx > 0} class:bad={live.garbled}>
        <span class="ld"></span>{live.garbled ? 'Hears noise' : live.rx > 0 ? `Hearing ${Math.round(live.rx)} bytes a second` : live.tx > 0 ? 'Talking, no answer' : 'Quiet'}
      </span>
    {/if}
  </div>

  {#if !row.canTalk || !row.canListen}
    <p class="small muted">This port only has {row.canTalk ? 'a TX (talk)' : 'an RX (listen)'} pad.</p>
  {/if}

  {#if teacher}
    <div class="fields">
      <label>
        <span>What is plugged in here?</span>
        <select value={id} onchange={(e) => pick(e.currentTarget.value)}>
          <option value="none">Nothing</option>
          {#each groups as g}
            <optgroup label={g}>
              {#each DEVICES.filter((d) => d.group === g) as d}<option value={d.id}>{d.name}</option>{/each}
            </optgroup>
          {/each}
          {#if extra}
            <optgroup label="Every other job">
              {#each others as o}<option value={o.id}>{o.name}</option>{/each}
            </optgroup>
          {/if}
        </select>
      </label>
      {#if hasSpeed}
        <label>
          <span>Speed (baud rate)</span>
          <select value={String(bps)} onchange={(e) => ((speed = Number(e.currentTarget.value)), (sure = false))}>
            {#each options as o}<option value={String(o)}>{bpsText(o)}{o === dev.speed?.bps ? (dev.speed.strict ? ' (the right one)' : ' (usual)') : ''}</option>{/each}
          </select>
        </label>
      {:else if id !== 'none'}
        <p class="auto"><b>Speed</b><br />The drone sets it by itself.</p>
      {/if}
    </div>
    {#if others.length && !extra}<button class="btn ghost more" onclick={() => (all = true)}>Show every job in the list</button>{/if}
  {:else}
    <p class="now"><b>{row.device.name}</b>{hasSpeed ? ` at ${bpsText(row.bps)}` : ''}</p>
  {/if}

  {#if row.options.length}<p class="small muted">Special options on: {row.options.join(', ')}. Change them in All settings.</p>{/if}
  {#if moving.length}<p class="note">It moves here from <b>{moving.map(portName).join(', ')}</b>, which is set to Nothing. Move the wires too.</p>{/if}

  {#if lines.length}
    <ul class="wires" aria-label="Wires">
      {#each lines as w}<li class={w.kind}><b>{w.board}</b> on the board <span aria-hidden="true">→</span><span class="sr">goes to</span> <b>{w.device}</b> on the {dev.short}</li>{/each}
    </ul>
    {#if dev.powerNote}<p class="small muted">{dev.powerNote}</p>{/if}
  {/if}

  {#if risky}
    <HelpCard help={risky} />
    <label class="tick"><input type="checkbox" bind:checked={sure} /> I have a USB cable ready</label>
  {/if}
  {#if reply && !reply.ok}<Problems {reply} onClose={() => (reply = null)} />{/if}
  {#if changed}
    <div class="row">
      <button class="btn primary" disabled={busy || (!!risky && !sure)} onclick={go}>{busy ? 'Saving…' : 'Save this port'}</button>
      <button class="btn ghost" onclick={forget}>Forget it</button>
    </div>
  {/if}
  <div class="row learn">
    <LearnMore id={dev.learn ?? 'port'} />
    <LearnMore id="tx-rx" />
    {#if hasSpeed}<LearnMore id="baud-rate" />{/if}
  </div>
</section>

<style>
  .editor { display: flex; flex-direction: column; gap: 10px; padding: 14px 16px; border-radius: 14px; border: 1px solid var(--ws); background: var(--well); }
  .top { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
  h2 { font-size: 19px; }
  p { margin: 0; }
  .grow { flex: 1; }
  .live { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; color: var(--dim); }
  .ld { width: 9px; height: 9px; border-radius: 50%; background: var(--faint); }
  .live.on .ld { background: var(--green); }
  .live.bad .ld { background: var(--red); }
  .fields { display: flex; gap: 12px; flex-wrap: wrap; }
  .fields label { display: flex; flex-direction: column; gap: 4px; font-weight: 700; font-size: 13px; }
  .fields label:first-child { flex: 1; min-width: 260px; }
  .fields select { min-height: 42px; font-size: 15px; font-weight: 500; width: 100%; }
  .auto { font-size: 13px; color: var(--dim); }
  .more { align-self: flex-start; min-height: 30px; padding: 0; }
  .now { font-size: 16px; }
  .note { padding: 8px 12px; border-radius: 10px; background: var(--panel); border: 1px solid var(--line2); }
  .wires { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(270px, 1fr)); gap: 6px 16px; font-size: 14px; }
  .wires li { padding-left: 24px; position: relative; }
  .wires li::before { content: ''; position: absolute; left: 0; top: 8px; width: 16px; height: 4px; border-radius: 2px; background: var(--c); }
  .talk { --c: var(--cyan); }
  .listen { --c: var(--orange); }
  .power { --c: var(--red); }
  .ground { --c: var(--faint); }
  .row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .learn { gap: 4px 18px; align-items: flex-start; }
  .tick { display: inline-flex; gap: 8px; align-items: center; font-size: 14px; font-weight: 600; }
  .sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
</style>
