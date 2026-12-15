<script lang="ts">
  import { DEVICE_CARDS } from '../../screens/devices/cards';
  // Ctrl K search (segment F3): find any setting, page or word by its
  // plain-English name and jump straight to it. See lib/search.ts.
  import { app, WORKSPACES, type Screen } from '../../lib/app.svelte';
  import { settings } from '../../lib/settings.svelte';
  import { LEARN, learn } from '../../lib/learn';
  import { rankSearch, settingItems, type SearchItem } from '../../lib/search';
  import { flash, ui } from '../../lib/ui.svelte';
  import { SETUP_PAGES, SETUP_TOOLS, type SetupView } from '../../screens/setup/pages';
  import { setup } from '../../screens/setup/state.svelte';
  import LearnMore from './LearnMore.svelte';
  import { untrack } from 'svelte';

  let query = $state('');
  let at = $state(0);
  let shownLearn = $state<string | null>(null);
  let input = $state<HTMLInputElement | null>(null);
  const teacher = $derived(app.view === 'teacher');

  const PREFS: SearchItem[] = [
    { id: 'pref:units', kind: 'app', label: 'Units: feet or metres', where: 'Settings', words: 'units feet metres meters ft m mph km/h speed temperature fahrenheit celsius weight ounces grams imperial metric', go: { prefs: 'units' } },
    { id: 'pref:look', kind: 'app', label: 'Theme: dark or light', where: 'Settings', words: 'theme dark light colour color bright night look', go: { prefs: 'look' } },
    { id: 'pref:text', kind: 'app', label: 'Text size', where: 'Settings', words: 'text font size bigger smaller zoom scale read', go: { prefs: 'look' } },
    { id: 'pref:language', kind: 'app', label: 'Language', where: 'Settings', words: 'language english spanish translate', go: { prefs: 'language' } },
    { id: 'pref:pin', kind: 'app', label: 'Teacher PIN', where: 'Settings', words: 'pin password lock unlock teacher student view code', go: { prefs: 'pin' } },
  ];

  const DEVICE_SEARCH: SearchItem[] = [
    { id: 'devices:connection', kind: 'setting', label: 'Connect a drone', where: 'Devices', words: 'connect usb plug cable com port serial link switch drone disconnect', go: { screen: 'devices', anchor: 'devices:connection' } },
    { id: 'devices:auto', kind: 'setting', label: 'Connect by itself when plugged in', where: 'Devices', words: 'auto connect automatic plug in find', go: { screen: 'devices', anchor: 'devices:auto' } },
    { id: 'devices:manual', kind: 'setting', label: 'Manual link: port, UDP or TCP', where: 'Devices', words: 'manual baud udp tcp 14550 5760 sitl simulator address', teacherOnly: true, go: { screen: 'devices', anchor: 'devices:manual' } },
    { id: 'devices:board', kind: 'setting', label: 'Flight controller board and ports', where: 'Devices', words: 'board uart serial ports telem gps pins hwdef target which board', go: { screen: 'devices', anchor: 'devices:board' } },
    ...DEVICE_CARDS.filter((c) => !c.later).map((c) => ({ id: `devices:${c.id}`, kind: 'setting' as const, label: c.label, where: 'Devices', words: c.words, go: { screen: 'devices', anchor: `devices:${c.id}` } })),
  ];

  const STATIC: SearchItem[] = [
    ...WORKSPACES.map((w) => ({ id: `ws:${w.id}`, kind: 'workspace' as const, label: w.label, where: 'Workspace', about: w.about, go: { screen: w.id } })),
    ...SETUP_PAGES.flatMap((p, i) => [
      { id: `setup:${p.id}`, kind: 'page' as const, label: p.label, where: `Setup › Step ${i + 1}`, words: p.short, about: `${p.about} ${p.coming.join(' ')}`, go: { screen: 'setup', setup: p.id } },
      ...(p.search ?? []).map((e) => ({ id: e.id, kind: 'setting' as const, label: e.label, where: `Setup › ${p.label}`, words: e.words, teacherOnly: e.teacherOnly, go: { screen: 'setup', setup: p.id, anchor: e.id } })),
    ]),
    ...SETUP_TOOLS.flatMap((t) => [
      { id: `setup:${t.id}`, kind: 'tool' as const, label: t.label, where: 'Setup › Tools', words: t.short, about: t.about, go: { screen: 'setup', setup: t.id } },
      ...(t.search ?? []).map((e) => ({ id: e.id, kind: 'tool' as const, label: e.label, where: `Setup › ${t.label}`, words: e.words, teacherOnly: e.teacherOnly, go: { screen: 'setup', setup: t.id, anchor: e.id } })),
    ]),
    ...DEVICE_SEARCH,
    ...PREFS,
    ...Object.entries(LEARN).map(([id, e]) => ({ id: `learn:${id}`, kind: 'learn' as const, label: `What is: ${e.title}`, where: 'Learn more', words: `${e.title} ${e.words ?? ''}`, about: e.kid, go: { learn: id } })),
  ];

  const items = $derived([...STATIC, ...settingItems(settings.params, settings.info)]);
  const results = $derived(rankSearch(items, query, { teacher, limit: 40 }));
  const SUGGEST = ['height limit', 'battery', 'lost radio', 'ports', 'backup', 'baud rate', 'theme', 'units'];
  const KIND: Record<SearchItem['kind'], string> = { setting: 'Setting', page: 'Setup page', tool: 'Tool', workspace: 'Workspace', app: 'App setting', learn: 'Learn' };

  $effect(() => {
    if (!ui.search) return;
    untrack(() => {
      query = '';
      at = 0;
      shownLearn = null;
      // The drone's settings are read when Setup opens; make sure search has them too.
      void settings.sync();
    });
    setTimeout(() => input?.focus());
  });
  $effect(() => {
    void query;
    at = 0;
    shownLearn = null;
  });

  function close() {
    ui.search = false;
  }

  function choose(it: SearchItem | undefined) {
    if (!it) return;
    const g = it.go;
    if ('learn' in g) {
      shownLearn = g.learn;
      return;
    }
    close();
    if ('prefs' in g) {
      ui.openSettings(g.prefs);
      return;
    }
    app.go(g.screen as Screen);
    if (g.setup) setup.open(g.setup as SetupView);
    if (g.anchor || it.kind === 'setting') void flash(it.id);
  }

  function key(e: KeyboardEvent) {
    if (e.key === 'ArrowDown') {
      at = Math.min(at + 1, results.length - 1);
      e.preventDefault();
    } else if (e.key === 'ArrowUp') {
      at = Math.max(at - 1, 0);
      e.preventDefault();
    } else if (e.key === 'Enter') {
      choose(results[at]);
      e.preventDefault();
    } else if (e.key === 'Escape') {
      if (shownLearn) shownLearn = null;
      else close();
      e.preventDefault();
    }
  }
  $effect(() => {
    document.getElementById(`sr-${at}`)?.scrollIntoView({ block: 'nearest' });
  });
