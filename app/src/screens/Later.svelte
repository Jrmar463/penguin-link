<script lang="ts">
  import { app } from '../lib/app.svelte';
  let { ws }: { ws: { label: string; about: string; color: string } } = $props();
</script>

<div class="hud later">
  <h1 style="color: {ws.color}">{ws.label}</h1>
  <p>{ws.about}</p>
  <p class="muted">This workspace is in the design prototype and comes in a later build. Fly and Setup are open now.</p>
  <button class="btn primary" onclick={() => app.go('fly')}>Go to Fly</button>
</div>

<style>
  .later { padding: 28px; max-width: 640px; display: flex; flex-direction: column; gap: 10px; align-items: flex-start; }
  h1 { font-size: 30px; }
  p { margin: 0; font-size: 16px; }
</style>
