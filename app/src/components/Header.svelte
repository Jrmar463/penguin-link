<script lang="ts">
  import { app, WORKSPACES } from '../lib/app.svelte';
  import { core } from '../lib/core.svelte';
  import Logo from './Logo.svelte';
  import HelpCard from './help/HelpCard.svelte';
  import { helpForError } from '../lib/help';
  import { ui } from '../lib/ui.svelte';
  import { connect } from '../lib/connect.svelte';

  const prev = $derived(app.history[app.history.length - 1]);
  const prevLabel = $derived(prev ? WORKSPACES.find((w) => w.id === prev)!.label : '');
  const crumbs = $derived(
    app.screen === 'home'
      ? [{ id: 'home' as const, label: 'Home' }]
      : [{ id: 'home' as const, label: 'Home' }, { id: app.screen, label: WORKSPACES.find((w) => w.id === app.screen)!.label }],
  );
  const chip = $derived.by(() => {
    if (core.status === 'off') return { text: 'No drone · Connect', color: '#7F93AD' };
    if (core.status !== 'on' || !core.s) return { text: 'Connecting…', color: '#FFC46B' };
    const link = core.s.link;
    if (link?.status === 'opening') return { text: 'Connecting…', color: '#FFC46B' };
    if (link?.status === 'identified') return { text: `${link.board?.name ?? 'Board found'} · not connected`, color: '#FFC46B' };
    if (core.noDrone) return { text: link?.auto ? 'Looking for a drone…' : 'No drone · Connect', color: '#7F93AD' };
    const name = app.profile?.drone ?? link?.board?.name ?? link?.label ?? 'Drone';
    return { text: `${name} · ${core.s.battery_voltage.toFixed(1)} V`, color: core.s.link_ok ? '#7CF29A' : '#FF6B6B' };
  });

  let pin = $state('');
  let pinError = $state('');
  $effect(() => {
    if (app.pinAsk) {
      pin = '';
      pinError = '';
    }
  });

  async function unlock(e: Event) {
    e.preventDefault();
    const r = await core.command('unlock', { pin });
    if (!r.ok) {
      pinError = r.error ?? 'That PIN is not right';
      return;
    }
    await core.join('teacher', pin);
    app.view = 'teacher';
    app.pinAsk = false;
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
  <button class="search" onclick={() => (ui.search = true)} title="Find any setting, page or word (Ctrl K)" aria-keyshortcuts="Control+K">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="M20 20l-4-4" /></svg>
    <span>Search</span>
    <kbd>Ctrl K</kbd>
  </button>
  <button class="chip" onclick={() => (connect.open = true)} title="Connect or switch drones" data-search-id="top:connect">
    <span class="dot" style="background: {chip.color}"></span><span class="ctext">{chip.text}</span>
  </button>
  <div class="seg view" role="group" aria-label="View">
    <button aria-pressed={app.view === 'student'} onclick={() => app.setView('student')}>Student</button>
    <button aria-pressed={app.view === 'teacher'} onclick={() => app.setView('teacher')}>Teacher</button>
  </div>
  {#if app.view === 'teacher'}
    <button class="iconbtn teachbtn" aria-pressed={ui.teach} onclick={() => (ui.teach = !ui.teach)} title="Notes for teaching this screen">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M3 7l9-4 9 4-9 4zM7 9v5c3 2 7 2 10 0V9" /></svg>
      <span>Teach this</span>
    </button>
  {/if}
  <button class="iconbtn" onclick={() => ui.openSettings()} title="Settings: units, theme, text size, language, teacher PIN" aria-label="Settings">
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" /></svg>
  </button>
</header>

{#if app.pinAsk}
  <div class="scrim" role="presentation" onclick={() => (app.pinAsk = false)}>
    <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
    <form class="hud pin" onsubmit={unlock} onclick={(e) => e.stopPropagation()} aria-label="Teacher PIN">
      <h3>Teacher view</h3>
      <p class="muted">Enter the teacher PIN. It unlocks flying and settings on this drone.</p>
      <!-- svelte-ignore a11y_autofocus -->
      <input type="password" inputmode="numeric" bind:value={pin} autofocus aria-label="PIN" />
      {#if pinError}<HelpCard help={helpForError(pinError)} compact />{/if}
      <div class="row"><button type="button" class="btn" onclick={() => (app.pinAsk = false)}>Cancel</button><button class="btn primary">Unlock</button></div>
    </form>
  </div>
{/if}

<style>
  header { container-type: inline-size; white-space: nowrap; display: flex; align-items: center; gap: 10px; padding: 8px 16px; background: var(--bar); border-bottom: 1px solid var(--line); }
  .brand { display: flex; align-items: center; gap: 8px; border: 0; background: none; padding: 0 6px 0 0; }
  .brand span { font: 700 19px var(--head); }
  .brand b { color: var(--cyan); }
  .back { display: flex; align-items: center; gap: 4px; min-height: 36px; padding: 0 12px 0 8px; border-radius: 10px; border: 1px solid var(--line2); background: var(--panel); font-weight: 700; }
  nav { display: flex; align-items: center; gap: 4px; }
  nav button { border: 0; background: none; padding: 4px 6px; border-radius: 6px; font-weight: 600; color: var(--dim); }
  nav button[aria-current='page'] { color: var(--strong); font-weight: 800; }
  .sep { color: var(--faint); font-weight: 700; }
  .grow { flex: 1; }
  .dot { width: 9px; height: 9px; border-radius: 50%; }
  .view { width: 190px; }
  .search {
    display: flex; align-items: center; gap: 8px; min-height: 36px; padding: 0 8px 0 12px; border-radius: 10px;
    border: 1px solid var(--line2); background: var(--well); color: var(--dim); font-weight: 600; min-width: 200px;
  }
  .search span { flex: 1; text-align: left; }
  .search:hover { border-color: var(--cyan); color: var(--text); }
  kbd { font: 600 11px var(--mono); padding: 2px 6px; border-radius: 6px; border: 1px solid var(--line2); }
  .iconbtn { display: flex; align-items: center; gap: 6px; min-height: 36px; padding: 0 9px; border-radius: 10px; border: 1px solid var(--line2); background: var(--panel); color: var(--dim); font-weight: 700; }
  .iconbtn:hover { color: var(--text); border-color: var(--cyan); }
  .teachbtn[aria-pressed='true'] { color: var(--ws); border-color: var(--ws); }
  .chip {
    display: flex; align-items: center; gap: 7px; min-height: 36px; padding: 0 12px; border-radius: 10px;
    border: 1px solid var(--line2); background: var(--panel); font-weight: 700; min-width: 0; flex-shrink: 1; max-width: 300px;
  }
  .chip:hover { border-color: var(--cyan); }
  .ctext { overflow: hidden; text-overflow: ellipsis; }
  .dot { flex-shrink: 0; }
  /* Narrow windows or big text: keep the header on one line. */
  @container (max-width: 1320px) {
    kbd, .teachbtn span { display: none; }
    .search { min-width: 0; }
  }
  @container (max-width: 1180px) {
    .brand span, .back span { display: none; }
    .search span { display: none; }
  }
  .scrim { position: fixed; inset: 0; background: rgba(3, 8, 16, 0.7); display: grid; place-items: center; z-index: 50; }
  .pin { padding: 22px; width: 340px; display: flex; flex-direction: column; gap: 10px; }
  .row { display: flex; gap: 8px; justify-content: flex-end; }
</style>
