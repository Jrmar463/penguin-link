<script lang="ts">
  // The board, its ports, and a wire for every connection. The same drawing is
  // the page's port picker and, with `plain`, the printed wiring diagram
  // (sheet.ts copies the SVG), so every colour is an inline CSS variable.
  import { bpsText, wires, type Live, type PortRow, type Wire } from './model';

  let { rows, board, selected = null, live = null, trouble = [], plain = false, onselect, svg = $bindable(null) }: {
    rows: PortRow[];
    board: string;
    selected?: number | null;
    live?: Record<number, Live> | null;
    /** Ports a check complains about. */
    trouble?: number[];
    /** For paper: only the wiring, not what each port is doing now. */
    plain?: boolean;
    onselect?: (n: number) => void;
    svg?: SVGSVGElement | null;
  } = $props();

  const W = 920, BX = 290, BW = 340, SLOT = 104, TOP = 66, DW = 176;
  const COLOR: Record<Wire['kind'], string> = { talk: 'var(--cyan)', listen: 'var(--orange)', power: 'var(--red)', ground: 'var(--faint)' };
  const plugs = $derived(rows.filter((r) => !r.usb));
  const usb = $derived(rows.filter((r) => r.usb));
  const half = $derived(Math.ceil(plugs.length / 2));
  const spots = $derived(plugs.map((r, i) => ({ r, left: i < half, y: TOP + (i < half ? i : i - half) * SLOT })));
  const H = $derived(TOP + Math.max(1, half) * SLOT + (usb.length ? 54 : 16));

  // Pads on the board, top to bottom. The device's pads sit in the same order
  // (TX, RX, 5V, GND), so TX to RX is drawn as a real cross.
  const padY = (y: number, pad: string) => y + 16 + ['TX', 'RX', '5V', 'GND'].indexOf(pad) * 21;
  const devY = (y: number, w: Wire) => y + 16 + { listen: 0, talk: 1, power: 2, ground: 3 }[w.kind] * 21;

  function state(r: PortRow): { color: string; text: string } {
    if (plain) return { color: '', text: '' };
    if (trouble.includes(r.n)) return { color: 'var(--amber)', text: 'Needs a look' };
    if (r.waiting) return { color: 'var(--link)', text: 'Restart to use' };
    const l = live?.[r.n];
    if (r.device.id === 'none') return { color: 'var(--line2)', text: 'Free' };
    if (l && l.rx > 0) return { color: 'var(--green)', text: 'Talking' };
    return { color: 'var(--faint)', text: l ? 'Quiet' : '' };
  }
  const say = (r: PortRow) => `${r.name}${r.label ? `, ${r.label}` : ''}: ${r.device.name}. ${state(r).text}`;
  function key(e: KeyboardEvent, n: number) {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    e.preventDefault();
    onselect?.(n);
  }
</script>

