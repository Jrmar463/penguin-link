<script lang="ts">
  import { app, WORKSPACES } from '../lib/app.svelte';
  const shown = $derived(WORKSPACES.filter((w) => app.view === 'teacher' || w.id !== 'analyze' || app.screen === 'analyze'));
</script>

<nav aria-label="Workspaces">
  {#each shown as w, i}
    {#if i === 1}<div class="div"></div>{/if}
    <button onclick={() => app.go(w.id)} aria-current={app.screen === w.id ? 'page' : undefined} style="--c: {w.color}">
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d={w.icon} /></svg>
      <span>{w.label}</span>
    </button>
  {/each}
</nav>

<style>
  nav { width: 84px; background: var(--rail); border-right: 1px solid var(--line); display: flex; flex-direction: column; gap: 4px; padding: 10px 8px; }
  .div { height: 1px; background: var(--line); margin: 2px 6px; }
  button { display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 8px 2px; border: 0; border-radius: 12px; background: none; color: var(--dim); font-size: 12px; font-weight: 700; }
  button:hover { color: var(--c); }
  button[aria-current='page'] { color: var(--c); background: color-mix(in srgb, var(--c) 14%, transparent); box-shadow: inset 3px 0 0 var(--c); }
</style>
