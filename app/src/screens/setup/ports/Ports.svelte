<script lang="ts">
  // Ports (segment S1): the board with its ports, what is plugged into each,
  // what looks wrong, a wiring diagram to print, and CAN devices. The rules
  // are in model.ts, and ArduPilot's own settings in ardupilot.ts.
  import { untrack } from 'svelte';
  import { app } from '../../../lib/app.svelte';
  import { core, type Board, type SettingsReply } from '../../../lib/core.svelte';
  import { download, settings } from '../../../lib/settings.svelte';
  import { ui } from '../../../lib/ui.svelte';
  import { helpForError } from '../../../lib/help';
  import HelpCard from '../../../components/help/HelpCard.svelte';
  import HelpList from '../../../components/help/HelpList.svelte';
  import Problems from '../../../components/settings/Problems.svelte';
  import { SPEEDS, isMavlink, mavlinkMax, otherDevices, passthrough, readPorts, toSettings } from './ardupilot';
  import { PENGUIN_PARTS, checkPorts, type DeviceId, type Edits, type Live, type PortRow } from './model';
  import { noticed, recall, remember } from './remember';
  import { printPage, wiringSheet } from './sheet';
  import CanDevices from './CanDevices.svelte';
  import Drawing from './Drawing.svelte';
  import PenguinPorts from './PenguinPorts.svelte';
  import PortEditor from './PortEditor.svelte';

  const teacher = $derived(app.view === 'teacher');
  const link = $derived(core.s?.link ?? null);
  const drone = $derived(settings.summary?.drone?.key ?? '');
  const p = $derived(settings.params);

  // ------------------------------------------------- what the board says
  let asked = $state<Board | null>(null);
  let live = $state<Record<number, Live> | null>(null);
  const board = $derived<Board | null>(link?.board?.ports.length ? link.board : (asked ?? link?.board ?? null));
  const flying = $derived(!!core.s?.armed);
  // Its own value: `link` is a new object on every state push, which would
  // start the polling below again ten times a second.
  const linkOn = $derived(link?.status === 'on');

  // Who is talking, every 2 seconds. Not while the motors are on: the drone
  // has better things to do then.
  $effect(() => {
    void drone;
    live = null;
    asked = null;
    if (!linkOn || flying) return;
    let stop = false, last: Record<number, number> = {}, first = true;
    const tick = async () => {
      const r = await core.link('board', {}, 8000);
      if (stop || !r.ok) return;
      asked = r.board ?? null;
      const now: Record<number, Live> = {}, errors: Record<number, number> = {};
      for (const [k, l] of Object.entries(r.live ?? {})) {
        const n = Number(k);
        errors[n] = l.errors;
        // Errors are counted since start-up; only new ones matter.
        now[n] = { rx: l.rx_rate, tx: l.tx_rate, garbled: n in last && l.errors > last[n] };
      }
      last = errors;
      // The first look can't tell noise from silence yet, so wait for the second.
      if (r.live && !first) live = now;
      first = false;
    };
    void tick();
    const t = setInterval(tick, 2000);
    return () => {
      stop = true;
      clearInterval(t);
    };
  });

  // ------------------------------------------------- ports and checks
  let parts = $state<Record<number, DeviceId>>({});
  $effect(() => {
    parts = recall(drone);
  });
  const rows = $derived<PortRow[]>(settings.loaded ? readPorts(p, settings.info, board, parts, settings.rebootNeeded) : []);
  // Remember the Pi and the flow sensor the first time they are seen.
  $effect(() => {
    if (!drone || !rows.length) return;
    const next = noticed(rows, untrack(() => parts));
    if (JSON.stringify(next) === JSON.stringify(untrack(() => parts))) return;
    parts = next;
    remember(drone, next);
  });

  async function save(edits: Edits, label: string): Promise<SettingsReply> {
    const changes = toSettings(p, edits);
    const before = parts;
    const next = { ...parts };
    for (const [n, e] of Object.entries(edits)) if (e.device) next[Number(n)] = e.device;
    parts = next;
    const r = Object.keys(changes).length ? await settings.save(changes, { label }) : { ok: true };
    if (r.ok) remember(drone, next);
    else parts = before;
    return r;
  }
  let reply = $state<SettingsReply | null>(null);
  async function write(changes: Record<string, number>, label: string) {
    const r = await settings.save(changes, { label });
    reply = r.ok ? null : r;
    return r;
  }

  const joined = $derived(passthrough(p));
  const checks = $derived(
    checkPorts(rows, {
      live, mavlinkMax: mavlinkMax(board), isMavlink: (r) => isMavlink(p, r),
      passthrough: joined ? { ports: joined, off: () => write({ SERIAL_PASS2: -1 }, 'Ports: take two ports apart') } : null,
      apply: async (e, label) => {
        const r = await save(e, label);
        reply = r.ok ? null : r;
      },
    }),
  );
  const trouble = $derived(checks.filter((c) => c.level !== 'info').flatMap((c) => c.ports));
  const working = $derived(rows.filter((r) => !r.usb && r.device.id !== 'none').length);

  // ------------------------------------------------- the open port
  let picked = $state<number | null>(null);
  const open = $derived(rows.find((r) => !r.usb && r.n === picked) ?? rows.find((r) => !r.usb && trouble.includes(r.n)) ?? rows.find((r) => !r.usb) ?? null);
  let glow = $state('');
  // Ctrl K picked a part: open the port it is on.
  $effect(() => {
    const id = ui.reveal?.id;
    if (!id?.startsWith('ports:')) return;
    const part = id.slice(6);
    untrack(() => {
      const r = rows.find((x) => x.device.id === part) ?? rows.find((x) => x.name === part);
      if (r) picked = r.n;
      if (!['can', 'print', 'penguin'].includes(part)) glow = id;
    });
  });

  /** Over Wi-Fi the app reaches the drone through one of these ports. */
  const appPort = $derived(!!open && link?.spec?.kind !== 'serial' && link?.spec?.kind !== 'practice' && isMavlink(p, open) && (live?.[open.n]?.rx ?? 0) > 0);
  const missingPart = $derived(PENGUIN_PARTS.some((x) => !rows.some((r) => r.device.id === x)));
  let penguin = $state(false);
  $effect(() => {
    if (ui.reveal?.id === 'ports:penguin') penguin = true;
  });

  const canOn = $derived([1, 2].filter((b) => p[`CAN_P${b}_DRIVER`] > 0));
  const canWaiting = $derived(settings.rebootNeeded.some((n) => n.startsWith('CAN_')));

  // ------------------------------------------------- the printed sheet
  let svg = $state<SVGSVGElement | null>(null);
  let shown = $state(''); // the page itself, when this window can't print
  function sheet() {
    const copy = svg!.cloneNode(true) as SVGSVGElement;
    copy.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    return wiringSheet(rows, {
      board: board?.name ?? 'your board', drone: settings.summary?.drone?.label ?? '',
      date: new Date().toLocaleDateString([], { year: 'numeric', month: 'long', day: 'numeric' }), svg: copy.outerHTML,
    });
  }
  async function print() {
    const page = sheet();
    shown = (await printPage(page)) ? '' : page;
  }
