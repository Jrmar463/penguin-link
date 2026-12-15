<script lang="ts">
  // The Devices workspace (segment F2): the drone connection and board card
  // always, then only the devices this drone uses. More come from "Add a
  // device". Later phases add their own cards to DEVICE_CARDS.
  import ConnectList from '../../components/connect/ConnectList.svelte';
  import BoardCard from '../../components/connect/BoardCard.svelte';
  import WifiCard from './WifiCard.svelte';
  import PiCard from './PiCard.svelte';
  import BackupCard from './BackupCard.svelte';
  import { app } from '../../lib/app.svelte';
  import { core } from '../../lib/core.svelte';
  import { connect } from '../../lib/connect.svelte';
  import { ui } from '../../lib/ui.svelte';
  import { DEVICE_CARDS, shownCards, type DeviceId } from './cards';
  import type { Component } from 'svelte';

  const BODIES: Partial<Record<DeviceId, Component>> = { wifi: WifiCard, pi: PiCard, backup: BackupCard };

  // Without a profile (practice from Home), choices last until the app closes.
  let loose = $state<DeviceId[]>([]);
  const chosen = $derived<DeviceId[]>((app.profile?.devices as DeviceId[] | undefined) ?? loose);

  const shown = $derived(
    shownCards(chosen, {
      wifiProfile: app.profile?.connection.kind === 'wifi',
      usbPi: connect.nearby.some((n) => n.via === 'usb'),
      forwarding: !!core.s?.link?.forward_to,
    }),
  );
  const canAdd = $derived(DEVICE_CARDS.filter((c) => !shown.includes(c.id)));

  function save(list: DeviceId[]) {
    if (app.profile) app.updateProfile({ devices: list });
    else loose = list;
  }
  function add(id: string) {
    const card = DEVICE_CARDS.find((c) => c.id === id);
    if (!card || card.later) return;
    save([...new Set([...chosen, card.id])]);
  }
  function hide(id: DeviceId) {
    save(chosen.filter((c) => c !== id));
  }

  // A search result for a hidden card opens it.
  $effect(() => {
    const id = ui.reveal?.id;
    const card = DEVICE_CARDS.find((c) => id === `devices:${c.id}`);
    if (card && !card.later && !shown.includes(card.id)) add(card.id);
  });

  let pick = $state('');
</script>

<div class="devices">
  <header class="top">
    <h1>Devices</h1>
    <p class="muted">Everything around the drone: how the laptop talks to it, its board, and the extras it uses.</p>
  </header>

  <div class="grid">
    <section class="hud card">
      <h2>Drone connection</h2>
      <ConnectList />
    </section>

    {#if core.s?.link?.board}
      <section class="hud card">
        <h2>Flight controller board</h2>
        <BoardCard />
      </section>
    {/if}

    {#each shown as id (id)}
      {@const card = DEVICE_CARDS.find((c) => c.id === id)!}
      {@const Body = BODIES[id]}
      <section class="hud card">
        <header class="row">
          <h2>{card.label}</h2>
          <span class="grow"></span>
          {#if chosen.includes(id)}<button class="btn ghost small" onclick={() => hide(id)} title="Hide this card. It comes back from Add a device.">Hide</button>{/if}
        </header>
        {#if Body}<Body />{/if}
      </section>
    {/each}

    <section class="hud card add" data-search-id="devices:add">
      <h2>Add a device</h2>
      <p class="small muted">Only the devices this drone uses are shown. Add another one here.</p>
      <div class="row">
        <select bind:value={pick} aria-label="Device to add">
          <option value="">Choose a device…</option>
          {#each canAdd as c (c.id)}
            <option value={c.id} disabled={!!c.later}>{c.label}{c.later ? ` (comes in ${c.later})` : ''}</option>
          {/each}
        </select>
        <button class="btn primary" disabled={!pick} onclick={() => { add(pick); pick = ''; }}>Add</button>
      </div>
    </section>
  </div>
</div>

<style>
  .devices { display: flex; flex-direction: column; gap: 14px; max-width: 1200px; }
  h1 { font-size: 28px; color: var(--ws); }
  .top p { margin: 4px 0 0; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(520px, 1fr)); gap: 14px; align-items: start; }
  .card { padding: 16px 18px; display: flex; flex-direction: column; gap: 10px; min-width: 0; }
  .card h2 { font-size: 19px; }
  .row { display: flex; align-items: center; gap: 8px; }
  .grow { flex: 1; }
  .add select { flex: 1; min-height: 38px; }
  .small { font-size: 13px; }
</style>
