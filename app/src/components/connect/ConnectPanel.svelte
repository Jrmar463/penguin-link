<script lang="ts">
  // The Connect panel (segment F2), opened from the drone chip in the top
  // bar: switch drones or connect one, from any screen.
  import { app } from '../../lib/app.svelte';
  import { connect } from '../../lib/connect.svelte';
  import ConnectList from './ConnectList.svelte';

  function close() {
    connect.open = false;
  }
  function devices() {
    close();
    app.go('devices');
  }
</script>

{#if connect.open}
  <div class="scrim" role="presentation" onclick={close}>
    <!-- svelte-ignore a11y_click_events_have_key_events -->
    <div class="hud box" role="dialog" aria-modal="true" aria-labelledby="connect-title" tabindex="-1" onclick={(e) => e.stopPropagation()} onkeydown={(e) => e.key === 'Escape' && close()}>
      <header>
        <h2 id="connect-title">Connect a drone</h2>
        <span class="grow"></span>
        <button class="btn ghost" onclick={devices}>Board and ports ›</button>
        <button class="btn ghost" onclick={close} aria-label="Close">✕</button>
      </header>
      <div class="scroll"><ConnectList /></div>
    </div>
  </div>
{/if}

<style>
  .scrim { position: fixed; inset: 0; background: rgba(3, 8, 16, 0.6); display: grid; place-items: center; z-index: 60; }
  .box { width: min(640px, 94vw); max-height: calc(88vh / var(--zoom, 1)); display: flex; flex-direction: column; }
  header { display: flex; align-items: center; gap: 8px; padding: 14px 18px; border-bottom: 1px solid var(--line); }
  h2 { font-size: 22px; }
  .grow { flex: 1; }
  .scroll { overflow: auto; padding: 14px 18px 18px; }
</style>
