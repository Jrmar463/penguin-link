<script lang="ts">
  // The Penguin's three parts in one go: pick a port for each, save once.
  import type { SettingsReply } from '../../../lib/core.svelte';
  import Problems from '../../../components/settings/Problems.svelte';
  import { PENGUIN_PARTS, assign, device, portName, suggestPenguin, type Edits, type PenguinPart, type PortRow } from './model';

  let { rows, save }: { rows: PortRow[]; save: (edits: Edits, label: string) => Promise<SettingsReply> } = $props();
  let mine = $state<Partial<Record<PenguinPart, number>>>({});
  let busy = $state(false);
  let reply = $state<SettingsReply | null>(null);

  const ideas = $derived(suggestPenguin(rows));
  const plan = $derived(Object.fromEntries(PENGUIN_PARTS.map((p) => [p, mine[p] ?? ideas[p]])) as Record<PenguinPart, number | null>);
  const good = $derived(rows.filter((r) => !r.usb && r.canTalk && r.canListen));
  const picked = $derived(PENGUIN_PARTS.map((p) => plan[p]).filter((n): n is number => n !== null));
  const clash = $derived(new Set(picked).size !== picked.length);
  const replaced = $derived(rows.filter((r) => picked.includes(r.n) && r.device.id !== 'none' && plan[r.device.id as PenguinPart] !== r.n));

  async function go() {
    busy = true;
    const edits: Edits = {};
    // Old ports are cleared first, so a part moving onto one of them wins.
    for (const r of rows) if ((PENGUIN_PARTS as readonly string[]).includes(r.device.id)) edits[r.n] = { device: 'none' };
    for (const p of PENGUIN_PARTS) if (plan[p] !== null) edits[plan[p]!] = assign(rows, plan[p]!, p)[plan[p]!];
    reply = await save(edits, 'Ports: Penguin parts');
    busy = false;
    if (reply.ok) mine = {};
  }
</script>

<section class="box" data-search-id="ports:penguin">
  <h2>Set up a Penguin</h2>
  <p class="muted">Pick where the three Penguin parts are plugged in. The jobs and speeds are filled in for you.</p>
  <div class="parts">
    {#each PENGUIN_PARTS as p}
      <label>
        <span>{device(p)!.short}</span>
        <select value={String(plan[p] ?? '')} onchange={(e) => (mine[p] = Number(e.currentTarget.value))}>
          {#if plan[p] === null}<option value="">No free port</option>{/if}
          {#each good as r}<option value={String(r.n)}>{portName(r)}{p === 'pi' && !r.fast ? ', slow' : ''}</option>{/each}
        </select>
      </label>
    {/each}
  </div>
  {#if clash}<p class="small bad">Two parts are on the same port. Pick a different one for each.</p>
  {:else if replaced.length}<p class="small muted">This replaces {replaced.map((r) => `${r.device.short} on ${r.name}`).join(', ')}.</p>{/if}
  {#if reply && !reply.ok}<Problems {reply} onClose={() => (reply = null)} />{/if}
  <button class="btn primary" disabled={busy || clash || !picked.length} onclick={go}>{busy ? 'Saving…' : 'Save the Penguin ports'}</button>
</section>

<style>
  .box { display: flex; flex-direction: column; gap: 10px; padding: 14px 16px; border-radius: 14px; border: 1px solid var(--line); }
  h2 { font-size: 17px; }
  p { margin: 0; }
  .bad { color: var(--amber); font-weight: 700; }
  .parts { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; }
  label { display: flex; flex-direction: column; gap: 4px; font-weight: 700; font-size: 13px; }
  select { min-height: 40px; font-size: 14px; font-weight: 500; }
  .btn { align-self: flex-start; }
</style>
