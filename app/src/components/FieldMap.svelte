<script lang="ts">
  // Top-down map of the practice field. North is up, the take-off spot is
  // the centre (H). Everything is in metres; the grid follows the unit.
  import type { Box } from '../lib/core.svelte';
  import type { Marker } from '../lib/profiles';
  import { fmt, snapStep, type Unit } from '../lib/units';

  type P = { north: number; east: number };
  let {
    limit = null,
    max = null,
    area,
    markers = [],
    selected = null,
    pos = null,
    yaw = 0,
    trail = [],
    target = null,
    unit,
    editable = false,
    placing = false,
    compact = false,
    onarea,
    onmarker,
    onpick,
    onplace,
  }: {
    limit?: Box | null; // drawn: the box this area may not grow past
    max?: Box | null; // not drawn, but dragging stops here (defaults to limit)
    area: Box;
    markers?: Marker[];
    selected?: string | null;
    pos?: P | null;
    yaw?: number;
    trail?: [number, number][];
    target?: P | null;
    unit: Unit;
    editable?: boolean;
    placing?: boolean;
    compact?: boolean;
    onarea?: (b: Box) => void;
    onmarker?: (id: string, p: P) => void;
    onpick?: (id: string | null) => void;
    onplace?: (p: P) => void;
  } = $props();

  let svg: SVGSVGElement;
  let drag = $state<null | { kind: 'east' | 'north' | 'marker'; id?: string; moved: boolean }>(null);
  let live = $state<Box | null>(null); // area while dragging
  let liveMarker = $state<{ id: string; p: P } | null>(null);
  let frozen = $state<{ n: number; e: number } | null>(null);

  const step = $derived(snapStep(unit));
  const shown = $derived(live ?? area);
  // Half extents of the view: fit the limit and the area, with headroom while dragging.
  const ext = $derived.by(() => {
    if (frozen) return frozen;
    const n = Math.max(area.half_width_north, limit?.half_width_north ?? 0, pos ? Math.abs(pos.north) : 0);
    const e = Math.max(area.half_width_east, limit?.half_width_east ?? 0, pos ? Math.abs(pos.east) : 0);
    return { n: n + Math.max(0.5, n * 0.08), e: e + Math.max(0.5, e * 0.08) };
  });
  const k = $derived(Math.max(ext.n, ext.e) / 20); // size of things on screen, in metres
  const major = $derived(unit === 'ft' ? 5 : 4);
  const lines = $derived.by(() => {
    const out: { x1: number; y1: number; x2: number; y2: number; major: boolean }[] = [];
    const nE = Math.ceil(ext.e / step);
    const nN = Math.ceil(ext.n / step);
    if (nE + nN > 600) return out;
    for (let i = -nE; i <= nE; i++) out.push({ x1: i * step, y1: -ext.n, x2: i * step, y2: ext.n, major: i % major === 0 });
    for (let j = -nN; j <= nN; j++) out.push({ x1: -ext.e, y1: j * step, x2: ext.e, y2: j * step, major: j % major === 0 });
    return out;
  });
  const trailPts = $derived(trail.map(([n, e]) => `${e},${-n}`).join(' '));

  function toMap(ev: PointerEvent): P {
    const pt = svg.createSVGPoint();
    pt.x = ev.clientX;
    pt.y = ev.clientY;
    const m = pt.matrixTransform(svg.getScreenCTM()!.inverse());
    return { north: -m.y, east: m.x };
  }
  const snapHalf = (v: number) => Math.max(step, Math.round((2 * Math.abs(v)) / step) * step) / 2;
  const snapPos = (v: number) => Math.round(v / step) * step;

  function startEdge(kind: 'east' | 'north', ev: PointerEvent) {
    if (!editable) return;
    ev.stopPropagation();
    ev.preventDefault(); // no focus ring or text selection while dragging
    (ev.target as Element).setPointerCapture(ev.pointerId);
    drag = { kind, moved: false };
    live = { ...area };
    const big = max ?? limit ?? area;
    frozen = { n: Math.max(ext.n, big.half_width_north * 1.1), e: Math.max(ext.e, big.half_width_east * 1.1) };
  }
  function startMarker(m: Marker, ev: PointerEvent) {
    ev.stopPropagation();
    ev.preventDefault();
    if (!editable) {
      onpick?.(m.id);
      return;
    }
    (ev.target as Element).setPointerCapture(ev.pointerId);
    drag = { kind: 'marker', id: m.id, moved: false };
    liveMarker = { id: m.id, p: { north: m.north, east: m.east } };
  }
  function move(ev: PointerEvent) {
    if (!drag) return;
    const p = toMap(ev);
    drag.moved = true;
    if (drag.kind === 'marker' && liveMarker) {
      liveMarker = { id: liveMarker.id, p: { north: snapPos(p.north), east: snapPos(p.east) } };
    } else if (live) {
      const lim = max ?? limit;
      if (drag.kind === 'east') {
        const v = snapHalf(p.east);
        live = { ...live, half_width_east: lim ? Math.min(v, lim.half_width_east) : v };
      } else {
        const v = snapHalf(p.north);
        live = { ...live, half_width_north: lim ? Math.min(v, lim.half_width_north) : v };
      }
    }
  }
  function end() {
    if (!drag) return;
    if (drag.kind === 'marker' && liveMarker) {
      if (drag.moved) onmarker?.(liveMarker.id, liveMarker.p);
      else onpick?.(liveMarker.id);
    } else if (live && drag.moved) {
      onarea?.(live);
    }
    drag = null;
    live = null;
    liveMarker = null;
    frozen = null;
  }
  function click(ev: MouseEvent) {
    if (placing) onplace?.({ ...((p) => ({ north: snapPos(p.north), east: snapPos(p.east) }))(toMap(ev as PointerEvent)) });
    else onpick?.(null);
  }
  const markerColor = (m: Marker) => (m.kind === 'april' ? '#EAF3FF' : m.kind === 'image' ? '#B79BFF' : m.color ?? '#FFB547');
  const short = (m: Marker) => (m.kind === 'april' ? `${m.tagId ?? '?'}` : m.kind === 'image' ? 'IMG' : '●');
