<script lang="ts">
  // History and backups (segment F1). Every change to the drone's settings,
  // newest first, each with Undo. Backups per drone: make, download (for
  // Penguin Link, Mission Planner or QGroundControl), load a file, compare
  // and restore. Restores and the Penguin baseline are one undoable step.
  import { app } from '../../../lib/app.svelte';
  import { core, type SettingsReply } from '../../../lib/core.svelte';
  import { download, settings } from '../../../lib/settings.svelte';
  import {
    KIND_LABEL,
    describeChange,
    fileName,
    toParamFile,
    undoLabel,
    when,
    type BackupRow,
    type CompareResult,
    type HistoryEntry,
  } from '../../../lib/settingsText';
  import Compare from '../../../components/settings/Compare.svelte';
  import Problems from '../../../components/settings/Problems.svelte';

  const canEdit = $derived(app.view === 'teacher');
  const connected = $derived(core.connected);
  const SHOW = 25;

  let showAll = $state(false);
  let open = $state<Record<number, boolean>>({});
  let busy = $state<number | string | null>(null);
  let undoReply = $state<{ id: number; reply: SettingsReply } | null>(null);
  let compare = $state<{ result: CompareResult; title: string; kind: 'restore' | 'baseline' } | null>(null);
  let note = $state('');
  let backupName = $state('');
  let renaming = $state<string | null>(null);
  let newName = $state('');
  let confirmDelete = $state<string | null>(null);
  let fileInput = $state<HTMLInputElement>();

  const entries = $derived(showAll ? settings.history : settings.history.slice(0, SHOW));
  const byId = $derived(new Map(settings.history.map((e) => [e.id, e])));

  async function undo(e: HistoryEntry, force = false) {
    busy = e.id;
    const reply = await settings.undo(e, force);
    busy = null;
    undoReply = reply.ok ? null : { id: e.id, reply };
  }

  async function makeBackup() {
    busy = 'backup';
    const r = await settings.makeBackup(backupName);
    busy = null;
    note = r.ok ? `Backup saved: ${r.backup.name}` : (r.error ?? "Couldn't make a backup");
    if (r.ok) backupName = '';
  }

  async function save(b: BackupRow, kind: 'json' | 'mp' | 'qgc') {
    const r = await settings.getBackup(b.id);
    if (!r.ok) return (note = r.error ?? "Couldn't read that backup");
    if (kind === 'json') download(fileName(b.name, 'json'), JSON.stringify(r.file, null, 1));
    else download(fileName(b.name, kind === 'mp' ? 'param' : 'params'), toParamFile(r.file.params, kind), 'text/plain');
  }

  async function showCompare(args: Parameters<typeof settings.compare>[0], title: string, kind: 'restore' | 'baseline') {
    note = '';
    const r = await settings.compare(args);
    if (!r.ok) return (note = r.error ?? "Couldn't compare");
    if (r.source.kind === 'baseline')
      title = `Penguin baseline (${r.source.mode === 'radio' ? 'with a radio controller' : 'no radio controller'})`;
    compare = { result: r, title, kind };
  }

  async function loadFile(e: Event) {
    const f = (e.currentTarget as HTMLInputElement).files?.[0];
    if (!f) return;
    const text = await f.text();
    (e.currentTarget as HTMLInputElement).value = '';
    await showCompare({ against: 'file', text }, `Load ${f.name}`, 'restore');
  }

  async function rename(b: BackupRow) {
    const r = await settings.renameBackup(b.id, newName);
    if (r.ok) renaming = null;
    else note = r.error ?? "Couldn't rename it";
  }

  async function remove(b: BackupRow) {
    const r = await settings.deleteBackup(b.id);
    confirmDelete = null;
    note = r.ok ? `Deleted ${b.name}` : (r.error ?? "Couldn't delete it");
  }

  function undoneText(e: HistoryEntry) {
    if (e.undone_by === 0) return 'Undone';
    const by = e.undone_by !== null ? byId.get(e.undone_by) : null;
    return by ? `Undone ${when(by.t)}` : 'Undone';
  }
</script>

