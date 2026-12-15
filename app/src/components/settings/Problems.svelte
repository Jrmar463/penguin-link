<script lang="ts">
  // What Core said about a settings change it didn't make: one line per
  // setting, and a "do it anyway" button when every problem is only a warning.
  import type { SettingsReply } from '../../lib/core.svelte';
  import { problemLines } from '../../lib/settings.svelte';

  let { reply, action = 'Save anyway', onOverride, onClose }: {
    reply: SettingsReply;
    action?: string;
    onOverride?: () => void;
    onClose?: () => void;
  } = $props();
  const lines = $derived(problemLines(reply));
  const why: Record<string, string> = {
    range: 'ArduPilot\'s own notes say values like this are unusual. Check it is what you meant.',
    moved: 'Something else changed it after this. Undo would replace that newer value.',
    unknown: 'This drone\'s firmware doesn\'t have it. It may be for a different drone or a feature that is off.',
    readonly: 'The flight controller works this out by itself.',
    whole: 'The flight controller stores it as a whole number.',
  };
</script>

<div class="warn box" role="alert">
  <b>{lines.length > 1 ? reply.error : 'Not saved yet'}</b>
  <ul>
    {#each lines as p}
      <li>{p.text}{#if why[p.kind]}<span class="why"> {why[p.kind]}</span>{/if}</li>
    {/each}
  </ul>
  <div class="row">
    {#if reply.can_override && onOverride}
      <button class="btn" onclick={onOverride}>{action}</button>
    {/if}
    {#if onClose}<button class="btn ghost" onclick={onClose}>OK</button>{/if}
  </div>
</div>

<style>
  .box { display: flex; flex-direction: column; gap: 6px; }
  ul { margin: 0; padding-left: 18px; font-weight: 500; }
  .why { color: var(--text); opacity: 0.8; font-weight: 400; }
  .row { display: flex; gap: 8px; }
</style>
