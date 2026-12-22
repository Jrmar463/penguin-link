<script lang="ts">
  import { app, WORKSPACES } from './lib/app.svelte';
  import { core } from './lib/core.svelte';
  import Header from './components/Header.svelte';
  import Rail from './components/Rail.svelte';
  import Dock from './components/Dock.svelte';
  import Home from './screens/Home.svelte';
  import Fly from './screens/Fly.svelte';
  import Hud from './screens/Hud.svelte';
  import Later from './screens/Later.svelte';
  import Setup from './screens/setup/Setup.svelte';
  import Devices from './screens/devices/Devices.svelte';
  import ConnectPanel from './components/connect/ConnectPanel.svelte';
  import { connect } from './lib/connect.svelte';
  import Search from './components/help/Search.svelte';
  import AppSettings from './components/help/AppSettings.svelte';
  import TeachThis from './components/help/TeachThis.svelte';
  import { prefs } from './lib/prefs.svelte';
  import { untrack } from 'svelte';

  const ws = $derived(WORKSPACES.find((w) => w.id === app.screen)!);

  // Theme and text size from Settings apply to the whole page.
  $effect(() => {
    const root = document.documentElement;
    root.dataset.theme = prefs.theme;
    root.style.setProperty('--zoom', String(prefs.p.textSize / 100));
    root.lang = prefs.p.language;
  });

  // Start this laptop's Penguin Core (or the in-page practice drone) at once,
  // so plugging in the flight controller connects it with no typing.
  $effect(() => {
    untrack(() => {
      if (!core.url) void connect.ensureLocal();
    });
  });

  // Leave the HUD automatically once the drone is down and disarmed.
  $effect(() => {
    if (app.hud && core.s && !core.s.armed) app.hud = false;
  });
</script>

<div class="shell" style="--ws-raw: {app.screen === 'home' ? '#3FE0FF' : ws.color}">
  <Header />
  <div class="body">
    <Rail />
    <main>
      {#if app.screen === 'home'}
        <Home />
      {:else if app.screen === 'fly'}
        <Fly />
      {:else if app.screen === 'setup'}
        <Setup />
      {:else if app.screen === 'devices'}
        <Devices />
      {:else}
        <Later {ws} />
      {/if}
    </main>
    <Dock />
  </div>
  {#if app.hud}
    <Hud />
  {/if}
  <ConnectPanel />
  <TeachThis />
  <AppSettings />
  <Search />
</div>

<style>
  .shell { --ws: var(--ws-raw); height: 100%; display: flex; flex-direction: column; min-width: 1100px; }
  .body { flex: 1; display: flex; min-height: 0; }
  main { flex: 1; min-width: 0; overflow: auto; padding: 20px 24px; display: flex; flex-direction: column; }
  /* Workspace colours are bright for the dark theme; darken them on white. */
  :global(:root[data-theme='light']) .shell { --ws: color-mix(in srgb, var(--ws-raw) 58%, #000); }
</style>
