<script lang="ts">
  let { size = 34 }: { size?: number } = $props();
</script>

<svg width={size} height={size} viewBox="0 0 40 40" aria-hidden="true">
  <polygon points="20,1.5 36.5,11 36.5,29 20,38.5 3.5,29 3.5,11" fill="#0E2A4A" stroke="#3FE0FF" stroke-width="2" />
  <path d="M11 8.5h18" stroke="#3FE0FF" stroke-width="2" stroke-linecap="round" />
  <path d="M20 8.5v4" stroke="#3FE0FF" stroke-width="2" />
  <ellipse cx="20" cy="24" rx="9.5" ry="11" fill="#13233A" stroke="#5FB4FF" stroke-width="1" />
  <ellipse cx="20" cy="26" rx="6.5" ry="8" fill="#EAF3FF" />
  <circle cx="17" cy="20" r="1.6" fill="#06101E" /><circle cx="23" cy="20" r="1.6" fill="#06101E" />
  <path d="M17.6 23 L20 25.6 L22.4 23 Z" fill="#F28C28" />
</svg>
