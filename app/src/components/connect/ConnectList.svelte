<script lang="ts">
  // Connect (segment F2): which drone we're talking to, every drone we could
  // talk to, and why not when something is wrong. Used by the Connect panel
  // (top bar) and the Devices workspace.
  import { app } from '../../lib/app.svelte';
  import { core, type UsbPort } from '../../lib/core.svelte';
  import { connect } from '../../lib/connect.svelte';
  import { helpForError } from '../../lib/help';
  import { helpForLink, helpForPort, portLine } from '../../lib/linkHelp';
  import { PREVIEW } from '../../lib/browserCore';
  import { prefs } from '../../lib/prefs.svelte';
  import HelpCard from '../help/HelpCard.svelte';
  import LearnMore from '../help/LearnMore.svelte';

  let { compact = false }: { compact?: boolean } = $props();

  const link = $derived(core.s?.link ?? null);
  const status = $derived(!connect.local && core.connected ? 'on' : (link?.status ?? (core.status === 'on' ? 'on' : 'off')));
  const remote = $derived(!connect.local && core.status !== 'off');
  const teacher = $derived(app.view === 'teacher');
  const board = $derived(link?.board ?? null);
  const hints = $derived((link?.hints ?? []).map(helpForPort).filter((h) => h !== null));

  const title = $derived.by(() => {
    if (core.status !== 'on') return core.status === 'off' ? 'Not started' : 'Starting Penguin Core…';
    if (remote) return `Connected to the Penguin at ${core.url.replace(/^wss?:\/\//, '').replace(/:8765\/ws$/, '')}`;
    if (status === 'on') return `Connected: ${link?.label || 'drone'}`;
    if (status === 'opening') return `Connecting to ${link?.label}…`;
    if (status === 'identified') return `Found a board on ${link?.label}`;
    if (status === 'searching') return 'Looking for a drone. Plug one in with USB.';
    return 'No drone connected';
  });

  const KIND_ORDER = ['flight_controller', 'radio', 'bootloader', 'pi', 'serial_adapter', 'gps', 'other', 'dfu'];
  const usbList = $derived(
    connect.ports.filter((p) => p.has_port && p.primary).sort((a, b) => KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind)),
  );
  const isCurrent = (p: UsbPort) =>
    connect.local && status !== 'off' && ((link?.spec?.kind === 'serial' && link.spec.device === p.device) || (status === 'identified' && link?.problem?.device === p.device));
  const canConnect = (p: UsbPort) => ['flight_controller', 'radio', 'serial_adapter', 'other'].includes(p.kind);

  // Manual link (QGC's comm links): Teacher view.
  let manual = $state(false);
  let mKind = $state<'serial' | 'udp' | 'tcp' | 'penguin'>('tcp');
  let mDevice = $state('COM3');
  let mBaud = $state(115200);
  let mHost = $state('127.0.0.1');
  let mPort = $state(5760);
  let mUdp = $state(14550);
  let mAddress = $state('10.42.0.1');

  async function manualConnect() {
    if (mKind === 'penguin') await connect.penguin(mAddress.trim());
    else if (mKind === 'serial') await connect.connect({ kind: 'serial', device: mDevice.trim(), baud: Number(mBaud) }, mDevice);
    else if (mKind === 'udp') await connect.connect({ kind: 'udp', port: Number(mUdp) }, `UDP ${mUdp}`);
    else await connect.connect({ kind: 'tcp', host: mHost.trim(), port: Number(mPort) }, `${mHost}:${mPort}`);
  }

  const retry = () => {
    const spec = link?.spec;
    if (spec) return connect.connect(spec);
    if (link?.problem?.device?.match(/^(COM|\/dev)/)) return connect.connect({ kind: 'serial', device: link.problem.device });
    return connect.refresh();
  };
  const actions = {
    retry,
    practice: () => connect.connect({ kind: 'practice' }, 'Practice drone'),
    devices: () => {
      connect.open = false;
      app.go('devices');
    },
  };

  $effect(() => connect.watch());

  function pretend(kind: string) {
    void core.link('pretend_plug', { kind }).then(() => connect.refresh());
  }
  function unplug(device: string) {
    void core.link('pretend_unplug', { device }).then(() => connect.refresh());
  }
</script>

