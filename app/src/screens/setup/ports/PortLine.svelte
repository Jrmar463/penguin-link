<script lang="ts">
  // One line of the list: a port, what is plugged in, its speed, and whether it
  // is talking. Opened, it shows the wires and the help for that one part.
  // Nothing changes on the drone until Save, which is one step in History.
  import { app } from '../../../lib/app.svelte';
  import type { SettingsReply } from '../../../lib/core.svelte';
  import type { Help } from '../../../lib/help';
  import HelpCard from '../../../components/help/HelpCard.svelte';
  import LearnMore from '../../../components/help/LearnMore.svelte';
  import Problems from '../../../components/settings/Problems.svelte';
  import Connection from './Connection.svelte';
  import { DEVICES, assign, bpsText, device, movedFrom, portName, wires, type Device, type Edits, type Live, type PortCheck, type PortRow } from './model';

  let { row, rows, live, checks, open, ontoggle, speeds, others, appPort, save }: {
    row: PortRow;
    rows: PortRow[];
    live: Live | null;
    /** What looks wrong here. Shown even when the line is closed. */
    checks: PortCheck[];
    open: boolean;
    ontoggle: () => void;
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
  const shown = $derived(open || changed);
  // A check about two ports is told once, on the first of them.
  const here = $derived(checks.filter((c) => c.ports[0] === row.n));
  const trouble = $derived(checks.some((c) => c.level !== 'info'));
  const WHERE = { talk: 'The drone talks', listen: 'The drone listens', power: 'Power', ground: 'Ground' };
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

  const status = $derived.by(() => {
    if (trouble) return { c: 'look', text: 'Needs a look' };
    if (row.waiting) return { c: 'wait', text: 'Restart to use' };
    if (row.device.id === 'none') return { c: '', text: 'Free' };
    if (!live) return { c: '', text: '' };
    return live.rx > 0 ? { c: 'on', text: 'Talking' } : { c: '', text: 'Quiet' };
  });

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

<div class="line" class:shown class:trouble>
  <div class="head">
    <div class="name"><b>{row.name}</b><span class="small muted">{row.label || row.uart}</span></div>
    {#if teacher}
      <select class="part" aria-label="What is plugged into {row.name}" value={id} onchange={(e) => pick(e.currentTarget.value)}>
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
    {:else}
      <span class="part" class:muted={id === 'none'}>{row.device.short}</span>
    {/if}
    {#if hasSpeed && teacher}
      <select class="speed" aria-label="Speed of {row.name}" value={String(bps)} onchange={(e) => ((speed = Number(e.currentTarget.value)), (sure = false))}>
        {#each options as o}<option value={String(o)}>{bpsText(o)}{o === dev.speed?.bps ? (dev.speed.strict ? ' (right)' : ' (usual)') : ''}</option>{/each}
      </select>
    {:else}
      <span class="speed small muted">{id === 'none' ? '' : hasSpeed ? bpsText(row.bps) : 'Sets itself'}</span>
    {/if}
    <span class="status small {status.c}">{#if status.text}<span class="ld"></span>{status.text}{/if}</span>
    <button class="btn ghost toggle" aria-expanded={shown} aria-label="{shown ? 'Hide' : 'Show'} wires and help for {row.name}" disabled={changed} onclick={ontoggle}>{shown ? 'Hide' : id === 'none' ? 'More' : 'Wires'} <span aria-hidden="true">{shown ? '▴' : '▾'}</span></button>
  </div>

  {#if here.length}
    <div class="checks">{#each here as c (c.id)}<HelpCard help={c} compact={c.level === 'info'} />{/each}</div>
  {/if}
  {#if shown}
  <div class="body">
  {#if !row.canTalk || !row.canListen}
    <p class="small muted">This port only has {row.canTalk ? 'a TX (talk)' : 'an RX (listen)'} pad.</p>
  {/if}
  {#if lines.length}
    <div class="how">
      <Connection row={lookLike} />
      <ul aria-label="Wires">
        {#each lines as w}<li class={w.kind}><span><b>{w.board}</b> <span aria-hidden="true">→</span><span class="sr">goes to</span> <b>{w.device}</b><br /><span class="small muted">{WHERE[w.kind]}</span></span></li>{/each}
      </ul>
    </div>
    {#if dev.powerNote}<p class="small muted">{dev.powerNote}</p>{/if}
  {:else}
    <p class="small muted">Nothing is set up on this port.{teacher ? ' Pick a part above to see its wires.' : ''}</p>
  {/if}
  {#if row.options.length}<p class="small muted">Special options on: {row.options.join(', ')}. Change them in All settings.</p>{/if}
  {#if moving.length}<p class="note">It moves here from <b>{moving.map(portName).join(', ')}</b>, which is set to Nothing. Move the wires too.</p>{/if}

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
    {#if teacher && others.length && !extra}<button class="btn ghost more" onclick={() => (all = true)}>Show every job in the list</button>{/if}
  </div>
  <p class="small muted mono">{row.uart}{row.tx ? ` · TX ${row.tx}` : ''}{row.rx ? ` · RX ${row.rx}` : ''}{live && live.rx > 0 ? ` · hearing ${Math.round(live.rx)} bytes a second` : ''}</p>
  </div>
  {/if}
</div>

<style>
  .line { container-type: inline-size; }
  .shown { background: var(--well); }
  .trouble { box-shadow: inset 4px 0 0 var(--amber); }
  .head { display: grid; grid-template-columns: 76px minmax(0, 1fr) 148px 108px 76px; gap: 10px; align-items: center; padding: 8px 12px; min-height: 56px; }
  .name { display: flex; flex-direction: column; line-height: 1.25; }
  .part { font-weight: 600; font-size: 15px; min-width: 0; }
  select, select.part { min-height: 40px; font-size: 14px; font-weight: 500; width: 100%; padding-left: 10px; }
  .status { display: flex; align-items: center; gap: 6px; color: var(--dim); --c: var(--faint); }
  .status.on { --c: var(--green); }
  .status.look { --c: var(--amber); }
  .status.wait { --c: var(--link); }
  .ld { width: 9px; height: 9px; border-radius: 50%; background: var(--c); flex: none; }
  .toggle { min-height: 40px; padding: 0 6px; white-space: nowrap; }
  .checks { display: grid; gap: 8px; padding: 0 12px 12px; }
  .body { display: flex; flex-direction: column; gap: 10px; padding: 4px 14px 14px; }
  p { margin: 0; }
  .how { display: flex; gap: 16px 24px; align-items: center; flex-wrap: wrap; }
  .how > :global(svg) { flex: 1 1 340px; min-width: 0; }
  .how ul { margin: 0; padding: 0; display: grid; gap: 6px; font-size: 14px; flex: 0 1 190px; }
  .how li { list-style: none; display: flex; gap: 8px; line-height: 1.3; }
  .how li::before { content: ''; flex: none; width: 16px; height: 4px; border-radius: 2px; margin-top: 7px; background: var(--c); }
  .talk { --c: var(--cyan); }
  .listen { --c: var(--orange); }
  .power { --c: var(--red); }
  .ground { --c: var(--faint); }
  .more { min-height: 30px; padding: 0; }
  .note { padding: 8px 12px; border-radius: 10px; background: var(--panel); border: 1px solid var(--line2); }
  .row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .learn { gap: 4px 18px; align-items: flex-start; }
  .tick { display: inline-flex; gap: 8px; align-items: center; font-size: 14px; font-weight: 600; }
  .sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
  @container (max-width: 600px) {
    .head { grid-template-columns: minmax(0, 1fr) auto auto; }
    .part { grid-column: 1 / -1; grid-row: 2; }
    .speed { grid-column: 1 / -1; grid-row: 3; }
  }
</style>
