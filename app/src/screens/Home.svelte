<script lang="ts">
  import HelpCard from '../components/help/HelpCard.svelte';
  import { app } from '../lib/app.svelte';
  import { core } from '../lib/core.svelte';
  import { exportProfile, importProfile, newId, practiceProfile, type Profile } from '../lib/profiles';
  import { doing } from '../lib/words';
  import { PREVIEW } from '../lib/browserCore';
  import { connect } from '../lib/connect.svelte';
  import { portLine } from '../lib/linkHelp';

  // While USB is picked, keep the list of plugged-in boards fresh.
  $effect(() => (kind === 'usb' ? connect.watch() : undefined));
  const usbPorts = $derived(connect.ports.filter((p) => p.has_port && (p.kind === 'flight_controller' || p.kind === 'radio')));

  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';
  const sorted = $derived(app.profiles.slice().sort((a, b) => b.lastUsed - a.lastUsed));

  let path = $state<'return' | 'new'>(app.profiles.length ? 'return' : 'new');
  let kind = $state<'practice' | 'wifi' | 'usb'>('practice');
  let name = $state('');
  let address = $state('10.42.0.1');
  let port = $state('auto');
  let imported = $state<{ profile: Profile; notes: string[] } | null>(null);
  let importError = $state('');

  function create() {
    const base = practiceProfile();
    const p: Profile = {
      ...base,
      id: newId(),
      name: name.trim() || (kind === 'practice' ? 'Practice drone' : kind === 'wifi' ? 'Penguin on Wi-Fi' : 'Drone on USB'),
      drone: kind === 'practice' ? 'Practice drone' : name.trim() || 'Penguin',
      connection: kind === 'practice' ? { kind } : kind === 'wifi' ? { kind, address: address.trim() } : { kind, port: port.trim() },
    };
    app.saveProfile(p);
    app.open(p);
    app.go('fly');
  }
  function open(p: Profile) {
    app.open(p);
    app.go('fly');
  }
  function download(p: Profile) {
    const blob = new Blob([exportProfile($state.snapshot(p) as Profile)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${p.name.replace(/[^\w-]+/g, '_')}.penguin.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  }
  async function pickFile(e: Event) {
    const f = (e.target as HTMLInputElement).files?.[0];
    (e.target as HTMLInputElement).value = '';
    if (!f) return;
    const r = importProfile(await f.text());
    if ('error' in r) {
      importError = r.error;
      imported = null;
    } else {
      importError = '';
      imported = r;
    }
  }
  function addImported() {
    if (!imported) return;
    app.saveProfile(imported.profile);
    imported = null;
    path = 'return';
  }
  const where = (p: Profile) =>
    p.connection.kind === 'practice' ? 'On this laptop' : p.connection.kind === 'wifi' ? `Wi-Fi · ${p.connection.address}` : `USB · ${!p.connection.port || p.connection.port === 'auto' ? 'finds it by itself' : p.connection.port}`;
</script>

<div class="home">
  <div>
    <h1>{greeting}!</h1>
    <span class="lead">What would you like to do today?</span>
  </div>

  {#if core.status !== 'off' && core.noDrone}
    <div class="hud status">
      <span class="dot idle"></span>
      <div class="grow">
        <b>No drone connected yet</b>
        <span class="muted">{core.s?.link?.auto ? 'Plug in the flight controller with USB and it connects by itself.' : 'Pick a profile below, or connect a drone.'}</span>
      </div>
      <button class="btn" onclick={() => (connect.open = true)}>Connect a drone</button>
    </div>
  {:else if core.status !== 'off'}
    <div class="hud status">
      <span class="dot" class:on={core.connected}></span>
      <div class="grow">
        <b>{app.profile?.drone ?? core.s?.link?.board?.name ?? 'Drone'} {core.connected ? 'is connected' : 'is connecting…'}</b>
        <span class="muted">{doing(core.s)}{app.profile ? ` · profile "${app.profile.name}"` : ''}</span>
      </div>
      <button class="btn primary" onclick={() => app.go('fly')}>Go fly ›</button>
      <button class="btn" onclick={() => (connect.local ? connect.disconnect() : core.disconnect())}>Disconnect</button>
    </div>
  {/if}

  <div class="seg paths" role="group" aria-label="Choose">
    <button aria-pressed={path === 'return'} onclick={() => (path = 'return')}>I'm back to fly</button>
    <button aria-pressed={path === 'new'} onclick={() => (path = 'new')}>Set up a new drone</button>
  </div>

  {#if path === 'return'}
    <section class="hud card">
      <div class="row">
        <h2>Pick your drone profile</h2>
        <div class="grow"></div>
        <label class="btn filebtn">Import a profile file<input type="file" accept=".json,application/json" onchange={pickFile} hidden /></label>
      </div>
      {#if importError}
        <HelpCard compact onclose={() => (importError = '')} help={{ level: 'warn', what: importError, why: 'Only Penguin Link profile files (.json) can be imported.', steps: ['Check you picked the file someone shared with you.', 'Ask them to export it again from Home.'] }} />
      {/if}
      {#if imported}
        <div class="import">
          <b>Import "{imported.profile.name}"?</b>
          {#each imported.notes as n}<span>✓ {n}</span>{/each}
          <div class="row"><button class="btn" onclick={() => (imported = null)}>Cancel</button><button class="btn primary" onclick={addImported}>Add profile</button></div>
        </div>
      {/if}
      {#if !sorted.length}
        <p class="muted">No saved profiles on this laptop yet. Set up a new drone, or import a profile file from another laptop.</p>
      {/if}
      <div class="profiles">
        {#each sorted as p (p.id)}
          <div class="profile">
            <div class="grow">
              <b>{p.name}</b>
              <span class="small muted">{where(p)} · {p.markers.length} markers · last used {p.lastUsed ? new Date(p.lastUsed).toLocaleDateString() : 'never'}</span>
            </div>
            <button class="btn ghost" onclick={() => download(p)} title="Save as a file to share with another laptop">Export</button>
            {#if app.view === 'teacher'}<button class="btn ghost" onclick={() => app.removeProfile(p.id)}>Remove</button>{/if}
            <button class="btn primary" onclick={() => open(p)}>Fly this one</button>
          </div>
        {/each}
      </div>
    </section>
  {:else}
    <section class="hud card">
      <h2>Which drone?</h2>
      <div class="kinds">
        <button aria-pressed={kind === 'practice'} onclick={() => (kind = 'practice')}>
          <b>Practice drone</b><span>A pretend drone on this laptop. Learn the app with no risk.</span>
        </button>
        <button aria-pressed={kind === 'wifi'} disabled={PREVIEW} onclick={() => (kind = 'wifi')}>
          <b>Penguin on Wi-Fi</b><span>Join the drone's own Wi-Fi first, then connect.</span>
        </button>
        <button aria-pressed={kind === 'usb'} onclick={() => (kind = 'usb')}>
          <b>Flight controller on USB</b><span>For setup on the bench. Props off!</span>
        </button>
      </div>
      {#if PREVIEW}<span class="small muted">This is the online preview: real drones need the installed app. USB shows pretend boards here.</span>{/if}
      <label class="field"><span class="label">Name for this profile</span><input bind:value={name} placeholder="e.g. Penguin-01, Room 12" /></label>
      {#if kind === 'wifi'}
        <label class="field"><span class="label">Drone address</span><input bind:value={address} /><span class="small muted">The Penguin's hotspot address is printed on its label. Usually 10.42.0.1.</span></label>
      {:else if kind === 'usb'}
        <label class="field">
          <span class="label">Which board?</span>
          <select bind:value={port}>
            <option value="auto">Find it by itself when plugged in</option>
            {#each usbPorts as p (p.device)}<option value={p.device}>{portLine(p)}</option>{/each}
          </select>
          <span class="small muted">{usbPorts.length ? 'Pick the board, or let Penguin Link find it each time.' : 'Plug in the flight controller with a data USB cable. It shows up here.'}</span>
        </label>
      {/if}
      <div class="row"><div class="grow"></div><button class="btn primary" onclick={create}>Save and connect ›</button></div>
    </section>
  {/if}
</div>

<style>
  .home { display: flex; flex-direction: column; gap: 18px; max-width: 900px; }
  h1 { font-size: 36px; font-weight: 700; }
  h2 { font-size: 20px; }
  .lead { font-size: 18px; color: var(--dim); }
  .status { display: flex; align-items: center; gap: 14px; padding: 14px 18px; }
  .status b { font-size: 17px; display: block; }
  .dot { width: 14px; height: 14px; border-radius: 50%; background: var(--amber); }
  .dot.on { background: var(--green); }
  .dot.idle { background: var(--faint); }
  .grow { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .paths { max-width: 460px; }
  .paths button { min-height: 42px; font-size: 15px; }
  .card { padding: 18px; display: flex; flex-direction: column; gap: 14px; }
  .row { display: flex; align-items: center; gap: 8px; }
  .filebtn { display: inline-flex; align-items: center; }
  .profiles { display: flex; flex-direction: column; gap: 8px; }
  .profile { display: flex; align-items: center; gap: 10px; padding: 12px 14px; border-radius: 12px; background: var(--well); border: 1px solid var(--line); }
  .profile b { font-size: 16px; }
  .import { display: flex; flex-direction: column; gap: 6px; padding: 12px 14px; border-radius: 12px; background: var(--well); border: 1px solid var(--cyan); }
  .kinds { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
  .kinds button { text-align: left; display: flex; flex-direction: column; gap: 4px; padding: 14px; border-radius: 12px; border: 1px solid var(--line2); background: var(--well); }
  .kinds button[aria-pressed='true'] { border: 2px solid var(--cyan); background: #0f2b47; }
  .kinds b { font-size: 16px; }
  .kinds span { color: var(--dim); font-size: 13px; }
  .field { display: flex; flex-direction: column; gap: 6px; max-width: 420px; }
</style>