<div class="list" class:compact>
  <div class="now" data-search-id="devices:connection">
    <span class="dot {status === 'on' ? 'on' : status === 'opening' || status === 'searching' ? 'wait' : 'off'}" aria-hidden="true"></span>
    <div class="grow">
      <b>{title}</b>
      {#if board && (status === 'on' || status === 'identified')}
        <span class="small muted">Board: {board.name}{board.firmware ? ` · ${board.firmware === 'ardupilot' ? 'ArduPilot' : board.firmware === 'betaflight' ? 'Betaflight' : board.firmware}` : ''}{core.s?.firmware_version && status === 'on' && core.s.firmware_version !== 'practice' ? ` ${core.s.firmware_version}` : ''}{board.practice ? ' (pretend)' : ''}</span>
      {:else if status === 'on' && core.s}
        <span class="small muted">{core.s.practice ? 'Practice drone' : 'Reading the board…'}</span>
      {/if}
    </div>
    {#if connect.busy}<span class="small muted">Connecting…</span>{/if}
    {#if status !== 'off' && status !== 'searching' && core.status === 'on'}
      <button class="btn" onclick={() => connect.disconnect()} disabled={!!core.s?.armed} title={core.s?.armed ? 'Land first' : 'Stop talking to this drone'}>Disconnect</button>
    {/if}
  </div>

  {#if connect.error}
    <HelpCard help={helpForError(connect.error)} compact onclose={() => (connect.error = '')} />
  {/if}
  {#if core.problem && core.status !== 'on'}
    <HelpCard compact help={{ level: 'warn', what: core.problem, why: 'Penguin Core is the part of Penguin Link that talks to drones. Without it the app can only wait.', steps: ['Close Penguin Link and open it again.', 'If you are working on the app, start Core first: python -m penguin_core'], learn: 'link' }} />
  {/if}
  {#if link?.problem && connect.local}
    <HelpCard help={helpForLink(link.problem, actions)} {compact} />
  {/if}
  {#each hints as h (h.id)}<HelpCard help={h} compact />{/each}

  {#if connect.local}
    <label class="auto" data-search-id="devices:auto">
      <input type="checkbox" checked={prefs.p.autoConnect} onchange={(e) => connect.setAuto((e.target as HTMLInputElement).checked)} />
      <span>Connect by itself when I plug in a drone</span>
    </label>
  {/if}

  <span class="label">Drones you can connect to</span>
  <div class="rows">
    <div class="row" class:current={connect.local && link?.spec?.kind === 'practice'}>
      <span class="ic" aria-hidden="true">🐧</span>
      <div class="grow"><b>Practice drone</b><span class="small muted">A pretend drone on this laptop. Nothing spins.</span></div>
      {#if connect.local && link?.spec?.kind === 'practice'}<span class="chip">Connected</span>
      {:else}<button class="btn" disabled={!!connect.busy} onclick={() => connect.connect({ kind: 'practice' }, 'Practice drone')}>Connect</button>{/if}
    </div>

    {#each usbList as p (p.device)}
      <div class="row" class:current={isCurrent(p)}>
        <span class="ic" aria-hidden="true">{p.kind === 'pi' ? '🖥' : p.kind === 'radio' ? '📡' : '🔌'}</span>
        <div class="grow">
          <b>{p.board ? `${p.board}` : p.name}</b>
          <span class="small muted">{portLine(p)}{p.kind === 'serial_adapter' ? ' · could be a GPS or receiver' : ''}</span>
        </div>
        {#if PREVIEW}<button class="btn ghost" onclick={() => unplug(p.device)}>Unplug</button>{/if}
        {#if isCurrent(p)}<span class="chip">{status === 'on' ? 'Connected' : status === 'identified' ? 'Board found' : 'Connecting'}</span>
        {:else if canConnect(p)}<button class="btn" disabled={!!connect.busy || !!core.s?.armed} onclick={() => connect.connect({ kind: 'serial', device: p.device, baud: p.kind === 'radio' ? 57600 : 115200 }, p.device)}>Connect</button>{/if}
      </div>
    {/each}

    {#each connect.nearby as n (n.address)}
      <div class="row" class:current={!connect.local && core.url.includes(n.address)}>
        <span class="ic" aria-hidden="true">{n.via === 'usb' ? '🖥' : '📶'}</span>
        <div class="grow">
          <b>Penguin {n.via === 'usb' ? 'over USB' : 'on Wi-Fi'}</b>
          <span class="small muted">Penguin Core at {n.address}{n.hello.connected === false ? ' · its flight controller is not answering' : ''}</span>
        </div>
        {#if !connect.local && core.url.includes(n.address)}<span class="chip">Connected</span>
        {:else}<button class="btn" disabled={!!connect.busy} onclick={() => connect.penguin(n.address)}>Connect</button>{/if}
      </div>
    {/each}

    {#if !usbList.length && !connect.nearby.length}
      <p class="small muted none">No real drone found yet. Plug a flight controller in with a USB data cable, or join the Penguin's Wi-Fi. <LearnMore id="link" /></p>
    {/if}
  </div>

  {#if PREVIEW && connect.local}
    <div class="pretend">
      <span class="small muted">Online preview: there is no USB here, so pretend.</span>
      <button class="btn" onclick={() => pretend('ardupilot')}>Plug in an ArduPilot board</button>
      <button class="btn" onclick={() => pretend('betaflight')}>Plug in a Betaflight board</button>
      <button class="btn ghost" onclick={() => pretend('dfu')}>A board in flashing mode</button>
    </div>
  {/if}

  {#if teacher}
    <button class="btn ghost manualbtn" aria-expanded={manual} onclick={() => (manual = !manual)} data-search-id="devices:manual">
      {manual ? '▾' : '▸'} Connect another way (port, address, simulator)
    </button>
    {#if manual}
      <div class="manual">
        <div class="seg" role="group" aria-label="Link type">
          <button aria-pressed={mKind === 'serial'} onclick={() => (mKind = 'serial')}>USB port</button>
          <button aria-pressed={mKind === 'udp'} onclick={() => (mKind = 'udp')}>UDP</button>
          <button aria-pressed={mKind === 'tcp'} onclick={() => (mKind = 'tcp')}>TCP</button>
          <button aria-pressed={mKind === 'penguin'} onclick={() => (mKind = 'penguin')}>Penguin Core</button>
        </div>
        {#if mKind === 'serial'}
          <div class="fields">
            <label class="field"><span class="label">Port</span><input bind:value={mDevice} list="port-names" /></label>
            <label class="field"><span class="label">Speed (baud)</span>
              <select bind:value={mBaud}>{#each [57600, 115200, 230400, 460800, 921600] as b}<option value={b}>{b}</option>{/each}</select>
            </label>
            <datalist id="port-names">{#each connect.ports.filter((p) => p.has_port) as p}<option value={p.device}>{p.name}</option>{/each}</datalist>
          </div>
          <span class="small muted">USB ignores the speed. It matters for a telemetry radio (57600) or a UART adapter. <LearnMore id="baud-rate" /></span>
        {:else if mKind === 'udp'}
          <div class="fields"><label class="field"><span class="label">Listen on UDP port</span><input type="number" bind:value={mUdp} /></label></div>
          <span class="small muted">Drones and routers send to 14550 unless set up otherwise.</span>
        {:else if mKind === 'tcp'}
          <div class="fields">
            <label class="field"><span class="label">Address</span><input bind:value={mHost} /></label>
            <label class="field"><span class="label">Port</span><input type="number" bind:value={mPort} /></label>
          </div>
          <span class="small muted">The ArduPilot simulator (SITL) is at 127.0.0.1 port 5760.</span>
        {:else}
          <div class="fields"><label class="field"><span class="label">Penguin address</span><input bind:value={mAddress} /></label></div>
          <span class="small muted">The Penguin's hotspot is usually 10.42.0.1; over USB it is 10.12.194.1. <LearnMore id="drone-wifi" /></span>
        {/if}
        <div><button class="btn primary" disabled={!!connect.busy} onclick={manualConnect}>Connect</button></div>
      </div>
    {/if}
  {/if}
</div>

<style>
  .list { display: flex; flex-direction: column; gap: 10px; }
  .now { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border-radius: 12px; background: var(--well); border: 1px solid var(--line); }
  .now b { font-size: 16px; display: block; }
  .dot { width: 14px; height: 14px; border-radius: 50%; flex: none; background: var(--faint); }
  .dot.on { background: var(--green); }
  .dot.wait { background: var(--amber); animation: pulse 1.4s ease-in-out infinite; }
  @keyframes pulse { 50% { opacity: 0.35; } }
  .grow { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .auto { display: flex; align-items: center; gap: 8px; font-weight: 600; }
  .rows { display: flex; flex-direction: column; gap: 6px; }
  .row { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 12px; background: var(--well); border: 1px solid var(--line); }
  .row.current { border-color: var(--green); }
  .row b { font-size: 15px; }
  .ic { font-size: 20px; width: 26px; text-align: center; }
  .none { margin: 0; }
  .pretend { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; padding: 10px 12px; border: 1px dashed var(--line2); border-radius: 12px; }
  .pretend span { flex-basis: 100%; }
  .manualbtn { align-self: flex-start; padding: 0; min-height: 28px; }
  .manual { display: flex; flex-direction: column; gap: 10px; padding: 12px; border-radius: 12px; background: var(--well); border: 1px solid var(--line); }
  .fields { display: flex; gap: 10px; flex-wrap: wrap; }
  .field { display: flex; flex-direction: column; gap: 4px; min-width: 160px; }
  .compact .row { padding: 8px 10px; }
</style>
