<script lang="ts">
  // Some settings only work after the flight controller restarts (ArduPilot
  // marks them RebootRequired). Mission Planner and QGroundControl show a
  // pop-up once; this stays until the drone has restarted.
  import { settings } from '../../lib/settings.svelte';
  import { core } from '../../lib/core.svelte';
  import { app } from '../../lib/app.svelte';
  import { label } from '../../lib/settingsText';

  let busy = $state(false);
  let error = $state('');
  const names = $derived(settings.rebootNeeded);
  const armed = $derived(!!core.s?.armed);

  async function restart() {
    busy = true;
    const r = await settings.reboot();
    busy = false;
    error = r.ok ? '' : (r.error ?? "Couldn't restart the drone");
  }
</script>

{#if names.length}
  <div class="warn banner" role="status">
    <div class="txt">
      <b>Restart the drone to finish</b>
      <span>
        {names.map((n) => label(n, settings.info[n])).join(', ')}
        {names.length === 1 ? 'only works' : 'only work'} after the flight controller restarts, because it reads {names.length === 1 ? 'this' : 'these'} when it starts up.
      </span>
      {#if error}<span class="err">{error}</span>{/if}
    </div>
    {#if app.view === 'teacher'}
      <button class="btn" disabled={busy || armed} title={armed ? 'Land and turn the motors off first' : ''} onclick={restart}>
        {busy ? 'Restarting…' : 'Restart now'}
      </button>
    {:else}
      <span class="small">Ask your teacher to restart it.</span>
    {/if}
  </div>
{/if}

<style>
  .banner { display: flex; align-items: center; gap: 12px; }
  .txt { flex: 1; display: flex; flex-direction: column; gap: 2px; }
  .txt span { font-weight: 500; color: var(--text); }
  .err { color: #ffb4b4 !important; }
</style>
