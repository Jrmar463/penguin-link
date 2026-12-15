<script lang="ts">
  // The Setup workspace: page list on the left, the open page on the right.
  import { SETUP_PAGES, neighbour, setupPage, type SetupPageId } from './pages';
  import { setup } from './state.svelte';
  import Ports from './ports/Ports.svelte';
  import Controller from './controller/Controller.svelte';
  import Sensors from './sensors/Sensors.svelte';
  import Safety from './safety/Safety.svelte';
  import Motors from './motors/Motors.svelte';
  import Summary from './summary/Summary.svelte';
  import type { Component } from 'svelte';

  const BODIES: Record<SetupPageId, Component> = {
    ports: Ports,
    controller: Controller,
    sensors: Sensors,
    safety: Safety,
    motors: Motors,
    summary: Summary,
  };

  const page = $derived(setupPage(setup.page));
  const index = $derived(SETUP_PAGES.indexOf(page));
  const prev = $derived(neighbour(setup.page, -1));
  const next = $derived(neighbour(setup.page, 1));
  const Body = $derived(BODIES[setup.page]);

  const buttons: HTMLButtonElement[] = [];
  // Up and down arrows move through the page list.
  function key(e: KeyboardEvent, i: number) {
    const step = e.key === 'ArrowDown' ? 1 : e.key === 'ArrowUp' ? -1 : 0;
    const to = SETUP_PAGES[i + step];
    if (!step || !to) return;
    e.preventDefault();
    setup.open(to.id);
    buttons[i + step]?.focus();
  }
</script>

<div class="setup">
  <nav class="hud list" aria-label="Setup pages">
    <h2>Set up your drone</h2>
    <p class="small muted">Go from top to bottom the first time.</p>
    <ol>
      {#each SETUP_PAGES as p, i}
        <li>
          <button
            bind:this={buttons[i]}
            aria-current={p.id === setup.page ? 'page' : undefined}
            onclick={() => setup.open(p.id)}
            onkeydown={(e) => key(e, i)}
          >
            <span class="num">{i + 1}</span>
            <span class="txt"><b>{p.label}</b><span class="small">{p.short}</span></span>
          </button>
        </li>
      {/each}
    </ol>
  </nav>

  <section class="hud page" aria-labelledby="setup-title">
    <header>
      <span class="label">Step {index + 1} of {SETUP_PAGES.length}</span>
      <h1 id="setup-title">{page.label}</h1>
      <p>{page.about}</p>
    </header>
    <Body />
    <footer>
      {#if prev}
        <button class="btn" onclick={() => setup.open(prev.id)}>‹ {prev.label}</button>
      {/if}
      <span class="grow"></span>
      {#if next}
        <button class="btn primary" onclick={() => setup.open(next.id)}>Next: {next.label} ›</button>
      {/if}
    </footer>
  </section>
</div>

<style>
  .setup { flex: 1; display: grid; grid-template-columns: 250px minmax(0, 1fr); gap: 12px; min-height: 0; }
  .list { padding: 14px 10px; display: flex; flex-direction: column; gap: 4px; overflow: auto; }
  .list h2 { font-size: 17px; padding: 0 6px; color: var(--ws); }
  .list p { margin: 0 0 8px; padding: 0 6px; }
  ol { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
  ol button {
    width: 100%; display: flex; align-items: center; gap: 10px; padding: 9px 8px; border: 0; border-radius: 10px;
    background: none; text-align: left; color: var(--dim);
  }
  ol button:hover { background: var(--well); color: var(--text); }
  ol button[aria-current='page'] { background: color-mix(in srgb, var(--ws) 14%, transparent); color: var(--text); box-shadow: inset 3px 0 0 var(--ws); }
  .num {
    flex: none; width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center;
    border: 2px solid var(--line2); font: 700 14px var(--head); color: var(--dim);
  }
  [aria-current='page'] .num { border-color: var(--ws); color: var(--ws); }
  .txt { display: flex; flex-direction: column; min-width: 0; }
  .txt b { font-size: 15px; }
  .page { padding: 20px 24px; display: flex; flex-direction: column; gap: 16px; overflow: auto; }
  header { display: flex; flex-direction: column; gap: 4px; }
  header h1 { font-size: 28px; color: var(--ws); }
  header p { margin: 0; font-size: 16px; max-width: 70ch; }
  footer { display: flex; gap: 8px; }
  .grow { flex: 1; }
</style>
