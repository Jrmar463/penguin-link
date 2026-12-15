<script lang="ts">
  // All settings (segment F1): every setting the flight controller has, with
  // ArduPilot's own name, units, range and choices for it. Like Mission
  // Planner's full parameter list, changes wait (highlighted) until you
  // review them as "old → new" and save them together, as one Undo step.
  // Plain-English names for students come in segment S6.
  import { app } from '../../../lib/app.svelte';
  import { core, type SettingsReply } from '../../../lib/core.svelte';
  import { settings } from '../../../lib/settings.svelte';
  import {
    bitsOn,
    groupOf,
    label,
    outOfRange,
    same,
    searchParams,
    showValue,
    tidy,
    type ParamInfo,
  } from '../../../lib/settingsText';
  import Problems from '../../../components/settings/Problems.svelte';
  import { ui } from '../../../lib/ui.svelte';

  const canEdit = $derived(app.view === 'teacher');
  const PAGE = 80;

  let query = $state('');
  let advanced = $state(false);
  let onlyChanged = $state(false);
  let limit = $state(PAGE);
  let staged = $state<Record<string, number>>({});
  let open = $state<Record<string, boolean>>({});
  let reviewing = $state(false);
  let busy = $state(false);
  let reply = $state<SettingsReply | null>(null);
  let refreshNote = $state('');

  const names = $derived(Object.keys(settings.params).sort());
  const changedHere = $derived(new Set(settings.history.flatMap((e) => e.changes.map((c) => c.name))));
  const shown = $derived.by(() => {
    let list = names;
    if (!advanced && !query) list = list.filter((n) => !settings.info[n]?.advanced);
    if (onlyChanged) list = list.filter((n) => changedHere.has(n));
    return searchParams(list, settings.info, query);
  });
  const stagedNames = $derived(Object.keys(staged));
  const review = $derived(
    stagedNames.map((n) => ({
      name: n,
      old: settings.params[n],
      new: staged[n],
      warn: outOfRange(staged[n], settings.info[n]),
      reboot: !!settings.info[n]?.reboot,
    })),
  );

  // Ctrl K search picked a setting: show just that one, opened up.
  $effect(() => {
    const r = ui.reveal;
    if (!r?.id.startsWith('param:')) return;
    const name = r.id.slice(6);
    query = name;
    onlyChanged = false;
    open[name] = true;
  });

  $effect(() => {
    void query;
    void advanced;
    void onlyChanged;
    limit = PAGE;
  });

  function stage(name: string, raw: string | number) {
    const v = typeof raw === 'number' ? raw : raw.trim() === '' ? NaN : Number(raw);
    if (Number.isFinite(v) && same(v, settings.params[name])) {
      delete staged[name];
      return;
    }
    staged[name] = v;
  }

  function toggleBit(name: string, bit: number, on: boolean) {
    const cur = staged[name] ?? settings.params[name];
    const has = Math.floor(cur / 2 ** bit) % 2 === 1;
    if (has !== on) stage(name, cur + (on ? 1 : -1) * 2 ** bit);
  }

  function choices(i: ParamInfo | undefined) {
    return i?.v && !i.b && !i.r ? Object.entries(i.v).map(([v, l]) => ({ v: Number(v), l })).sort((a, b) => a.v - b.v) : null;
  }

  async function saveAll(force = false) {
    busy = true;
    const groups = [...new Set(stagedNames.map(groupOf))];
    const lbl =
      stagedNames.length === 1
        ? `All settings: ${label(stagedNames[0], settings.info[stagedNames[0]])}`
        : `All settings: ${stagedNames.length} changes (${groups.slice(0, 3).join(', ')}${groups.length > 3 ? '…' : ''})`;
    reply = await settings.save({ ...staged }, { label: lbl, allowOutOfRange: force });
    busy = false;
    if (reply.ok) {
      staged = {};
      reviewing = false;
      reply = null;
    }
  }

  async function readAgain() {
    refreshNote = 'Reading every setting from the drone…';
    const r = await settings.refresh();
    refreshNote = r.ok
      ? r.outside
        ? `Done. ${r.outside.changes.length} changed outside Penguin Link since last time: they are in History.`
        : 'Done. Nothing changed outside Penguin Link.'
      : (r.error ?? "Couldn't read the settings");
  }
