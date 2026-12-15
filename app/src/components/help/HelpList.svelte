<script lang="ts">
  // Several checks at once. Student view keeps it light: one problem at a
  // time, the most important first, with "Next". Teacher view lists them all.
  import { app } from '../../lib/app.svelte';
  import { byImportance, type Help } from '../../lib/help';
  import HelpCard from './HelpCard.svelte';

  let { helps, compact = false }: { helps: Help[]; compact?: boolean } = $props();
  let at = $state(0);
  const list = $derived(byImportance(helps));
  const one = $derived(app.view === 'student' && list.length > 1);
  $effect(() => {
    if (at >= list.length) at = 0;
  });
</script>

{#if list.length}
  <div class="list">
    {#if one}
      <HelpCard help={list[at]} {compact} />
      <div class="nav small">
        <span class="muted">Problem {at + 1} of {list.length}</span>
        <button class="btn ghost" disabled={at === 0} onclick={() => at--}>‹ Back</button>
        <button class="btn ghost" disabled={at === list.length - 1} onclick={() => at++}>Next ›</button>
      </div>
    {:else}
      {#each list as h, i (h.id ?? i)}<HelpCard help={h} {compact} />{/each}
    {/if}
  </div>
{/if}

<style>
  .list { display: flex; flex-direction: column; gap: 8px; }
  .nav { display: flex; align-items: center; gap: 4px; }
  .nav .btn { min-height: 30px; padding: 0 8px; }
  .nav span { margin-right: auto; }
</style>