<svg bind:this={svg} viewBox="0 0 {W} {H}" role="group" aria-label="Your board and what is plugged into it" font-family="Inter, system-ui, sans-serif">
  <rect x={BX} y="8" width={BW} height={H - 16} rx="18" style="fill:var(--well);stroke:var(--line2)" stroke-width="2" />
  {#each [[BX + 18, 26], [BX + BW - 18, 26], [BX + 18, H - 26], [BX + BW - 18, H - 26]] as [cx, cy]}
    <circle {cx} {cy} r="7" style="fill:var(--bg);stroke:var(--line2)" stroke-width="2" />
  {/each}
  <text x={BX + BW / 2} y="34" text-anchor="middle" font-size="17" font-weight="700" style="fill:var(--text)">{board}</text>
  <text x={BX + BW / 2} y="52" text-anchor="middle" font-size="12" style="fill:var(--dim)">flight controller</text>

  {#each spots as { r, left, y } (r.n)}
    {@const px = left ? BX : BX + BW}
    {@const dx = left ? 4 : W - DW - 4}
    {@const ws = wires(r)}
    {@const on = selected === r.n}
    {@const s = state(r)}
    {@const inX = left ? px + 48 : px - 48}
    {@const devEdge = left ? dx + DW : dx}
    {@const empty = r.device.id === 'none'}
    <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
    <g
      class:pick={!!onselect}
      role={onselect ? 'button' : 'img'}
      tabindex={onselect ? 0 : undefined}
      aria-label={say(r)}
      aria-pressed={onselect ? on : undefined}
      onclick={() => onselect?.(r.n)}
      onkeydown={(e) => key(e, r.n)}
    >
      <rect class="hit" x={left ? 0 : BX + BW / 2 + 2} y={y - 2} width={BX + BW / 2 - 2} height={SLOT - 6} rx="12" style="fill:{on ? 'color-mix(in srgb, var(--ws) 16%, transparent)' : 'transparent'};stroke:{on ? 'var(--ws)' : 'transparent'}" stroke-width="2" />
      <text x={inX} y={y + 22} text-anchor={left ? 'start' : 'end'} font-size="15" font-weight="700" style="fill:var(--text)">{r.name}</text>
      <text x={inX} y={y + 40} text-anchor={left ? 'start' : 'end'} font-size="13" style="fill:var(--dim)">{r.label || r.uart}</text>
      {#if !empty}
        <text x={inX} y={y + 57} text-anchor={left ? 'start' : 'end'} font-size="12" style="fill:var(--dim)">{r.device.autoSpeed ? 'auto speed' : bpsText(r.bps)}</text>
      {/if}
      {#if s.text}
        <circle cx={left ? inX + 5 : inX - 5} cy={y + 72} r="5" style="fill:{s.color}" />
        <text x={left ? inX + 15 : inX - 15} y={y + 76} text-anchor={left ? 'start' : 'end'} font-size="12" style="fill:var(--dim)">{s.text}</text>
      {/if}

      {#each ['TX', 'RX', '5V', 'GND'] as pad}
        {@const gone = (pad === 'TX' && !r.canTalk) || (pad === 'RX' && !r.canListen)}
        <g opacity={gone ? 0.25 : 1}>
          <rect x={left ? px - 4 : px - 32} y={padY(y, pad) - 8} width="36" height="16" rx="4" style="fill:var(--panel);stroke:var(--line2)" />
          <text x={left ? px + 14 : px - 14} y={padY(y, pad) + 4} text-anchor="middle" font-size="11" font-weight="700" style="fill:var(--text)">{pad}</text>
        </g>
      {/each}

      <rect x={dx} y={y} width={DW} height={SLOT - 12} rx="12" stroke-dasharray={empty ? '6 6' : undefined} style="fill:{empty ? 'transparent' : 'var(--panel)'};stroke:{on ? 'var(--ws)' : 'var(--line2)'}" stroke-width="2" />
      {#if empty}
        <text x={dx + DW / 2} y={y + 51} text-anchor="middle" font-size="13" style="fill:var(--faint)">Nothing here</text>
      {:else}
        <text x={left ? dx + 12 : dx + DW - 12} y={y + SLOT - 24} text-anchor={left ? 'start' : 'end'} font-size="13.5" font-weight="700" style="fill:var(--text)">{r.device.short}</text>
        {#each ws as w}
          {@const y1 = r.usb ? y : padY(y, w.board)}
          {@const y2 = devY(y, w)}
          {@const x1 = left ? px - 4 : px + 4}
          {@const mid = (x1 + devEdge) / 2}
          <path d="M{x1} {y1} C{mid} {y1} {mid} {y2} {devEdge} {y2}" fill="none" stroke-width="3" stroke-linecap="round" style="stroke:{COLOR[w.kind]}" />
          <circle cx={devEdge} cy={y2} r="4" style="fill:{COLOR[w.kind]}" />
          <text x={left ? devEdge - 9 : devEdge + 9} y={y2 + 4} text-anchor={left ? 'end' : 'start'} font-size="11" font-weight="600" style="fill:var(--text)">{w.device}</text>
        {/each}
      {/if}
    </g>
  {/each}

  {#if usb.length}
    <rect x={BX + BW / 2 - 60} y={H - 44} width="120" height="24" rx="7" style="fill:var(--panel);stroke:var(--line2)" stroke-width="2" />
    <text x={BX + BW / 2} y={H - 28} text-anchor="middle" font-size="12" font-weight="700" style="fill:var(--text)">USB to laptop</text>
  {/if}
</svg>

<style>
  svg { width: 100%; min-width: 560px; height: auto; display: block; }
  .pick { cursor: pointer; }
  .pick:hover .hit { fill: color-mix(in srgb, var(--ws) 9%, transparent) !important; }
  .pick:focus-visible { outline: none; }
  .pick:focus-visible .hit { stroke: var(--cyan) !important; stroke-width: 3; }
</style>