</script>

{#if !core.connected}
  <p class="muted">Connect to a drone (or the practice drone) to see its settings.</p>
{:else if !settings.loaded || !names.length}
  <p class="muted">Reading the drone's settings… ({core.s?.settings?.count ?? 0} of {core.s?.settings?.total || '?'})</p>
{:else}
  {#if !canEdit}
    <p class="note small">You can look at every setting. To change them, switch to <b>Teacher</b> view at the top.</p>
  {/if}
  <div class="bar">
    <input class="search" type="search" placeholder="Search, like fence height or FENCE_ALT" bind:value={query} aria-label="Search settings" />
    <label class="tick"><input type="checkbox" bind:checked={advanced} /> Show advanced</label>
    <label class="tick"><input type="checkbox" bind:checked={onlyChanged} /> Only ones changed in History</label>
    <span class="grow"></span>
    <button class="btn" onclick={readAgain} disabled={settings.loading}>Read again from the drone</button>
  </div>
  <p class="small muted">
    {shown.length} of {names.length} settings{!advanced && !query ? ' (advanced ones hidden)' : ''}.
    {#if refreshNote}<span role="status"> {refreshNote}</span>{/if}
  </p>

  <ul class="params">
    {#each shown.slice(0, limit) as name (name)}
      {@const i = settings.info[name]}
      {@const value = staged[name] ?? settings.params[name]}
      {@const opts = choices(i)}
      <li class:staged={name in staged} data-search-id="param:{name}">
        <button class="name" onclick={() => (open[name] = !open[name])} aria-expanded={!!open[name]}>
          <b>{label(name, i)}</b>
          <span class="mono small muted">{name}</span>
        </button>
        <div class="value">
          {#if i?.readonly || !canEdit}
            <span class="ro">{showValue(settings.params[name], i)}</span>
          {:else if opts}
            <select aria-label={name} value={String(tidy(value))} onchange={(e) => stage(name, e.currentTarget.value)}>
              {#if !opts.some((o) => same(o.v, value))}<option value={String(tidy(value))}>{tidy(value)}</option>{/if}
              {#each opts as o}<option value={String(o.v)}>{o.v}: {o.l}</option>{/each}
            </select>
          {:else}
            <input
              aria-label={name}
              inputmode="decimal"
              value={Number.isFinite(value) ? String(tidy(value)) : ''}
              onchange={(e) => stage(name, e.currentTarget.value)}
            />
            {#if i?.u}<span class="unit small muted">{i.u}</span>{/if}
          {/if}
          {#if name in staged}
            <button class="btn ghost small" title="Put it back" onclick={() => delete staged[name]}>↺</button>
          {/if}
        </div>
        {#if open[name]}
          <div class="more small">
            {#if i?.d}<p>{i.d}</p>{/if}
            <p class="muted">
              {#if i?.r}Usual range {tidy(i.r[0])} to {tidy(i.r[1])}{i.u ? ` ${i.u}` : ''}. {/if}
              {#if i?.reboot}Works after the drone restarts. {/if}
              {#if i?.calibration}Set by a calibration. {/if}
              {#if i?.readonly}Read-only. {/if}
              {#if !i}No notes for this setting.{/if}
            </p>
            {#if i?.b}
              <div class="bits">
                {#each Object.entries(i.b) as [bit, l]}
                  <label class="tick">
                    <input
                      type="checkbox"
                      checked={Math.floor(value / 2 ** Number(bit)) % 2 === 1}
                      disabled={!canEdit || !!i.readonly}
                      onchange={(e) => toggleBit(name, Number(bit), e.currentTarget.checked)}
                    />
                    {l}
                  </label>
                {/each}
              </div>
              <p class="muted">On now: {bitsOn(value, i).join(', ') || 'none'}</p>
            {/if}
          </div>
        {/if}
      </li>
    {/each}
  </ul>
  {#if shown.length > limit}
    <button class="btn ghost" onclick={() => (limit += PAGE * 2)}>Show more ({shown.length - limit} left)</button>
  {/if}

  {#if stagedNames.length}
    <div class="pending" role="region" aria-label="Changes not saved yet">
      {#if reviewing}
        <h2>Check before saving</h2>
        <ul class="review">
          {#each review as c}
            <li>
              <b>{label(c.name, settings.info[c.name])}</b>: {showValue(c.old, settings.info[c.name])} → <b class="new">{Number.isFinite(c.new) ? showValue(c.new, settings.info[c.name]) : 'not a number'}</b>
              {#if c.warn}<span class="warn-text">{c.warn}</span>{/if}
              {#if c.reboot}<span class="small muted">Works after a restart.</span>{/if}
            </li>
          {/each}
        </ul>
        {#if reply && !reply.ok}
          <Problems {reply} onOverride={() => saveAll(true)} onClose={() => (reply = null)} />
        {/if}
        <div class="row">
          <button class="btn primary" disabled={busy} onclick={() => saveAll()}>{busy ? 'Saving…' : `Save ${stagedNames.length} ${stagedNames.length === 1 ? 'change' : 'changes'}`}</button>
          <button class="btn ghost" onclick={() => (reviewing = false)}>Keep editing</button>
        </div>
      {:else}
        <div class="row">
          <b>{stagedNames.length} {stagedNames.length === 1 ? 'change is' : 'changes are'} not saved yet</b>
          <span class="grow"></span>
          <button class="btn ghost" onclick={() => (staged = {})}>Forget them</button>
          <button class="btn primary" onclick={() => (reviewing = true)}>Review and save</button>
        </div>
      {/if}
    </div>
  {/if}
{/if}

<style>
  .bar { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
  .search { flex: 1; min-width: 260px; min-height: 40px; padding: 0 12px; border-radius: 10px; border: 1px solid var(--line2); background: var(--well); color: var(--text); font-size: 15px; }
  .tick { display: inline-flex; align-items: center; gap: 6px; font-size: 14px; }
  .grow { flex: 1; }
  p { margin: 0; }
  .note { padding: 8px 12px; border-radius: 10px; background: var(--well); border: 1px solid var(--line2); }
  .params { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
  .params > li { display: grid; grid-template-columns: minmax(0, 1fr) 300px; gap: 4px 12px; padding: 6px 8px; border-top: 1px solid var(--line); align-items: center; }
  .params > li.staged { background: color-mix(in srgb, var(--amber) 10%, transparent); box-shadow: inset 3px 0 0 var(--amber); }
  .name { display: flex; flex-direction: column; align-items: flex-start; background: none; border: 0; padding: 2px 0; text-align: left; color: var(--text); min-width: 0; }
  .name b { font-size: 14px; }
  .value { display: flex; align-items: center; gap: 6px; }
  .value input, .value select { flex: 1; min-height: 34px; padding: 0 8px; border-radius: 8px; border: 1px solid var(--line2); background: var(--well); color: var(--text); font: 14px var(--mono); min-width: 0; }
  .unit { min-width: 4ch; }
  .ro { font-family: var(--mono); font-size: 14px; color: var(--dim); }
  .more { grid-column: 1 / -1; display: flex; flex-direction: column; gap: 6px; padding: 4px 0 6px; max-width: 90ch; }
  .bits { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 4px 12px; }
  .pending { position: sticky; bottom: 0; z-index: 3; padding: 12px; border-radius: 12px; background: var(--panel); border: 1px solid var(--amber); box-shadow: 0 -8px 24px rgba(0,0,0,.35); display: flex; flex-direction: column; gap: 8px; }
  .pending h2 { font-size: 17px; }
  .review { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 4px; max-height: 240px; overflow: auto; font-size: 14px; }
  .new { color: var(--cyan); }
  .warn-text { display: block; color: var(--amber); font-size: 13px; }
  .row { display: flex; gap: 8px; align-items: center; }
</style>