</script>

<svelte:window
  onkeydown={(e) => {
    if ((e.ctrlKey || e.metaKey) && !e.altKey && e.code === 'KeyK') {
      e.preventDefault();
      ui.search = !ui.search;
    }
  }}
/>

{#if ui.search}
  <div class="scrim" role="presentation" onclick={close}>
    <!-- svelte-ignore a11y_click_events_have_key_events -->
    <div class="hud box" role="dialog" aria-modal="true" aria-label="Search" tabindex="-1" onclick={(e) => e.stopPropagation()}>
      <div class="bar">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="M20 20l-4-4" /></svg>
        <input
          bind:this={input}
          bind:value={query}
          onkeydown={key}
          placeholder="Search settings, pages and words, like height limit"
          aria-label="Search"
          role="combobox"
          aria-expanded={results.length > 0}
          aria-controls="search-results"
          aria-activedescendant={results.length ? `sr-${at}` : undefined}
          autocomplete="off"
          spellcheck="false"
        />
        <kbd>Esc</kbd>
      </div>

      {#if shownLearn && learn(shownLearn)}
        {@const e = learn(shownLearn)!}
        <div class="learn">
          <h3>{e.title}</h3>
          <p>{e.kid}</p>
          {#if e.teacher && teacher}<p class="muted small"><b>For teachers:</b> {e.teacher}</p>{/if}
          <button class="btn ghost" onclick={() => (shownLearn = null)}>‹ Back to results</button>
        </div>
      {:else if !query.trim()}
        <div class="hint">
          <p class="muted">Type what you want in your own words. Try:</p>
          <div class="chips">
            {#each SUGGEST as s}<button class="chip" onclick={() => (query = s)}>{s}</button>{/each}
          </div>
          <p class="small muted">Use ↑ and ↓ to pick, Enter to go there. Ctrl K opens this from anywhere.</p>
        </div>
      {:else if results.length === 0}
        <div class="hint">
          <p><b>Nothing found for "{query}".</b></p>
          <p class="muted small">Try fewer words, or another way to say it. {#if !settings.loaded}The drone's own settings show up once a drone is connected.{/if}</p>
        </div>
      {:else}
        <ul id="search-results" role="listbox" aria-label="Results">
          {#each results as r, i (r.id)}
            <li id="sr-{i}" role="option" aria-selected={i === at}>
              <button class:on={i === at} onclick={() => choose(r)} onmousemove={() => (at = i)}>
                <span class="txt">
                  <b>{r.label}</b>
                  <span class="small muted">{r.where}{#if r.kind === 'setting' && r.id.startsWith('param:')}{' · '}<span class="mono">{r.id.slice(6)}</span>{/if}</span>
                </span>
                {#if r.teacherOnly && !teacher}<span class="tag">Teacher changes it</span>{/if}
                <span class="kind small">{KIND[r.kind]}</span>
              </button>
            </li>
          {/each}
        </ul>
      {/if}
      <LearnMore label="How search works" text="It looks at names, the page each thing is on, code names like FENCE_ALT_MAX and the notes. Words like height also find altitude." />
    </div>
  </div>
{/if}

<style>
  .scrim { position: fixed; inset: 0; background: rgba(3, 8, 16, 0.6); display: flex; justify-content: center; align-items: flex-start; padding-top: calc(10vh / var(--zoom, 1)); z-index: 70; }
  .box { width: min(640px, 92vw); max-height: calc(72vh / var(--zoom, 1)); padding: 14px; display: flex; flex-direction: column; gap: 10px; }
  .bar { display: flex; align-items: center; gap: 10px; padding: 0 12px; border-radius: 12px; border: 1px solid var(--line2); background: var(--well); color: var(--dim); }
  .bar input { flex: 1; border: 0; background: none; min-height: 48px; font-size: 17px; padding: 0; outline: none; }
  kbd { font: 600 11px var(--mono); padding: 2px 6px; border-radius: 6px; border: 1px solid var(--line2); color: var(--dim); }
  ul { list-style: none; margin: 0; padding: 0; overflow: auto; display: flex; flex-direction: column; gap: 2px; }
  li button { width: 100%; display: flex; align-items: center; gap: 10px; padding: 8px 10px; border: 0; border-radius: 10px; background: none; text-align: left; }
  li button.on { background: color-mix(in srgb, var(--cyan) 14%, transparent); box-shadow: inset 3px 0 0 var(--cyan); }
  .txt { flex: 1; min-width: 0; display: flex; flex-direction: column; }
  .txt b { font-size: 15px; }
  .kind { color: var(--dim); font-weight: 700; flex: none; }
  .tag { font-size: 11px; font-weight: 700; color: var(--amber); flex: none; }
  .hint, .learn { display: flex; flex-direction: column; gap: 8px; padding: 4px 4px 8px; }
  .hint p, .learn p { margin: 0; }
  .chips { display: flex; gap: 6px; flex-wrap: wrap; }
  .chips .chip { border: 1px solid var(--line2); cursor: pointer; }
  .learn h3 { font-size: 18px; }
  .learn p { font-size: 15px; max-width: 60ch; }
  .learn .btn { align-self: flex-start; }
</style>
