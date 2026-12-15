<script lang="ts">
  // Compare the drone with a backup, a file or the Penguin baseline, then
  // apply the ticked rows in one step (Mission Planner's ParamCompare, with
  // the reason for every row that starts unticked).
  import { settings } from '../../lib/settings.svelte';
  import type { SettingsReply } from '../../lib/core.svelte';
  import { label, showValue, type CompareResult, type CompareRow } from '../../lib/settingsText';
  import Problems from './Problems.svelte';
  import { untrack } from 'svelte';

  let { result, title, kind, canEdit, onDone, onClose }: {
    result: CompareResult;
    title: string;
    kind: 'restore' | 'baseline';
    canEdit: boolean;
    onDone?: () => void;
    onClose: () => void;
  } = $props();

  // Ticks start from Core's advice; the parent re-creates this view for a new comparison.
  let picks = $state<Record<string, boolean>>(untrack(() => Object.fromEntries(result.rows.map((r) => [r.name, r.pick]))));
  let busy = $state(false);
  let reply = $state<SettingsReply | null>(null);
  let showAll = $state(false);

  const changes = $derived(result.rows.filter((r) => r.status !== 'missing'));
  const missing = $derived(result.rows.filter((r) => r.status === 'missing'));
  const picked = $derived(changes.filter((r) => picks[r.name]));
  const SHOW = 60;

  function all(on: boolean) {
    for (const r of changes) picks[r.name] = on && r.pick;
  }

  async function apply(force = false) {
    busy = true;
    const want = Object.fromEntries(picked.map((r) => [r.name, r.want]));
    reply = await settings.apply(want, title, kind, force);
    busy = false;
    if (reply.ok) {
      reply = null;
      onDone?.();
      onClose();
    }
  }

  function tag(r: CompareRow) {
    return r.status === 'skip' ? 'Skipped' : r.status === 'calibration' ? 'Calibration' : r.why ? 'Check' : '';
  }
</script>

<section class="compare" aria-label={title}>
  <header>
    <div>
      <h2>{title}</h2>
      <p class="muted small">
        {#if changes.length === 0}
          Nothing to change: the drone already matches ({result.same} settings the same).
        {:else}
          {changes.length} {changes.length === 1 ? 'setting is' : 'settings are'} different. {result.same} already match.
          Tick the ones to change. Penguin Link makes a backup first, and you can undo the whole thing in one step.
        {/if}
      </p>
    </div>
    <button class="btn ghost" onclick={onClose}>Close</button>
  </header>

  {#if changes.length}
    <div class="tools">
      <button class="btn ghost" onclick={() => all(true)}>Tick all the usual ones</button>
      <button class="btn ghost" onclick={() => all(false)}>Untick all</button>
    </div>
    <table>
      <thead><tr><th></th><th>Setting</th><th>Now</th><th>After</th><th></th></tr></thead>
      <tbody>
        {#each showAll ? changes : changes.slice(0, SHOW) as r (r.name)}
          <tr class:off={!picks[r.name]}>
            <td><input type="checkbox" aria-label="Change {r.name}" bind:checked={picks[r.name]} disabled={!canEdit} /></td>
            <td><b>{label(r.name, settings.info[r.name])}</b><span class="mono small muted">{r.name}</span></td>
            <td>{showValue(r.now, settings.info[r.name])}</td>
            <td class="want">{showValue(r.want, settings.info[r.name])}</td>
            <td>{#if tag(r)}<span class="chip" title={r.why}>{tag(r)}</span><span class="small muted why">{r.why}</span>{/if}</td>
          </tr>
        {/each}
      </tbody>
    </table>
    {#if changes.length > SHOW && !showAll}
      <button class="btn ghost" onclick={() => (showAll = true)}>Show all {changes.length}</button>
    {/if}
  {/if}
  {#if missing.length}
    <p class="small muted">
      {missing.length} {missing.length === 1 ? 'setting' : 'settings'} in the file {missing.length === 1 ? "isn't" : "aren't"} on this drone and will be left out:
      <span class="mono">{missing.slice(0, 12).map((r) => r.name).join(', ')}{missing.length > 12 ? '…' : ''}</span>
    </p>
  {/if}

  {#if reply && !reply.ok}
    <Problems {reply} onOverride={() => apply(true)} onClose={() => (reply = null)} />
  {/if}

  {#if changes.length}
    <footer>
      {#if !canEdit}<span class="small muted">Switch to Teacher view to change settings.</span>{/if}
      <span class="grow"></span>
      <button class="btn primary" disabled={!canEdit || busy || picked.length === 0} onclick={() => apply()}>
        {busy ? 'Changing…' : `Change ${picked.length} ${picked.length === 1 ? 'setting' : 'settings'}`}
      </button>
    </footer>
  {/if}
</section>

<style>
  .compare { display: flex; flex-direction: column; gap: 10px; padding: 14px; border-radius: 14px; background: var(--well); border: 1px solid var(--line2); }
  header { display: flex; align-items: flex-start; gap: 12px; }
  header > div { flex: 1; }
  h2 { font-size: 19px; }
  p { margin: 4px 0 0; }
  .tools { display: flex; gap: 4px; }
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th { text-align: left; font-size: 12px; color: var(--dim); padding: 4px 8px; }
  td { padding: 6px 8px; border-top: 1px solid var(--line); vertical-align: top; }
  td b { display: block; }
  td:first-child { width: 28px; }
  .want { color: var(--cyan); font-weight: 600; }
  tr.off td { opacity: 0.55; }
  tr.off td:first-child { opacity: 1; }
  .why { display: block; margin-top: 2px; max-width: 32ch; }
  footer { display: flex; align-items: center; gap: 10px; }
  .grow { flex: 1; }
  input[type='checkbox'] { width: 18px; height: 18px; }
</style>
