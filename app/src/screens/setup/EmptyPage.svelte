<script lang="ts">
  // Stand-in body for a Setup page that hasn't been built yet.
  import type { SetupPage } from './pages';
  let { page }: { page: SetupPage } = $props();
</script>

<div class="empty">
  <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d={page.icon} /></svg>
  <h2>This page is still empty</h2>
  <p class="muted">It comes in a later build. Here's what it will do:</p>
  <ul>
    {#each page.coming as line}<li>{line}</li>{/each}
  </ul>
  <span class="small muted mono">Build step {page.segment}</span>
</div>

<style>
  .empty {
    flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px;
    padding: 32px; border: 2px dashed var(--line2); border-radius: 14px; text-align: center; min-height: 320px;
  }
  svg { color: var(--ws); opacity: 0.8; }
  h2 { font-size: 20px; }
  p { margin: 0; }
  ul { margin: 4px 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 6px; text-align: left; }
  li { padding-left: 22px; position: relative; font-size: 15px; }
  li::before { content: ''; position: absolute; left: 4px; top: 6px; width: 8px; height: 8px; border-radius: 2px; border: 2px solid var(--ws); }
</style>
