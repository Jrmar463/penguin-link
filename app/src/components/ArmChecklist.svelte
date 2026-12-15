<script lang="ts">
  import { core } from '../lib/core.svelte';
  import { helpForError } from '../lib/help';
  import HelpCard from './help/HelpCard.svelte';
  let { onclose }: { onclose: () => void } = $props();
  const ITEMS = [
    'Propellers are on tight and not chipped',
    'Battery is charged and strapped down',
    'The flight area is clear of people and bags',
    'Everyone is behind the safety line',
    'A teacher is ready to press STOP (or hold the radio)',
  ];
  let ticked = $state(ITEMS.map(() => false));
  const all = $derived(ticked.every(Boolean));
  let busy = $state(false);
  async function arm() {
    busy = true;
    const r = await core.command('arm', { checklist_done: true });
    busy = false;
    if (r.ok) onclose();
  }
</script>

<div class="scrim" role="presentation" onclick={onclose}>
  <!-- svelte-ignore a11y_click_events_have_key_events -->
  <div class="hud box" role="dialog" aria-label="Pre-flight checklist" tabindex="-1" onclick={(e) => e.stopPropagation()}>
    <h2>Pre-flight checklist</h2>
    <p class="muted">Tick each one after you check it with your eyes.</p>
    {#each ITEMS as item, i}
      <label class="item"><input type="checkbox" bind:checked={ticked[i]} /> {item}</label>
    {/each}
    {#if core.note && !core.note.ok}<HelpCard help={helpForError(core.note.text)} compact />{/if}
    <div class="row">
      <button class="btn" onclick={onclose}>Cancel</button>
      <button class="btn primary" disabled={!all || busy} onclick={arm}>{busy ? 'Arming…' : 'Arm motors'}</button>
    </div>
  </div>
</div>

<style>
  .scrim { position: fixed; inset: 0; background: rgba(3, 8, 16, 0.7); display: grid; place-items: center; z-index: 60; }
  .box { width: 460px; padding: 22px; display: flex; flex-direction: column; gap: 10px; }
  p { margin: 0; }
  .item { display: flex; gap: 10px; align-items: center; padding: 10px 12px; border-radius: 10px; background: var(--well); font-weight: 600; cursor: pointer; }
  .item input { width: 20px; height: 20px; min-height: 0; accent-color: var(--cyan); }
  .row { display: flex; justify-content: flex-end; gap: 8px; margin-top: 6px; }
</style>
