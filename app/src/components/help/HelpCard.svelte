<script lang="ts">
  // The shared help card (segment F3). Every check, warning and refusal in
  // the app uses it: what happened, why it matters, how to fix it (a Fix
  // button when the app can), and Learn more. See lib/help.ts.
  import { app } from '../../lib/app.svelte';
  import { setup } from '../../screens/setup/state.svelte';
  import type { Fix, Help } from '../../lib/help';
  import { LEARN } from '../../lib/learn';
  import LearnMore from './LearnMore.svelte';

  let { help, compact = false, onclose }: { help: Help; compact?: boolean; onclose?: () => void } = $props();
  let busy = $state(false);
  // Small spaces (the drone panel, pop-ups) show what happened and the Fix
  // button first; why and how open with one click.
  let more = $state(false);
  const open = $derived(!compact || more);
  const hasMore = $derived(!!(help.why || help.steps?.length || help.learn || (help.teacher && app.view === 'teacher')));
  const teacher = $derived(app.view === 'teacher');
  const TITLE = { stop: 'Stop', warn: 'Check this', info: 'Good to know', ok: 'All good' };

  async function press(f: Fix) {
    busy = true;
    try {
      if (f.run) await f.run();
      else if (f.go === 'teacher') await app.setView('teacher');
      else if (f.go === 'home') app.go('home');
      else if (f.go === 'fly') app.go('fly');
      else if (f.go === 'history') {
        app.go('setup');
        setup.open('history');
      }
    } finally {
      busy = false;
    }
  }
</script>

{#snippet button(f: Fix, primary: boolean)}
  {#if f.teacherOnly && !teacher}
    <span class="ask">Ask your teacher to: {f.label}</span>
  {:else}
    <button class="btn" class:primary disabled={busy} onclick={() => press(f)}>{f.label}</button>
  {/if}
{/snippet}

{#snippet actions()}
  {#if help.fix || help.alt}
    <div class="row">
      {#if help.fix}{@render button(help.fix, true)}{/if}
      {#if help.alt}{@render button(help.alt, false)}{/if}
    </div>
  {/if}
{/snippet}

<div class="card {help.level}" class:compact role={help.level === 'stop' || help.level === 'warn' ? 'alert' : 'status'}>
  <span class="icon" aria-hidden="true">
    {#if help.level === 'ok'}
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"><path d="M5 12l5 5L20 7" /></svg>
    {:else if help.level === 'info'}
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"><circle cx="12" cy="12" r="9" /><path d="M12 11v5M12 8h.01" /></svg>
    {:else}
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"><path d="M12 3l10 18H2zM12 10v4M12 17h.01" /></svg>
    {/if}
  </span>
  <div class="main">
    <span class="sr">{TITLE[help.level]}:</span>
    <b class="what">{help.what}</b>
    {#if help.items?.length}
      <ul class="items">{#each help.items as it}<li>{it}</li>{/each}</ul>
    {/if}
    {#if compact}{@render actions()}{/if}
    {#if open}
    {#if help.why}<p class="why"><span class="lbl">Why it matters:</span> {help.why}</p>{/if}
    {#if help.steps?.length}
      <div class="fix">
        <span class="lbl">How to fix it:</span>
        {#if help.steps.length === 1}<p>{help.steps[0]}</p>{:else}<ol>{#each help.steps as s}<li>{s}</li>{/each}</ol>{/if}
      </div>
    {/if}
    {#if help.teacher && teacher}<p class="tnote"><b>For teachers:</b> {help.teacher}</p>{/if}
    {#if !compact}{@render actions()}{/if}
    {#if help.learn}<LearnMore id={LEARN[help.learn] ? help.learn : undefined} text={LEARN[help.learn] ? undefined : help.learn} />{/if}
    {:else if hasMore}
      <button class="more" aria-expanded="false" onclick={() => (more = true)}>Why, and how to fix it ▾</button>
    {/if}
  </div>
  {#if onclose}
    <button class="close" aria-label="Close" title="Close" onclick={onclose}>✕</button>
  {/if}
</div>

<style>
  .card {
    --c: var(--amber);
    display: flex; gap: 10px; align-items: flex-start; padding: 12px 14px; border-radius: 12px;
    color: var(--text); font-weight: 400; text-align: left;
    background: color-mix(in srgb, var(--c) 9%, var(--panel)); border: 1px solid color-mix(in srgb, var(--c) 55%, transparent);
    box-shadow: inset 4px 0 0 var(--c);
  }
  .card.stop { --c: var(--red); }
  .card.info { --c: var(--link); }
  .card.ok { --c: var(--green); }
  .compact { padding: 10px 10px 10px 12px; gap: 8px; }
  .icon { color: var(--c); flex: none; padding-top: 1px; }
  .main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 6px; }
  .what { font-size: 15px; line-height: 1.3; }
  .compact .what { font-size: 14px; }
  p { margin: 0; font-size: 14px; }
  .compact p, .compact li { font-size: 13px; }
  .lbl { font-weight: 700; color: var(--c); }
  .fix { display: flex; flex-direction: column; gap: 2px; }
  ol, .items { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 2px; font-size: 14px; }
  .items { font-weight: 600; }
  .tnote { color: var(--dim); font-size: 13px; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  .more { align-self: flex-start; border: 0; background: none; padding: 0; color: var(--link); font-weight: 700; font-size: 13px; }
  .ask { font-size: 13px; font-weight: 700; color: var(--dim); }
  .close { flex: none; border: 0; background: none; color: var(--dim); font-size: 15px; padding: 0 2px; }
  .sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
</style>
