<script lang="ts">
  // "Saved. Undo" bar: shows for a while after any settings change, on every Setup page.
  import { settings } from '../../lib/settings.svelte';
  import { KIND_LABEL, describeChange, undoLabel } from '../../lib/settingsText';
  import { setup } from '../../screens/setup/state.svelte';
  import Problems from './Problems.svelte';
  import type { SettingsReply } from '../../lib/core.svelte';

  const SHOW_MS = 20000;
  let now = $state(Date.now());
  let busy = $state(false);
  let reply = $state<SettingsReply | null>(null);
  $effect(() => {
    const t = setInterval(() => (now = Date.now()), 1000);
    return () => clearInterval(t);
  });
  const last = $derived(settings.last && now - settings.last.t < SHOW_MS ? settings.last : null);
  const entry = $derived(last ? (settings.history.find((e) => e.id === last.entry.id) ?? last.entry) : null);

  async function undo(force = false) {
    if (!entry) return;
    busy = true;
    reply = await settings.undo(entry, force);
    busy = false;
    if (reply.ok) reply = null;
  }
</script>

{#if entry && setup.page !== 'history'}
  <div class="bar" role="status">
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><path d="M5 12l5 5L20 7" /></svg>
    <div class="what">
      <b>{entry.kind === 'undo' ? entry.label : `${KIND_LABEL[entry.kind]}: ${entry.label}`}</b>
      <span class="small muted">
        {#if entry.changes.length === 1}{describeChange(entry.changes[0], settings.info[entry.changes[0].name])}{:else}{entry.changes.length} settings{/if}
      </span>
    </div>
    {#if entry.undone_by === null}
      <button class="btn" disabled={busy} onclick={() => undo()}>{undoLabel(entry)}</button>
    {/if}
    <button class="btn ghost" onclick={() => setup.open('history')}>History</button>
    <button class="btn ghost" aria-label="Close" onclick={() => (settings.last = null)}>✕</button>
  </div>
  {#if reply && !reply.ok}
    <Problems {reply} action="Undo anyway" onOverride={() => undo(true)} onClose={() => (reply = null)} />
  {/if}
{/if}

<style>
  .bar {
    display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: 12px;
    background: color-mix(in srgb, var(--green) 10%, var(--well)); border: 1px solid color-mix(in srgb, var(--green) 45%, transparent);
  }
  .bar > svg { color: var(--green); flex: none; }
  .what { flex: 1; display: flex; flex-direction: column; min-width: 0; }
  .what span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