</script>

<div class="wrap" class:placing>
  <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
  <svg
    bind:this={svg}
    viewBox="{-ext.e} {-ext.n} {2 * ext.e} {2 * ext.n}"
    preserveAspectRatio="xMidYMid meet"
    role="img"
    aria-label="Field map. Flight area {fmt(2 * shown.half_width_east, unit)} wide by {fmt(2 * shown.half_width_north, unit)} long."
    onpointermove={move}
    onpointerup={end}
    onpointercancel={end}
    onclick={click}
  >
    {#each lines as l}
      <line {...l} class:major={l.major} class="grid" vector-effect="non-scaling-stroke" />
    {/each}
    {#if limit}
      <rect x={-limit.half_width_east} y={-limit.half_width_north} width={2 * limit.half_width_east} height={2 * limit.half_width_north} class="limit" vector-effect="non-scaling-stroke" />
    {/if}
    <rect x={-shown.half_width_east} y={-shown.half_width_north} width={2 * shown.half_width_east} height={2 * shown.half_width_north} class="area" class:dragging={!!live} vector-effect="non-scaling-stroke" />

    <!-- take-off spot -->
    <g class="home"><circle r={k * 0.9} /><text font-size={k} dy={k * 0.36}>H</text></g>

    {#if trailPts}<polyline points={trailPts} class="trail" vector-effect="non-scaling-stroke" />{/if}
    {#if target}
      {#if pos}<line x1={pos.east} y1={-pos.north} x2={target.east} y2={-target.north} class="toTarget" vector-effect="non-scaling-stroke" />{/if}
      <g transform="translate({target.east} {-target.north})" class="target">
        <circle r={k * 0.7} vector-effect="non-scaling-stroke" />
        <line x1={-k * 1.1} x2={k * 1.1} vector-effect="non-scaling-stroke" /><line y1={-k * 1.1} y2={k * 1.1} vector-effect="non-scaling-stroke" />
      </g>
    {/if}

    {#each markers as m (m.id)}
      {@const p = liveMarker?.id === m.id ? liveMarker.p : m}
      <g
        transform="translate({p.east} {-p.north})"
        class="marker"
        class:sel={selected === m.id}
        role="button"
        tabindex="-1"
        aria-label={m.name}
        onpointerdown={(e) => startMarker(m, e)}
      >
        <rect x={-k} y={-k} width={2 * k} height={2 * k} rx={k * 0.25} style="fill: {markerColor(m)}" />
        <text font-size={k * (short(m).length > 2 ? 0.7 : 1.05)} dy={k * 0.36}>{short(m)}</text>
        {#if !compact}<text class="cap" font-size={k * 0.75} y={k * 2}>{m.name}</text>{/if}
      </g>
    {/each}

    {#if pos}
      <g transform="translate({pos.east} {-pos.north}) rotate({yaw})" class="drone">
        <path d="M0 {-k * 1.9} L{k * 0.8} {-k * 0.6} L{-k * 0.8} {-k * 0.6} Z" />
        <circle r={k * 0.85} />
      </g>
    {/if}

    {#if editable && !compact}
      <rect class="handle" x={shown.half_width_east - k * 0.45} y={-k * 1.6} width={k * 0.9} height={k * 3.2} rx={k * 0.3}
        role="slider" aria-label="Drag to change the width" aria-valuenow={2 * shown.half_width_east} tabindex="-1"
        onpointerdown={(e) => startEdge('east', e)} />
      <rect class="handle" x={-k * 1.6} y={-shown.half_width_north - k * 0.45} width={k * 3.2} height={k * 0.9} rx={k * 0.3}
        role="slider" aria-label="Drag to change the length" aria-valuenow={2 * shown.half_width_north} tabindex="-1"
        onpointerdown={(e) => startEdge('north', e)} />
    {/if}
  </svg>
  {#if !compact}
    <div class="legend">
      <span class="chip area-chip">Flight area {fmt(2 * shown.half_width_east, unit)} × {fmt(2 * shown.half_width_north, unit)} · ceiling {fmt(shown.max_altitude, unit)}</span>
      {#if limit}<span class="chip limit-chip">Teacher's limit {fmt(2 * limit.half_width_east, unit)} × {fmt(2 * limit.half_width_north, unit)}</span>{/if}
      <span class="small dimtxt">N ↑ · grid {unit === 'ft' ? '1 ft' : '0.25 m'} squares{editable ? ' · drag the white handles' : ''}</span>
    </div>
  {/if}
  {#if live}
    <span class="dragtip">{fmt(2 * live.half_width_east, unit)} wide × {fmt(2 * live.half_width_north, unit)} long</span>
  {/if}
</div>

<style>
  .wrap { position: relative; width: 100%; height: 100%; background: #071425; }
  .wrap.placing svg { cursor: crosshair; }
  svg { width: 100%; height: 100%; display: block; touch-action: none; }
  .grid { stroke: rgba(95, 180, 255, 0.1); stroke-width: 1; }
  .grid.major { stroke: rgba(95, 180, 255, 0.26); }
  .limit { fill: none; stroke: #ff9a4d; stroke-width: 2; stroke-dasharray: 8 6; }
  .area { fill: rgba(63, 224, 255, 0.07); stroke: var(--cyan); stroke-width: 2.5; stroke-dasharray: 10 5; }
  .area.dragging { stroke: #fff; }
  .legend { position: absolute; left: 10px; top: 10px; display: flex; flex-direction: column; gap: 4px; align-items: flex-start; pointer-events: none; }
  .area-chip { background: rgba(5, 11, 20, 0.85); color: var(--cyan); }
  .limit-chip { background: rgba(5, 11, 20, 0.85); color: #ff9a4d; }
  .dimtxt { color: var(--faint); font-weight: 600; padding-left: 4px; }
  .home circle { fill: #0e2a4a; stroke: var(--cyan); stroke-width: 0.05; }
  .home text, .marker text { text-anchor: middle; font-weight: 800; font-family: var(--head); pointer-events: none; }
  .home text { fill: var(--cyan); }
  .trail { fill: none; stroke: var(--orange); stroke-width: 2; stroke-linejoin: round; opacity: 0.8; }
  .toTarget { stroke: #fff; stroke-width: 1.5; stroke-dasharray: 4 4; opacity: 0.7; }
  .target circle, .target line { fill: none; stroke: #fff; stroke-width: 2; }
  .marker { cursor: grab; }
  .marker rect { stroke: #06101e; stroke-width: 0.04; }
  .marker.sel rect { stroke: var(--cyan); stroke-width: 0.12; }
  .marker text { fill: #06101e; }
  .marker text.cap { fill: var(--text); font-family: Inter, sans-serif; font-weight: 700; }
  .drone path { fill: #fff; }
  .drone circle { fill: var(--orange); stroke: #fff; stroke-width: 0.08; }
  .handle { fill: #fff; stroke: var(--cyan); stroke-width: 0.06; cursor: grab; }
  /* A CSS outline inside the SVG is drawn in map units (metres), which made a
     huge black ring while dragging. Map items show focus with their stroke. */
  svg :global(*:focus), svg :global(*:focus-visible) { outline: none; }
  .marker:focus-visible rect, .handle:focus-visible { stroke: #fff; }
  .dragtip { position: absolute; right: 10px; bottom: 10px; padding: 4px 8px; border-radius: 8px; background: var(--pressed); font-weight: 700; font-size: 12px; pointer-events: none; }
</style>
