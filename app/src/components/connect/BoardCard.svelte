<script lang="ts">
  // Board auto-ID (segment F2): which flight controller this is, and every
  // serial port on it with its chip name, label, pins and what it does now.
  // The Ports page (S1) builds the wiring on top of this.
  import { app } from '../../lib/app.svelte';
  import { setup } from '../../screens/setup/state.svelte';
  import { core, type Board, type LivePort } from '../../lib/core.svelte';
  import { connect } from '../../lib/connect.svelte';
  import type { Help } from '../../lib/help';
  import HelpCard from '../help/HelpCard.svelte';
  import LearnMore from '../help/LearnMore.svelte';

  const link = $derived(core.s?.link ?? null);
  const board = $derived<Board | null>(link?.board ?? null);
  let live = $state<Record<string, LivePort> | null>(null);
  let livePorts = $state<Board['ports'] | null>(null);

  // Live bytes per port, every 2 seconds while the drone is connected.
  $effect(() => {
    if (link?.status !== 'on' || !connect.local) {
      live = null;
      return;
    }
    let stop = false;
    const tick = async () => {
      const r = await core.link('board', {}, 8000);
      if (stop) return;
      if (r.ok) {
        live = r.live ?? null;
        livePorts = r.board?.ports?.length && !board?.ports.length ? r.board.ports : null;
      }
    };
    void tick();
    const t = setInterval(tick, 2000);
    return () => {
      stop = true;
      clearInterval(t);
    };
  });

  const ports = $derived(board?.ports.length ? board.ports : (livePorts ?? []));
  const fw = (f: string) => ({ ardupilot: 'ArduPilot', betaflight: 'Betaflight', inav: 'INAV', px4: 'PX4' })[f] ?? f;
  const how = $derived.by(() => {
    if (!board) return '';
    if (board.practice) return 'The practice drone pretends to be this board, so you can explore real ports.';
    if (board.source === 'board_id') return `Found by its board ID (${board.board_id}), with no typing.`;
    if (board.source === 'msp') return 'Found by asking the board in Betaflight\'s language (MSP).';
    if (board.source === 'sitl') return 'This is the ArduPilot simulator on a computer. Its ports are pretend too.';
    return 'Found from its USB name.';
  });

  function activity(n: number): { text: string; on: boolean; bad: boolean } | null {
    const l = live?.[String(n)];
    if (!l) return null;
    const rate = l.rx_rate + l.tx_rate;
    if (l.errors) return { text: `${l.errors} errors`, on: true, bad: true };
    if (l.rx_rate > 0) return { text: `Receiving ${Math.round(l.rx_rate)} B/s`, on: true, bad: false };
    if (rate > 0) return { text: `Sending ${Math.round(l.tx_rate)} B/s`, on: true, bad: false };
    return { text: 'Quiet', on: false, bad: false };
  }

  const bfHelp = $derived.by((): Help | null => {
    if (!board || board.firmware === 'ardupilot' || board.source !== 'msp') return null;
    const t = board.ardupilot_targets ?? [];
    if (t.length) {
      return {
        id: 'board:ap-target', level: 'info',
        what: `ArduPilot has firmware for this board: ${t[0]}.`,
        why: 'The Penguin flies ArduPilot. Flashing the matching firmware keeps every pad doing the same job.',
        steps: [`In ArduPilot's firmware site or Mission Planner, pick the board "${t[0]}".`, 'Flash it, then plug in again: Penguin Link will name the board by its ArduPilot board ID.'],
        items: t.length > 1 ? [`Close matches: ${t.join(', ')}`] : undefined,
        learn: 'board-id',
        teacher: 'Flashing replaces Betaflight completely. Save a Betaflight backup (CLI "diff all") first if you may go back.',
      };
    }
    return {
      id: 'board:no-ap-target', level: 'warn',
      what: `ArduPilot has no firmware called "${board.name}".`,
      why: 'Some boards are sold under one name and built like another. ArduPilot only runs on boards it has a description for.',
      steps: ['Look in the board\'s manual for "ArduPilot" or an example target, like MATEKH743.', 'Ask the seller which ArduPilot target to use.'],
      learn: 'board-id',
      teacher: 'ArduPilot\'s convert_betaflight_unified.py can turn a Betaflight board description into an ArduPilot one. That is advanced work.',
    };
  });
</script>

