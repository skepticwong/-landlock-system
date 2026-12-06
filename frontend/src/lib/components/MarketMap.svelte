<script>
  // Map search (FR-2.5, FR-2.6): plots in the results drawn as their real
  // boundaries, and a "Draw an area" tool that limits results to plots
  // inside the shape the person draws.
  import { onMount, onDestroy } from 'svelte';
  import { PenLine, Check, X, Undo2 } from 'lucide-svelte';

  /** listings: [{id, plot_id, title, asking_price, listing_type, center:{lat,lng}, boundary:[[lat,lng]]}] */
  let { listings = [], area = null, hoverId = null, onarea = () => {}, onhover = () => {} } = $props();

  let el;
  let L;
  let map;
  let shapes = new Map();
  let areaLayer = null;
  let draftLayer = null;
  let drawing = $state(false);
  let draft = $state([]);
  let fitted = false;

  const GREEN = '#15803d';
  const AMBER = '#b45309';
  const mk = (v) => (v ? `MK ${Number(v).toLocaleString()}` : 'Price on request');

  onMount(async () => {
    await import('leaflet/dist/leaflet.css');
    const leaflet = await import('leaflet');
    L = leaflet.default ?? leaflet;
    map = L.map(el, { scrollWheelZoom: true, zoomControl: true }).setView([-13.9626, 33.7741], 12);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap'
    }).addTo(map);
    map.on('click', (e) => {
      if (!drawing) return;
      draft = [...draft, [e.latlng.lat, e.latlng.lng]];
      drawDraft();
    });
    draw();
  });

  onDestroy(() => map?.remove());

  // Redraw when the results or the area change
  $effect(() => {
    listings; area;
    if (map) draw();
  });

  $effect(() => {
    const id = hoverId;
    for (const [lid, layer] of shapes) {
      const on = lid === id;
      layer.setStyle({ weight: on ? 4 : 2, fillOpacity: on ? 0.55 : 0.3 });
      if (on) layer.bringToFront();
    }
  });

  function draw() {
    for (const layer of shapes.values()) layer.remove();
    shapes = new Map();
    const bounds = [];
    for (const l of listings) {
      const pts = l.boundary?.length >= 3 ? l.boundary : l.center ? null : null;
      let layer;
      const color = l.under_offer ? AMBER : GREEN;
      if (pts) {
        layer = L.polygon(pts, { color, weight: 2, fillColor: color, fillOpacity: 0.3 });
        bounds.push(...pts);
      } else if (l.center) {
        layer = L.circleMarker([l.center.lat, l.center.lng], { radius: 9, color, fillColor: color, fillOpacity: 0.6 });
        bounds.push([l.center.lat, l.center.lng]);
      } else continue;
      const label = `${mk(l.asking_price)}${l.listing_type === 'lease' ? '/mo' : ''}`;
      layer.bindTooltip(label, { permanent: true, direction: 'center', className: 'price-tag' });
      layer.bindPopup(
        `<strong>${escapeHtml(l.title || 'Plot')}</strong><br>${label}${l.under_offer ? ' · Under offer' : ''}<br><a href="/plots/${l.plot_id}">See this plot</a>`
      );
      layer.on('mouseover', () => onhover(l.id));
      layer.on('mouseout', () => onhover(null));
      layer.addTo(map);
      shapes.set(l.id, layer);
    }
    if (areaLayer) areaLayer.remove();
    areaLayer = null;
    if (area?.length >= 3) {
      areaLayer = L.polygon(area, { color: '#2563eb', weight: 2, dashArray: '6 6', fillOpacity: 0.06, interactive: false }).addTo(map);
    }
    if (!fitted && (bounds.length || areaLayer)) {
      const b = areaLayer ? areaLayer.getBounds() : L.latLngBounds(bounds);
      map.fitBounds(b, { padding: [30, 30], maxZoom: 15 });
      fitted = true;
    }
  }

  function drawDraft() {
    if (draftLayer) draftLayer.remove();
    draftLayer = draft.length ? L.polyline(draft, { color: '#2563eb', weight: 2, dashArray: '4 6' }).addTo(map) : null;
  }

  function startDrawing() {
    drawing = true;
    draft = [];
    drawDraft();
    el.style.cursor = 'crosshair';
  }

  function stopDrawing() {
    drawing = false;
    draft = [];
    drawDraft();
    el.style.cursor = '';
  }

  function finish() {
    if (draft.length < 3) return;
    const shape = draft.map(([a, b]) => [Number(a.toFixed(5)), Number(b.toFixed(5))]);
    stopDrawing();
    fitted = false;
    onarea(shape);
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  }
</script>

<div class="wrap">
  <div class="map" bind:this={el}></div>
  <div class="tools">
    {#if drawing}
      <span class="hint">{draft.length < 3 ? `Tap the map to mark corners (${draft.length} of at least 3)` : `${draft.length} corners. Finish when ready.`}</span>
      {#if draft.length}<button type="button" class="tool" onclick={() => { draft = draft.slice(0, -1); drawDraft(); }} aria-label="Remove last corner"><Undo2 size={15} /></button>{/if}
      <button type="button" class="tool primary" disabled={draft.length < 3} onclick={finish}><Check size={15} /> Finish</button>
      <button type="button" class="tool" onclick={stopDrawing}><X size={15} /> Cancel</button>
    {:else}
      <button type="button" class="tool primary" onclick={startDrawing}><PenLine size={15} /> {area ? 'Draw again' : 'Draw an area'}</button>
      {#if area}<button type="button" class="tool" onclick={() => { fitted = false; onarea(null); }}><X size={15} /> Clear area</button>{/if}
    {/if}
  </div>
</div>

<style>
  .wrap { isolation: isolate; position: relative; height: 100%; min-height: 420px; border-radius: var(--radius-card); overflow: hidden; box-shadow: var(--shadow-card); background: var(--surface-sunken); }
  .map { position: absolute; inset: 0; z-index: 0; }
  .tools { position: absolute; z-index: 500; top: 12px; left: 50%; transform: translateX(-50%); display: flex; align-items: center; gap: 0.4rem; flex-wrap: wrap; justify-content: center; max-width: calc(100% - 100px); }
  .hint { background: var(--surface-card); color: var(--text-heading); font-size: 0.8rem; font-weight: 600; padding: 0.45rem 0.75rem; border-radius: 999px; box-shadow: var(--shadow-card); }
  .tool { display: inline-flex; align-items: center; gap: 5px; border: none; border-radius: 999px; padding: 0.5rem 0.85rem; font: inherit; font-size: 0.85rem; font-weight: 700; cursor: pointer; background: var(--surface-card); color: var(--text-heading); box-shadow: var(--shadow-card); }
  .tool.primary { background: var(--color-primary); color: var(--text-on-primary); }
  .tool:disabled { opacity: 0.55; cursor: default; }
  :global(.leaflet-tooltip.price-tag) { background: var(--surface-card); color: var(--text-heading); border: none; border-radius: 999px; padding: 2px 8px; font-weight: 700; font-size: 11px; box-shadow: 0 1px 4px rgba(0, 0, 0, 0.25); }
  :global(.leaflet-tooltip.price-tag::before) { display: none; }
</style>