</script>

{#if !core.connected || core.noDrone}
  <p class="muted">Connect to a drone (or the practice drone) to see its ports.</p>
  {#if link?.status === 'identified' && link.board}
    <p class="muted">This is a {link.board.name}. Its ports are listed in Devices. Changing them here comes in a later update.</p>
  {/if}
{:else if settings.error}
  <HelpCard help={helpForError(settings.error)} />
{:else if !settings.loaded || !Object.keys(p).length}
  <p class="muted">Reading the drone's settings… ({core.s?.settings?.count ?? 0} of {core.s?.settings?.total || '?'})</p>
{:else if !rows.length}
  <p class="muted">This drone didn't list any ports.</p>
{:else}
  {#if !teacher}<p class="note small">You can look at every port. To change them, switch to <b>Teacher</b> view at the top.</p>{/if}

  {#if reply && !reply.ok}<Problems {reply} onClose={() => (reply = null)} />{/if}
  {#if checks.length}
    <HelpList helps={checks} />
  {:else if live && working && !settings.rebootNeeded.length}
    <HelpCard help={{ id: 'ports:ok', level: 'ok', what: `All good: ${working} ${working === 1 ? 'port is' : 'ports are'} set up, and nothing looks wrong.` }} />
  {/if}

  <div class="draw">
    <Drawing {rows} board={board?.name || 'Flight controller'} selected={open?.n ?? null} {live} {trouble} onselect={(n) => (picked = n)} />
  </div>
  <div hidden><Drawing bind:svg {rows} board={board?.name || 'Flight controller'} plain /></div>
  <div class="legend small">
    <span class="talk">The drone talks (TX)</span><span class="listen">The drone listens (RX)</span><span class="power">Power</span><span class="ground">Ground</span>
    <span class="grow"></span>
    <span class="muted">Shows which pad to use, not where it is on the board.</span>
  </div>

  {#if open}
    <div data-search-id={glow || 'ports:open'}>
      {#key `${drone}:${open.n}`}
        <PortEditor row={open} {rows} live={live?.[open.n] ?? null} speeds={SPEEDS} others={otherDevices(settings.info)} {appPort} {save} />
      {/key}
    </div>
  {/if}

  {#if teacher && (missingPart || penguin)}<PenguinPorts {rows} {save} />{/if}

  <section class="paper" data-search-id="ports:print">
    <div class="grow">
      <h2>Wiring diagram</h2>
      <p class="muted">A page with the drawing, every wire, and boxes to tick while you solder.</p>
    </div>
    <button class="btn" onclick={() => download(`wiring-${(board?.name ?? 'board').replace(/[^\w-]+/g, '-')}.html`, sheet(), 'text/html')}>Save the page</button>
    <button class="btn primary" onclick={print}>Print</button>
    {#if shown}
      <p class="small bad cant" role="status">This window can't print, so here is the page. In the Penguin Link app, Print works.</p>
      <button class="btn" onclick={() => (shown = '')}>Close</button>
      <iframe title="Wiring diagram" srcdoc={shown}></iframe>
    {/if}
  </section>

  {#if 'CAN_P1_DRIVER' in p}
    <CanDevices on={canOn} waiting={canWaiting} turnOn={() => write({ CAN_P1_DRIVER: 1 }, 'Ports: turn on CAN port 1')} />
  {/if}
{/if}

<style>
  p { margin: 0; }
  .note { padding: 8px 12px; border-radius: 10px; background: var(--well); border: 1px solid var(--line2); }
  .draw { overflow-x: auto; flex: none; }
  .legend { display: flex; flex-wrap: wrap; gap: 4px 16px; align-items: center; }
  .legend span[class]:not(.grow):not(.muted)::before { content: ''; display: inline-block; width: 18px; height: 4px; border-radius: 2px; margin-right: 6px; vertical-align: middle; background: var(--c); }
  .talk { --c: var(--cyan); }
  .listen { --c: var(--orange); }
  .power { --c: var(--red); }
  .ground { --c: var(--faint); }
  .grow { flex: 1; }
  .paper { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding: 14px 16px; border-radius: 14px; border: 1px solid var(--line); }
  h2 { font-size: 17px; }
  iframe { flex: 1 0 100%; height: 640px; border: 1px solid var(--line2); border-radius: 10px; background: #fff; }
  .cant { flex: 1 1 75%; }
  .bad { color: var(--amber); font-weight: 700; }
</style>