<div class="board" data-search-id="devices:board">
  {#if !board}
    <p class="muted">Connect a flight controller and its board and ports show here. <LearnMore id="board-id" /></p>
  {:else}
    <div class="head">
      <div class="grow">
        <span class="label">Flight controller</span>
        <h3>{board.name}</h3>
        <span class="small muted">
          {fw(board.firmware)}{board.firmware_version ? ` ${board.firmware_version}` : core.s?.firmware_version && core.s.firmware_version !== 'practice' && link?.status === 'on' ? ` ${core.s.firmware_version}` : ''}
          {board.mcu ? ` · ${board.mcu} chip` : ''}{board.maker ? ` · made by ${board.maker}` : ''}
        </span>
        <span class="small muted">{how} <LearnMore id="board-id" /></span>
        {#if board.variants.length}<span class="small muted">Same board, other firmware builds: {board.variants.join(', ')}</span>{/if}
      </div>
    </div>

    {#if bfHelp}<HelpCard help={bfHelp} />{/if}
    {#if board.firmware === 'ardupilot' && !board.known}
      <HelpCard help={{ id: 'board:unknown', level: 'info', what: `Penguin Link's board list doesn't have board ID ${board.board_id ?? '?'} yet.`, why: 'The board is newer than Penguin Link\'s list, or uses its own firmware build. Flying still works.', steps: ['The Ports page can still read each port\'s setting from the drone.', 'Update Penguin Link to get the newest board list.'], learn: 'board-id' }} />
    {/if}

    {#if ports.length}
      <div class="tablewrap">
        <table>
          <thead>
            <tr><th>Port</th><th>On the chip <LearnMore id="uart" label="?" /></th><th>Board label</th><th>Pins (TX / RX) <LearnMore id="tx-rx" label="?" /></th><th>{board.firmware === 'ardupilot' ? 'Out of the box' : 'Set to'}</th>{#if live}<th>Right now</th>{/if}</tr>
          </thead>
          <tbody>
            {#each ports as p (p.n + p.name)}
              {@const a = activity(p.n)}
              <tr data-search-id={`devices:port:${p.name}`}>
                <td><b class="mono">{p.name}</b></td>
                <td class="mono">{p.uart}{p.usb ? ' (USB)' : ''}</td>
                <td>{p.label || '–'}</td>
                <td class="mono small">
                  {#if p.usb}USB socket{:else if p.tx || p.rx}{p.tx || '–'} / {p.rx || '–'}{:else}–{/if}
                  {#if p.flow}<span class="tag" title="Has RTS and CTS pins for flow control">+flow</span>{/if}
                  {#if p.tx_only}<span class="tag" title="Only a TX pin by default">TX only</span>{/if}
                  {#if !p.dma && !p.usb && board.firmware === 'ardupilot'}<span class="tag" title="No DMA: fine for slow things like a receiver, not for 921600 baud">slow</span>{/if}
                </td>
                <td>{p.functions ? (p.functions.join(', ') || 'Nothing') : p.default || '–'}</td>
                {#if live}<td>{#if a}<span class="act" class:on={a.on} class:bad={a.bad}><span class="ld"></span>{a.text}</span>{:else}–{/if}</td>{/if}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
      {#if board.firmware === 'ardupilot'}
        <button class="btn open" onclick={() => (setup.open('ports'), app.go('setup'))}>Choose what each port does</button>
      {/if}
    {/if}
  {/if}
</div>

<style>
  .board { display: flex; flex-direction: column; gap: 10px; }
  .head { display: flex; gap: 12px; }
  .open { align-self: flex-start; }
  .grow { flex: 1; display: flex; flex-direction: column; gap: 3px; }
  h3 { font: 700 24px var(--head); margin: 0; }
  .tablewrap { overflow-x: auto; border: 1px solid var(--line); border-radius: 12px; }
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th { text-align: left; font-size: 12px; color: var(--dim); font-weight: 700; padding: 8px 10px; background: var(--well); white-space: nowrap; }
  td { padding: 7px 10px; border-top: 1px solid var(--line); vertical-align: middle; }
  .tag { margin-left: 6px; font: 600 11px var(--mono); padding: 1px 6px; border-radius: 6px; background: var(--chip); color: var(--dim); }
  .act { display: inline-flex; align-items: center; gap: 6px; color: var(--dim); font-size: 13px; }
  .act .ld { width: 9px; height: 9px; border-radius: 50%; background: var(--faint); }
  .act.on { color: var(--text); }
  .act.on .ld { background: var(--green); }
  .act.bad .ld { background: var(--red); }
</style>
