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

  const ws = $derived(WORKSPACES.find((w) => w.id === app.screen)!);

  // Leave the HUD automatically once the drone is down and disarmed.
  $effect(() => {
    if (app.hud && core.s && !core.s.armed) app.hud = false;
  });
</script>

<div class="shell" style="--ws: {app.screen === 'home' ? '#3FE0FF' : ws.color}">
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
      {:else}
        <Later {ws} />
      {/if}
    </main>
    <Dock />
  </div>
  {#if app.hud}
    <Hud />
  {/if}
</div>

<style>
  .shell { height: 100%; display: flex; flex-direction: column; min-width: 1100px; }
  .body { flex: 1; display: flex; min-height: 0; }
  main { flex: 1; min-width: 0; overflow: auto; padding: 20px 24px; display: flex; flex-direction: column; }
</style>
