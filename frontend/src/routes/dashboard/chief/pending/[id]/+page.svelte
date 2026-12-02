<script lang="ts">
  import { onMount, tick } from 'svelte';
  import { browser } from '$app/environment';
  import { page } from '$app/stores';
  import { goto } from '$app/navigation';
  import { MapPin, User, Ruler, FileText, Image, Video, Calendar, ShieldCheck } from 'lucide-svelte';
  import StaffShell from '$lib/components/StaffShell.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';

  const API = 'http://localhost:5000';
  let claim: any = null;
  let loading = true;
  let error = '';
  let map: any;

  async function loadClaim() {
    try {
      const response = await fetch(`${API}/api/chief/claims/${$page.params.id}`, {
        headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Could not load claim details');
      claim = data;
      loading = false;
      await renderMap();
    } catch (err) {
      error = err instanceof Error ? err.message : 'Could not load claim details';
      loading = false;
    }
  }

  async function renderMap() {
    if (!browser || !claim?.points?.length) return;
    await tick();
    const mapElement = document.getElementById('claim-map');
    if (!mapElement) return;
    const leaflet = await import('leaflet');
    const L = leaflet.default || leaflet;
    if (map) map.remove();
    map = L.map(mapElement, { scrollWheelZoom: false });
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors'
    }).addTo(map);
    const coordinates = claim.points.map((point: any) => [Number(point.lat), Number(point.lng)]);
    const polygon = L.polygon(coordinates, { color: '#007A3D', weight: 3, fillOpacity: 0.25 }).addTo(map);
    polygon.bindPopup(claim.plot_name || 'Claimed boundary');
    map.fitBounds(polygon.getBounds(), { padding: [20, 20] });
  }

  function formatDate(value: string) {
    if (!value) return 'Not recorded';
    return new Date(value).toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' });
  }

  function mediaUrl(path: string) {
    return path?.startsWith('/uploads/') ? `${API}${path}` : `${API}/uploads/${path}`;
  }

  onMount(() => { if (browser) loadClaim(); return () => map?.remove(); });
</script>

<svelte:head>
  <title>{claim?.plot_name || 'Claim Details'} - LandLock Chief</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
</svelte:head>

