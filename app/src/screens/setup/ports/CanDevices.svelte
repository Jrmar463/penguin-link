<script lang="ts">
  // CAN devices: a second kind of plug, where many smart parts share two
  // wires. Like Mission Planner's DroneCAN page, but it only looks.
  import { app } from '../../../lib/app.svelte';
  import { core, type CanDevice, type SettingsReply } from '../../../lib/core.svelte';
  import { helpForError, type Help } from '../../../lib/help';
  import HelpCard from '../../../components/help/HelpCard.svelte';
  import LearnMore from '../../../components/help/LearnMore.svelte';

  let { on, waiting, turnOn }: {
    /** CAN ports that are switched on: [1], [1, 2]... */
    on: number[];
    /** Switched on, but the drone hasn't restarted yet. */
    waiting: boolean;
    turnOn: () => Promise<SettingsReply>;
  } = $props();

  let found = $state<(CanDevice & { bus: number })[] | null>(null);
  let busy = $state(false);
  let error = $state('');

  async function look() {
    busy = true;
    error = '';
    const all: (CanDevice & { bus: number })[] = [];
    for (const bus of on) {
      const r = await core.link('can', { bus });
      if (r.ok) all.push(...(r.devices ?? []).map((d) => ({ ...d, bus })));
      else error = r.error ?? "Couldn't look for CAN devices";
    }
    found = error && !all.length ? null : all;
    busy = false;
  }
  async function start() {
    const r = await turnOn();
    error = r.ok ? '' : (r.error ?? '');
  }

  const pretty = (s: string) => s.split('.').pop()!.replace(/[_-]+/g, ' ') || 'No name yet';
  const time = (s: number) => (s < 120 ? `${s} seconds` : s < 7200 ? `${Math.round(s / 60)} minutes` : `${Math.round(s / 3600)} hours`);
  const off: Help = {
    id: 'can:off', level: 'info', what: 'The CAN plug is switched off.',
    why: 'That is fine if nothing is plugged into it. The Penguin doesn\'t need it.',
    steps: ['Only turn it on if you have a CAN part, like a CAN GPS.', 'The drone needs a restart after.'],
    fix: { label: 'Turn on CAN port 1', run: start, teacherOnly: true }, learn: 'can-bus',
  };
  const none: Help = {
    id: 'can:none', level: 'info', what: 'No CAN devices answered.',
    why: 'Every CAN part says hello once a second, so silence means it isn\'t connected or has no power.',
    steps: ['Check the part has power.', 'Check CAN H goes to H, and CAN L goes to L.', 'Try the other CAN plug.'],
    fix: { label: 'Look again', run: look }, learn: 'can-bus',
  };
</script>

<section class="box" data-search-id="ports:can">
  <div class="top">
    <h2>CAN devices</h2>
    <span class="grow"></span>
    {#if on.length && !waiting}<button class="btn" disabled={busy} onclick={look}>{busy ? 'Listening for 3 seconds…' : found ? 'Look again' : 'Look for devices'}</button>{/if}
  </div>
  {#if !on.length}
    <HelpCard help={off} compact />
  {:else if waiting}
    <p class="muted">Restart the drone, then look for devices here.</p>
  {:else if found === null}
    <p class="muted">CAN is a plug many smart parts can share. Press the button to see who is there.</p>
  {:else if !found.length}
    <HelpCard help={none} />
  {:else}
    <ul>
      {#each found as d (`${d.bus}:${d.id}`)}
        <li>
          <span class="ld {d.health}"></span>
          <div>
            <b>{pretty(d.name)}</b>
            <span class="small muted">{d.health === 'ok' ? `Healthy, ${d.mode}` : `Says: ${d.health}`} · on for {time(d.uptime)}{d.software ? ` · version ${d.software}` : ''}</span>
            {#if app.view === 'teacher'}<span class="small muted mono">{d.name || '?'} · number {d.id} · CAN {d.bus}</span>{/if}
          </div>
        </li>
      {/each}
    </ul>
  {/if}
  {#if error}<HelpCard help={helpForError(error)} compact onclose={() => (error = '')} />{/if}
  {#if on.length}<LearnMore id="can-bus" />{/if}
</section>

<style>
  .box { display: flex; flex-direction: column; gap: 10px; padding: 14px 16px; border-radius: 14px; border: 1px solid var(--line); }
  .top { display: flex; align-items: center; gap: 8px; }
  .grow { flex: 1; }
  h2 { font-size: 17px; }
  p { margin: 0; }
  ul { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(270px, 1fr)); gap: 8px; }
  li { display: flex; gap: 10px; padding: 10px 12px; border-radius: 12px; background: var(--well); align-items: baseline; }
  li div { display: flex; flex-direction: column; gap: 2px; min-width: 0; overflow-wrap: anywhere; }
  li b { font-size: 15px; text-transform: capitalize; }
  .ld { flex: none; width: 10px; height: 10px; border-radius: 50%; background: var(--amber); }
  .ld.ok { background: var(--green); }
  .ld.error, .ld.critical { background: var(--red); }
</style>