{#if !connected}
  <p class="muted">Connect to a drone (or the practice drone) to see its settings history.</p>
{:else if !settings.loaded}
  <p class="muted">Reading the drone's settings… ({core.s?.settings?.count ?? 0} of {core.s?.settings?.total || '?'})</p>
{:else}
  {#if !canEdit}
    <p class="note small">You can look at everything here. To undo, restore or delete, switch to <b>Teacher</b> view at the top.</p>
  {/if}

  {#if compare}
    {#key compare}
      <Compare result={compare.result} title={compare.title} kind={compare.kind} {canEdit} onClose={() => (compare = null)} />
    {/key}
  {/if}

  <div class="cols">
    <section class="col" aria-labelledby="h-history" data-search-id="history:changes">
      <h2 id="h-history">Changes</h2>
      <p class="small muted">Newest first. Undo puts the settings back the way they were, and Undo itself can be undone.</p>
      {#if settings.history.length === 0}
        <div class="empty">No changes yet. When a page changes a setting, it shows up here with an Undo button.</div>
      {/if}
      <ol class="list">
        {#each entries as e (e.id)}
          <li class="entry" class:undone={e.undone_by !== null} class:outside={e.kind === 'outside'}>
            <div class="top">
              <span class="chip kind-{e.kind}">{KIND_LABEL[e.kind]}</span>
              <b class="what">{e.label}</b>
              <span class="small muted">{when(e.t)}{e.who ? ` · ${e.who}` : ''}</span>
            </div>
            <ul class="changes">
              {#each open[e.id] ? e.changes : e.changes.slice(0, 3) as c}
                <li>{describeChange(c, settings.info[c.name])} <span class="mono small muted">{c.name}</span></li>
              {/each}
              {#if e.changes.length > 3 && !open[e.id]}
                <li class="plain"><button class="btn ghost small" onclick={() => (open[e.id] = true)}>and {e.changes.length - 3} more</button></li>
              {/if}
            </ul>
            {#if e.reboot.length}<p class="small muted">Needed a restart: {e.reboot.join(', ')}</p>{/if}
            <div class="actions">
              {#if e.undone_by !== null}
                <span class="small muted">{undoneText(e)}</span>
              {:else}
                <button class="btn" disabled={!canEdit || busy === e.id} onclick={() => undo(e)}>{undoLabel(e)}</button>
              {/if}
            </div>
            {#if undoReply?.id === e.id}
              <Problems reply={undoReply.reply} action="Undo anyway" onOverride={() => undo(e, true)} onClose={() => (undoReply = null)} />
            {/if}
          </li>
        {/each}
      </ol>
      {#if settings.history.length > SHOW && !showAll}
        <button class="btn ghost" onclick={() => (showAll = true)}>Show all {settings.history.length}</button>
      {/if}
    </section>

    <section class="col" aria-labelledby="h-backups">
      <h2 id="h-backups">Backups</h2>
      <p class="small muted">A backup saves every setting of {core.s?.settings?.drone?.label ?? 'this drone'} in one file. Make one before a big change.</p>
      <form class="make" data-search-id="history:backup" onsubmit={(e) => { e.preventDefault(); makeBackup(); }}>
        <input placeholder="Name, like Lesson 3" bind:value={backupName} maxlength="80" aria-label="Backup name" />
        <button class="btn primary" disabled={busy === 'backup'}>Make a backup</button>
      </form>
      <div class="row" data-search-id="history:load">
        <button class="btn" onclick={() => fileInput?.click()}>Load a settings file…</button>
        <input bind:this={fileInput} type="file" accept=".json,.param,.params,.parm,.txt" hidden onchange={loadFile} />
        <span class="small muted">Penguin Link backups, and files from Mission Planner (.param) or QGroundControl (.params).</span>
      </div>
      <div class="row" data-search-id="history:baseline">
        <button class="btn" onclick={() => showCompare({ against: 'baseline' }, 'Penguin baseline', 'baseline')}>Compare with Penguin baseline</button>
        <span class="small muted">
          The classroom safety setup: what the drone does if it loses the app or the radio, and its height limit
          ({core.s?.radio_required ? 'with a radio controller' : 'no radio controller'}).
        </span>
      </div>
      {#if note}<p class="note small" role="status">{note}</p>{/if}

      {#if settings.backups.length === 0}
        <div class="empty">No backups of this drone yet.</div>
      {/if}
      <ul class="list">
        {#each settings.backups as b (b.id)}
          <li class="backup">
            {#if renaming === b.id}
              <form class="make" onsubmit={(e) => { e.preventDefault(); rename(b); }}>
                <!-- svelte-ignore a11y_autofocus -->
                <input bind:value={newName} maxlength="80" aria-label="New name" autofocus />
                <button class="btn">Save</button>
                <button type="button" class="btn ghost" onclick={() => (renaming = null)}>Cancel</button>
              </form>
            {:else}
              <div class="top">
                {#if b.auto}<span class="chip">Automatic</span>{/if}
                <b class="what">{b.name}</b>
                <span class="small muted">{when(b.created)} · {b.count} settings</span>
              </div>
            {/if}
            <div class="actions">
              <button class="btn" onclick={() => showCompare({ against: 'backup', id: b.id }, `Restore: ${b.name}`, 'restore')}>Compare and restore</button>
              <details class="more">
                <summary class="btn ghost">Download</summary>
                <div class="menu">
                  <button class="btn ghost" onclick={() => save(b, 'json')}>Penguin Link backup (.json)</button>
                  <button class="btn ghost" onclick={() => save(b, 'mp')}>Mission Planner (.param)</button>
                  <button class="btn ghost" onclick={() => save(b, 'qgc')}>QGroundControl (.params)</button>
                </div>
              </details>
              <button class="btn ghost" disabled={!canEdit} onclick={() => { renaming = b.id; newName = b.name; }}>Rename</button>
              {#if confirmDelete === b.id}
                <button class="btn danger" onclick={() => remove(b)}>Delete for good</button>
                <button class="btn ghost" onclick={() => (confirmDelete = null)}>Keep</button>
              {:else}
                <button class="btn ghost" disabled={!canEdit} onclick={() => (confirmDelete = b.id)}>Delete</button>
              {/if}
            </div>
          </li>
        {/each}
      </ul>
    </section>
  </div>
{/if}

<style>
  .cols { min-width: 0; display: grid; grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr); gap: 20px; align-items: start; }
  .col { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
  h2 { font-size: 19px; }
  p { margin: 0; }
  .list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  .entry, .backup { padding: 10px 12px; border-radius: 12px; background: var(--well); border: 1px solid var(--line); display: flex; flex-direction: column; gap: 6px; }
  .entry.undone { opacity: 0.65; }
  .entry.outside { border-color: #8a6a2a; }
  .top { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
  .what { flex: 1; min-width: 10ch; }
  .changes { margin: 0; padding-left: 18px; font-size: 14px; display: flex; flex-direction: column; gap: 2px; }
  .plain { list-style: none; margin-left: -18px; }
  .make .btn { white-space: nowrap; }
  .actions { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
  .actions .btn { min-height: 34px; }
  .kind-undo { background: #2b3b5a; }
  .kind-outside { background: var(--amber-bg); color: var(--amber); }
  .kind-restore, .kind-baseline { background: #1c4a3a; color: var(--green); }
  .make { display: flex; gap: 6px; }
  .make input { flex: 1; min-width: 0; min-height: 40px; padding: 0 10px; border-radius: 10px; border: 1px solid var(--line2); background: var(--well); color: var(--text); }
  .row { display: flex; flex-direction: column; align-items: flex-start; gap: 4px; }
  .empty { padding: 16px; border: 2px dashed var(--line2); border-radius: 12px; color: var(--dim); text-align: center; }
  .note { padding: 8px 12px; border-radius: 10px; background: var(--well); border: 1px solid var(--line2); }
  .more { position: relative; }
  .more summary { list-style: none; display: inline-flex; align-items: center; cursor: pointer; }
  .more summary::-webkit-details-marker { display: none; }
  .menu { position: absolute; z-index: 5; top: 100%; left: 0; display: flex; flex-direction: column; padding: 6px; border-radius: 12px; background: var(--panel); border: 1px solid var(--line2); box-shadow: 0 10px 24px rgba(0,0,0,.4); white-space: nowrap; }
  .menu .btn { text-align: left; }
  @media (max-width: 1250px) { .cols { grid-template-columns: 1fr; } }
</style>
