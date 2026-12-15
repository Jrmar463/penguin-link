<script lang="ts">
  // Join the drone's own Wi-Fi, and switch back afterwards (segment F2).
  // The desktop app does it with Windows' netsh or Linux's nmcli
  // (src-tauri/src/wifi.rs). In a browser, the computer's Wi-Fi menu does it.
  import HelpCard from '../../components/help/HelpCard.svelte';
  import LearnMore from '../../components/help/LearnMore.svelte';
  import { connect, inTauri, PENGUIN_HOTSPOT } from '../../lib/connect.svelte';
  import { helpForError, type Help } from '../../lib/help';

  type Net = { ssid: string; signal: number; secure: boolean };
  const BACK_KEY = 'penguin-link.wifi-before';
  const droneLike = (s: string) => /penguin|drone|ardupilot|pi-?zero|dexi/i.test(s);

  let current = $state<string | null>(null);
  let networks = $state<Net[]>([]);
  let loading = $state(false);
  let joining = $state('');
  let ask = $state<Net | null>(null);
  let password = $state('');
  let problem = $state<Help | null>(null);
  let before = $state(readBefore());

  function readBefore(): string {
    try {
      return localStorage.getItem(BACK_KEY) ?? '';
    } catch {
      return '';
    }
  }
  function saveBefore(v: string) {
    before = v;
    try {
      if (v) localStorage.setItem(BACK_KEY, v);
      else localStorage.removeItem(BACK_KEY);
    } catch {
      /* fine */
    }
  }

  async function scan() {
    if (!inTauri()) return;
    loading = true;
    try {
      const { invoke } = await import('@tauri-apps/api/core');
      const r = await invoke<{ current: string | null; networks: Net[] }>('wifi_scan');
      current = r.current;
      networks = r.networks.sort((a, b) => Number(droneLike(b.ssid)) - Number(droneLike(a.ssid)));
      problem = null;
    } catch (e) {
      problem = { id: 'wifi:scan', level: 'warn', what: `Couldn't list Wi-Fi networks: ${e}`, why: 'Penguin Link asks the computer for the list. Wi-Fi may be off, or this computer has no Wi-Fi.', steps: ['Turn Wi-Fi on in the computer\'s settings.', 'Or join the drone\'s Wi-Fi from the computer\'s Wi-Fi menu.'], learn: 'drone-wifi' };
    } finally {
      loading = false;
    }
  }

  async function join(n: Net, pw = '') {
    joining = n.ssid;
    problem = null;
    const wasOn = current;
    try {
      const { invoke } = await import('@tauri-apps/api/core');
      await invoke('wifi_join', { ssid: n.ssid, password: pw });
      if (wasOn && droneLike(n.ssid) && !droneLike(wasOn)) saveBefore(wasOn);
      if (n.ssid === before) saveBefore('');
      ask = null;
      password = '';
      await new Promise((r) => setTimeout(r, 4000)); // the laptop gets its address
      await scan();
      void connect.findNearby();
    } catch (e) {
      problem = {
        ...helpForError(String(e)), id: 'wifi:join', level: 'warn', what: `Couldn't join "${n.ssid}".`,
        why: String(e), steps: ['Check the password. It is on the drone\'s label.', 'Move closer to the drone and try again.'], learn: 'drone-wifi',
      };
    } finally {
      joining = '';
    }
  }

  $effect(() => {
    void scan();
  });
</script>

<div class="wifi">
  <p class="muted">The Penguin makes its own Wi-Fi. Join it to fly, then come back to your usual Wi-Fi after class. <LearnMore id="drone-wifi" /></p>
  {#if !inTauri()}
    <HelpCard help={{ id: 'wifi:browser', level: 'info', what: 'Join the drone\'s Wi-Fi from this computer\'s Wi-Fi menu.', why: 'A web page isn\'t allowed to change the computer\'s Wi-Fi. The installed Penguin Link app can.', steps: ['Open the Wi-Fi menu (bottom right on Windows, top right on a Mac or Chromebook).', 'Pick the network with the drone\'s name, like Penguin-01, and type the password from its label.', `Come back here: the drone shows up under "Drones you can connect to" (it is at ${PENGUIN_HOTSPOT}).`], learn: 'drone-wifi' }} />
  {:else}
    <div class="now">
      <span>On: <b>{current ?? 'no Wi-Fi'}</b>{current && droneLike(current) ? ' (a drone)' : ''}</span>
      <span class="grow"></span>
      {#if before && current !== before}
        <button class="btn primary" disabled={!!joining} onclick={() => join({ ssid: before, signal: 0, secure: true })}>Switch back to {before}</button>
      {/if}
      <button class="btn" onclick={scan} disabled={loading}>{loading ? 'Looking…' : 'Look again'}</button>
    </div>
    {#if problem}<HelpCard help={problem} onclose={() => (problem = null)} />{/if}
    <div class="nets" data-search-id="devices:wifi">
      {#each networks.slice(0, 12) as n (n.ssid)}
        <div class="net" class:drone={droneLike(n.ssid)} class:on={n.ssid === current}>
          <span class="bars" title="{n.signal}%"><i style="height: {Math.max(15, n.signal)}%"></i></span>
          <b>{n.ssid}</b>{#if droneLike(n.ssid)}<span class="chip">drone</span>{/if}{#if !n.secure}<span class="small muted">open</span>{/if}
          <span class="grow"></span>
          {#if n.ssid === current}<span class="chip">Joined</span>
          {:else}<button class="btn" disabled={!!joining} onclick={() => (n.secure ? ((ask = n), (password = '')) : join(n))}>{joining === n.ssid ? 'Joining…' : 'Join'}</button>{/if}
        </div>
        {#if ask?.ssid === n.ssid}
          <form class="pw" onsubmit={(e) => { e.preventDefault(); void join(n, password); }}>
            <label class="field"><span class="label">Password for {n.ssid} (empty: use the saved one)</span><input type="password" bind:value={password} /></label>
            <button class="btn primary" disabled={!!joining}>Join</button>
            <button type="button" class="btn ghost" onclick={() => (ask = null)}>Cancel</button>
          </form>
        {/if}
      {:else}
        {#if !loading}<p class="small muted">No networks found.</p>{/if}
      {/each}
    </div>
  {/if}
</div>

<style>
  .wifi { display: flex; flex-direction: column; gap: 10px; }
  p { margin: 0; }
  .now { display: flex; align-items: center; gap: 8px; }
  .grow { flex: 1; }
  .nets { display: flex; flex-direction: column; gap: 6px; }
  .net { display: flex; align-items: center; gap: 8px; padding: 8px 12px; border-radius: 10px; background: var(--well); border: 1px solid var(--line); }
  .net.drone { border-color: var(--ws); }
  .net.on { border-color: var(--green); }
  .bars { width: 10px; height: 18px; background: var(--line); border-radius: 3px; display: flex; align-items: flex-end; overflow: hidden; }
  .bars i { display: block; width: 100%; background: var(--green); }
  .pw { display: flex; align-items: flex-end; gap: 8px; padding: 0 12px 6px; }
  .field { display: flex; flex-direction: column; gap: 4px; flex: 1; }
</style>
