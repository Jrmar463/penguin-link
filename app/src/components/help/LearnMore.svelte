<script lang="ts">
  // "Learn more": a short, kid-level explanation that opens in place, plus a
  // note for teachers in Teacher view. Give it a LEARN id or the text itself.
  import { app } from '../../lib/app.svelte';
  import { learn } from '../../lib/learn';

  let { id, text, teacher, label = 'Learn more' }: { id?: string; text?: string; teacher?: string; label?: string } = $props();
  let open = $state(false);
  const entry = $derived(learn(id));
  const kid = $derived(entry?.kid ?? text ?? '');
  const note = $derived(teacher ?? entry?.teacher ?? '');
  const uid = `learn-${Math.random().toString(36).slice(2, 8)}`;
</script>

{#if kid}
  <div class="learn">
    <button class="toggle" aria-expanded={open} aria-controls={uid} onclick={() => (open = !open)}>
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8h.01" /></svg>
      {label}{entry && label === 'Learn more' ? `: ${entry.title}` : ''}
      <span class="chev" aria-hidden="true">{open ? '▴' : '▾'}</span>
    </button>
    {#if open}
      <div class="body" id={uid}>
        <p>{kid}</p>
        {#if note && app.view === 'teacher'}
          <p class="teacher"><b>For teachers:</b> {note}</p>
        {/if}
      </div>
    {/if}
  </div>
{/if}

<style>
  .learn { display: flex; flex-direction: column; gap: 6px; }
  .toggle {
    align-self: flex-start; display: inline-flex; align-items: center; gap: 6px; border: 0; background: none;
    padding: 2px 0; color: var(--link); font-weight: 700; font-size: 13px; text-align: left;
  }
  .chev { font-size: 11px; }
  .toggle svg { flex: none; }
  .body { padding: 8px 12px; border-radius: 10px; background: var(--well); display: flex; flex-direction: column; gap: 6px; max-width: 70ch; }
  p { margin: 0; font-size: 14px; color: var(--text); font-weight: 500; }
  .teacher { color: var(--dim); font-size: 13px; }
</style>
