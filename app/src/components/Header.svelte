<script lang="ts">
  import { app, WORKSPACES } from '../lib/app.svelte';
  import { core } from '../lib/core.svelte';
  import Logo from './Logo.svelte';

  const prev = $derived(app.history[app.history.length - 1]);
  const prevLabel = $derived(prev ? WORKSPACES.find((w) => w.id === prev)!.label : '');
  const crumbs = $derived(
    app.screen === 'home'
      ? [{ id: 'home' as const, label: 'Home' }]
      : [{ id: 'home' as const, label: 'Home' }, { id: app.screen, label: WORKSPACES.find((w) => w.id === app.screen)!.label }],
  );
  const chip = $derived.by(() => {
    if (core.status === 'off') return { text: 'No drone', color: '#7F93AD' };
    if (core.status !== 'on' || !core.s) return { text: 'Connecting…', color: '#FFC46B' };
    const name = app.profile?.drone ?? 'Drone';
    return { text: `${name} · ${core.s.battery_voltage.toFixed(1)} V`, color: core.s.link_ok ? '#7CF29A' : '#FF6B6B' };
  });

  let pinAsk = $state(false);
  let pin = $state('');
  let pinError = $state('');

  async function setView(v: 'student' | 'teacher') {
    if (v === app.view) return;
    if (v === 'student') {
      app.view = 'student';
      if (core.connected) await core.command('lock');
      return;
    }
    if (core.connected && core.hello?.pin_required) {
      pinAsk = true;
      pin = '';
      pinError = '';
      return;
    }
    app.view = 'teacher';
  }
  async function unlock(e: Event) {
    e.preventDefault();
    const r = await core.command('unlock', { pin });
    if (!r.ok) {
      pinError = r.error ?? 'That PIN is not right';
      return;
    }
    await core.join('teacher', pin);
    app.view = 'teacher';
    pinAsk = false;
  }
</script>

<header>
  <button class="brand" onclick={() => app.go('home')} aria-label="Penguin Link home">
    <Logo />
    <span>Penguin <b>Link</b></span>
  </button>
  <button class="back" onclick={() => app.back()} disabled={!prev} title="Go back one screen">
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg>
    <span>{prev ? `Back to ${prevLabel}` : 'Back'}</span>
  </button>
  <nav aria-label="You are here">
    {#each crumbs as c, i}
      {#if i}<span class="sep" aria-hidden="true">›</span>{/if}
      <button onclick={() => app.go(c.id)} aria-current={i === crumbs.length - 1 ? 'page' : undefined}>{c.label}</button>
    {/each}
  </nav>
  <div class="grow"></div>
  <span class="chip"><span class="dot" style="background: {chip.color}"></span>{chip.text}</span>
  <div class="seg view" role="group" aria-label="View">
    <button aria-pressed={app.view === 'student'} onclick={() => setView('student')}>Student</button>
    <button aria-pressed={app.view === 'teacher'} onclick={() => setView('teacher')}>Teacher</button>
  </div>
</header>

{#if pinAsk}
  <div class="scrim" role="presentation" onclick={() => (pinAsk = false)}>
    <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
    <form class="hud pin" onsubmit={unlock} onclick={(e) => e.stopPropagation()} aria-label="Teacher PIN">
      <h3>Teacher view</h3>
      <p class="muted">Enter the teacher PIN. It unlocks flying and settings on this drone.</p>
      <!-- svelte-ignore a11y_autofocus -->
      <input type="password" inputmode="numeric" bind:value={pin} autofocus aria-label="PIN" />
      {#if pinError}<span class="warn">{pinError}</span>{/if}
      <div class="row"><button type="button" class="btn" onclick={() => (pinAsk = false)}>Cancel</button><button class="btn primary">Unlock</button></div>
    </form>
  </div>
{/if}

<style>
  header { display: flex; align-items: center; gap: 10px; padding: 8px 16px; background: var(--bar); border-bottom: 1px solid var(--line); }
  .brand { display: flex; align-items: center; gap: 8px; border: 0; background: none; padding: 0 6px 0 0; }
  .brand span { font: 700 19px var(--head); }
  .brand b { color: var(--cyan); }
  .back { display: flex; align-items: center; gap: 4px; min-height: 36px; padding: 0 12px 0 8px; border-radius: 10px; border: 1px solid var(--line2); background: var(--panel); font-weight: 700; }
  nav { display: flex; align-items: center; gap: 4px; }
  nav button { border: 0; background: none; padding: 4px 6px; border-radius: 6px; font-weight: 600; color: var(--dim); }
  nav button[aria-current='page'] { color: #fff; font-weight: 800; }
  .sep { color: var(--faint); font-weight: 700; }
  .grow { flex: 1; }
  .dot { width: 9px; height: 9px; border-radius: 50%; }
  .view { width: 190px; }
  .scrim { position: fixed; inset: 0; background: rgba(3, 8, 16, 0.7); display: grid; place-items: center; z-index: 50; }
  .pin { padding: 22px; width: 340px; display: flex; flex-direction: column; gap: 10px; }
  .row { display: flex; gap: 8px; justify-content: flex-end; }
</style>
