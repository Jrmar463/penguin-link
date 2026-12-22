<script lang="ts">
  // Forward MAVLink to a backup ground station (QGroundControl's "MAVLink
  // forwarding"), segment F2. Watch only: Core sends a copy of everything the
  // drone says and passes nothing back, so the safety gate can't be skipped.
  import HelpCard from '../../components/help/HelpCard.svelte';
  import LearnMore from '../../components/help/LearnMore.svelte';
  import { app } from '../../lib/app.svelte';
  import { core } from '../../lib/core.svelte';
  import { connect } from '../../lib/connect.svelte';
  import { helpForError } from '../../lib/help';

  const fwd = $derived(core.s?.link?.forward_to ?? null);
  const stats = $derived(core.s?.link?.forward ?? null);
  let host = $state('127.0.0.1');
  let port = $state(14550);
  let error = $state('');
  const teacher = $derived(app.view === 'teacher');

  async function send(on: boolean) {
    error = '';
    const r = await core.link('forward', on ? { host: host.trim(), port: Number(port) } : {});
    if (!r.ok) error = r.error ?? 'That didn\'t work';
  }
</script>

<div class="backup" data-search-id="devices:backup">
  <p class="muted">Send a copy of everything the drone says to QGroundControl or Mission Planner, so a second screen can watch. <LearnMore id="backup-station" /></p>
  {#if !connect.local}
    <HelpCard help={{ id: 'fwd:remote', level: 'info', what: 'This Penguin is on Wi-Fi: its Pi shares the drone already.', why: 'On the Penguin, mavlink-router on the Pi sends the drone\'s messages to other ground stations.', steps: ['Point QGroundControl at the Pi\'s UDP port from the Pi setup guide.'], learn: 'backup-station' }} />
  {:else if fwd}
    <div class="on">
      <span class="dot"></span>
      <div class="grow"><b>Sending a copy to {fwd[0]}:{fwd[1]}</b><span class="small muted">{stats ? `${stats.sent} messages sent` : 'Waiting for the drone'}{stats?.errors ? ` · ${stats.errors} couldn't be sent` : ''}</span></div>
      {#if teacher}<button class="btn" onclick={() => send(false)}>Stop</button>{/if}
    </div>
  {:else if teacher}
    <div class="fields">
      <label class="field"><span class="label">Ground station address</span><input bind:value={host} /></label>
      <label class="field"><span class="label">UDP port</span><input type="number" bind:value={port} /></label>
      <button class="btn primary" onclick={() => send(true)}>Start sending</button>
    </div>
    <span class="small muted">Same laptop: 127.0.0.1, port 14550 (QGroundControl and Mission Planner listen there). Another laptop: its address on this network.</span>
  {:else}
    <p class="small muted">A teacher can turn this on in Teacher view.</p>
  {/if}
  <HelpCard compact help={{ id: 'fwd:watch', level: 'info', what: 'The backup station can watch, not steer.', why: 'Anything it sent would skip Penguin Core\'s safety checks, so Penguin Link doesn\'t pass it on. Your radio controller stays the real backup.', learn: 'backup-station' }} />
  {#if error}<HelpCard help={helpForError(error)} compact onclose={() => (error = '')} />{/if}
</div>

<style>
  .backup { display: flex; flex-direction: column; gap: 10px; }
  p { margin: 0; }
  .fields { display: flex; gap: 10px; align-items: flex-end; flex-wrap: wrap; }
  .field { display: flex; flex-direction: column; gap: 4px; }
  .on { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 12px; background: var(--well); border: 1px solid var(--green); }
  .dot { width: 12px; height: 12px; border-radius: 50%; background: var(--green); }
  .grow { flex: 1; display: flex; flex-direction: column; }
</style>
