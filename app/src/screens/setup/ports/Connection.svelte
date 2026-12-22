<script lang="ts">
  // One port, one part, and the wires between them. The page shows it when a
  // row is open, and the printed page (sheet.ts) copies the same picture, so
  // every colour is an inline CSS variable.
  import { portName, wires, type PortRow, type Wire } from './model';

  let { row }: { row: PortRow } = $props();

  const W = 560, H = 176, BOX = 176, TOP = 62, STEP = 28;
  const COLOR: Record<Wire['kind'], string> = { talk: 'var(--cyan)', listen: 'var(--orange)', power: 'var(--red)', ground: 'var(--faint)' };
  // The part's pads sit in the same order as the board's (TX, RX, 5V, GND), so
  // "TX goes to RX" is drawn as a real cross.
  const boardY = (pad: string) => TOP + ['TX', 'RX', '5V', 'GND'].indexOf(pad) * STEP;
  const partY = (w: Wire) => TOP + { listen: 0, talk: 1, power: 2, ground: 3 }[w.kind] * STEP;
  const lines = $derived(wires(row));
  const gone = (pad: string) => (pad === 'TX' && !row.canTalk) || (pad === 'RX' && !row.canListen);
</script>

<svg viewBox="0 0 {W} {H}" role="img" aria-label="Wires from {portName(row)} to the {row.device.short}" font-family="Inter, system-ui, sans-serif">
  <rect x="2" y="2" width={BOX} height={H - 4} rx="12" style="fill:var(--panel);stroke:var(--line2)" stroke-width="2" />
  <text x="16" y="24" font-size="15" font-weight="700" style="fill:var(--text)">{portName(row)}</text>
  <text x="16" y="41" font-size="12" style="fill:var(--dim)">flight controller</text>
  <rect x={W - BOX - 2} y="2" width={BOX} height={H - 4} rx="12" style="fill:var(--panel);stroke:var(--line2)" stroke-width="2" />
  <text x={W - 16} y="24" text-anchor="end" font-size="15" font-weight="700" style="fill:var(--text)">{row.device.short}</text>

  {#each ['TX', 'RX', '5V', 'GND'] as pad}
    <g opacity={gone(pad) ? 0.3 : 1}>
      <rect x={BOX - 38} y={boardY(pad) - 10} width="40" height="20" rx="5" style="fill:var(--well);stroke:var(--line2)" />
      <text x={BOX - 18} y={boardY(pad) + 4.5} text-anchor="middle" font-size="12.5" font-weight="700" style="fill:var(--text)">{pad}</text>
    </g>
  {/each}
  {#each lines as w}
    {@const y1 = boardY(w.board)}
    {@const y2 = partY(w)}
    {@const x1 = BOX + 2}
    {@const x2 = W - BOX - 2}
    <path d="M{x1} {y1} C{(x1 + x2) / 2} {y1} {(x1 + x2) / 2} {y2} {x2} {y2}" fill="none" stroke-width="4" stroke-linecap="round" style="stroke:{COLOR[w.kind]}" />
    <circle cx={x2} cy={y2} r="5" style="fill:{COLOR[w.kind]}" />
    <text x={x2 + 12} y={y2 + 4.5} font-size="12.5" font-weight="700" style="fill:var(--text)">{w.device}</text>
  {/each}
</svg>

<style>
  svg { width: 100%; max-width: 560px; height: auto; display: block; }
</style>