<StaffShell kit role="chief" active="/dashboard/chief/pending" backHref="/dashboard/chief/pending" backLabel="Pending claims" title={claim?.plot_name || (loading ? 'Loading claim…' : 'Claim details')} subtitle={claim ? `Submitted ${formatDate(claim.created_at)}` : ''}>
  <svelte:fragment slot="actions">
    {#if claim}<span class="status {claim.status === 'verified' ? 'ok' : claim.status === 'disputed' ? 'bad' : 'wait'}">{claim.status || 'pending'}</span>{/if}
  </svelte:fragment>
  {#if loading}
    <section class="details-grid">
      <article class="card wide"><Skeleton width="100%" height="360px" radius="16px" /></article>
      <article class="card"><Skeleton width="40%" height="1rem" /><Skeleton width="80%" height="0.9rem" style="margin-top: 1rem;" /><Skeleton width="60%" height="0.9rem" style="margin-top: 0.5rem;" /></article>
      <article class="card"><Skeleton width="40%" height="1rem" /><Skeleton width="80%" height="0.9rem" style="margin-top: 1rem;" /><Skeleton width="60%" height="0.9rem" style="margin-top: 0.5rem;" /></article>
    </section>
  {:else if error}<section class="card"><p class="error-text">{error}</p></section>
  {:else if claim}
    <section class="details-grid">
      <article class="card wide">
        <h2><MapPin /> Boundary map</h2>
        {#if claim.points?.length}<div id="claim-map"></div>
        {:else}<p class="empty">No map boundary was submitted.</p>{/if}
      </article>

      <article class="card">
        <h2><User /> Claimant</h2>
        <dl>
          <dt>Name</dt><dd>{claim.owner?.full_name || claim.owner_name || 'Not recorded'}</dd>
          <dt>Phone</dt><dd>{claim.owner?.phone || claim.owner_phone || 'Not recorded'}</dd>
          <dt>Email</dt><dd>{claim.owner?.email || 'Not recorded'}</dd>
        </dl>
      </article>

      <article class="card">
        <h2><Ruler /> Plot size & location</h2>
        <dl>
          <dt>Estimated size</dt><dd>{claim.estimated_size ? `${claim.estimated_size} ${claim.size_unit || ''}` : 'Not recorded'}</dd>
          <dt>District</dt><dd>{claim.district || 'Not recorded'}</dd>
          <dt>Traditional authority</dt><dd>{claim.traditional_authority || 'Not recorded'}</dd>
          <dt>Village</dt><dd>{claim.village || claim.location || 'Not recorded'}</dd>
          <dt>Land use</dt><dd>{claim.land_use || 'Not recorded'}</dd>
        </dl>
      </article>

      <article class="card wide">
        <h2><FileText /> Registration details</h2>
        <dl class="two-column">
          <div><dt>Acquisition method</dt><dd>{claim.acquisition_method || 'Not recorded'}</dd></div>
          <div><dt>Landmark</dt><dd>{claim.landmark_description || 'Not recorded'}</dd></div>
          <div><dt>Map boundary</dt><dd>{claim.has_map_boundary ? 'Provided' : 'Not provided'}</dd></div>
          <div><dt>Submitted</dt><dd>{formatDate(claim.created_at)}</dd></div>
          <div class="span"><dt>Description</dt><dd>{claim.description || 'No description provided.'}</dd></div>
          <div class="span"><dt>Witnesses</dt><dd>{Array.isArray(claim.witnesses) ? claim.witnesses.join(', ') || 'None recorded' : claim.witnesses || 'None recorded'}</dd></div>
        </dl>
      </article>

      <article class="card wide">
        <h2><Image /> Photos & videos</h2>
        {#if claim.media?.length}
          <div class="media-grid">
            {#each claim.media as media}
              <figure>
                {#if media.media_type === 'video'}
                  <video controls src={mediaUrl(media.file_path)}><track kind="captions"></video>
                {:else}
                  <img src={mediaUrl(media.file_path)} alt={media.file_name} />
                {/if}
                <figcaption>{media.file_name}</figcaption>
              </figure>
            {/each}
          </div>
        {:else}
          <p class="empty">No photos or videos were attached to this claim.</p>
        {/if}
      </article>
    </section>
  {/if}
</StaffShell>

<style>
  .details-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; }
  .details-grid > :global(*) { min-width: 0; }
  .wide { grid-column: 1 / -1; }
  h2 { display: flex; align-items: center; gap: 0.5rem; font-size: 1.0625rem; font-weight: 700; margin: 0 0 0.75rem; color: var(--text-heading); }
  #claim-map { height: 420px; border-radius: 16px; overflow: hidden; z-index: 0; }
  dl { display: grid; grid-template-columns: minmax(120px, 0.5fr) 1fr; gap: 0.7rem 1rem; margin: 0; }
  dt { color: var(--text-muted); font-size: 0.875rem; }
  dd { margin: 0; overflow-wrap: anywhere; color: var(--text-heading); font-weight: 600; font-size: 0.9375rem; }
  .two-column { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem 1.5rem; }
  .two-column div { display: flex; flex-direction: column; gap: 2px; padding: 0.75rem 1rem; border-radius: 14px; background: var(--surface-muted); }
  .span { grid-column: 1 / -1; }
  .media-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 1rem; }
  figure { margin: 0; border-radius: 16px; overflow: hidden; background: var(--surface-muted); }
  img, video { display: block; width: 100%; height: 200px; object-fit: cover; background: var(--surface-inverse); }
  figcaption { padding: 0.6rem 0.75rem; font-size: 0.8125rem; color: var(--text-muted); overflow-wrap: anywhere; }
  .empty { color: var(--text-muted); }
  @media (max-width: 768px) {
    .details-grid, .two-column { grid-template-columns: 1fr; }
    .wide, .span { grid-column: auto; }
    #claim-map { height: 300px; }
  }
</style>
