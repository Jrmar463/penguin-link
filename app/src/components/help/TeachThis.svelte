<script lang="ts">
  // "Teach this" (segment F3): notes for the screen that is open, for a
  // teacher who may be learning alongside the class. Teacher view only.
  import { app, WORKSPACES } from '../../lib/app.svelte';
  import { LEARN } from '../../lib/learn';
  import { teachFor } from '../../lib/teach';
  import { ui } from '../../lib/ui.svelte';
  import { SETUP_PAGES, SETUP_TOOLS } from '../../screens/setup/pages';
  import { setup } from '../../screens/setup/state.svelte';
  import LearnMore from './LearnMore.svelte';

  const page = $derived(app.screen === 'setup' ? SETUP_PAGES.find((p) => p.id === setup.page) : undefined);
  const notes = $derived(teachFor(app.screen, app.screen === 'setup' ? setup.page : undefined, page?.teach));
  const title = $derived(
    app.screen === 'setup'
      ? `Setup › ${(page ?? SETUP_TOOLS.find((t) => t.id === setup.page))?.label ?? ''}`
      : (WORKSPACES.find((w) => w.id === app.screen)?.label ?? ''),
  );
  const pageOnly = $derived(app.screen === 'setup' && notes?.key === 'setup' && !!page);

  // Leaving Teacher view closes it.
  $effect(() => {
    if (app.view !== 'teacher') ui.teach = false;
  });
</script>

{#if ui.teach && app.view === 'teacher'}
  <aside class="teach" aria-labelledby="teach-title">
    <header>
      <span class="label">Teach this</span>
      <h2 id="teach-title">{title}</h2>
      <button class="btn ghost close" aria-label="Close Teach this" onclick={() => (ui.teach = false)}>✕</button>
    </header>
    {#if notes}
      {@const t = notes.teach}
      {#if pageOnly}<p class="small muted">Notes for this page come with it. Here are the ones for all of Setup.</p>{/if}
      <section>
        <h3>What it does</h3>
        <p>{t.what}</p>
        {#if t.time}<p class="small muted">Takes about {t.time}.</p>{/if}
      </section>
      <section>
        <h3>What to say</h3>
        <ol>{#each t.say as s}<li>{s}</li>{/each}</ol>
      </section>
      <section>
        <h3>Common mistakes</h3>
        <ul>{#each t.mistakes as m}<li>{m}</li>{/each}</ul>
      </section>
      {#if t.words?.length}
        <section>
          <h3>Words to explain</h3>
          {#each t.words.filter((w) => LEARN[w]) as w}<LearnMore id={w} />{/each}
        </section>
      {/if}
    {:else}
      <p class="muted">Notes for this screen come when it is built.</p>
    {/if}
  </aside>
{/if}

<style>
  .teach {
    position: fixed; right: 0; top: 52px; bottom: 0; width: 360px; z-index: 40; overflow: auto;
    background: var(--panel); border-left: 2px solid var(--ws); box-shadow: -12px 0 30px rgba(0, 0, 0, 0.35);
    padding: 16px 18px; display: flex; flex-direction: column; gap: 14px;
  }
  header { position: relative; display: flex; flex-direction: column; gap: 2px; padding-right: 36px; }
  h2 { font-size: 20px; color: var(--ws); }
  .close { position: absolute; right: -6px; top: -6px; }
  section { display: flex; flex-direction: column; gap: 6px; }
  h3 { font-size: 15px; }
  p { margin: 0; font-size: 14px; }
  ol, ul { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 6px; font-size: 14px; }
</style>
