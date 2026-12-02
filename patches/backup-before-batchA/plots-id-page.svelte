<script lang="ts">
  // FR-1 — Property Detail Page (/plots/[id])
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { goto } from '$app/navigation';
  import {
    MapPin, Ruler, ShieldCheck, ShieldAlert, Clock, Share2,
    ArrowLeft, Phone, MessageSquare, Images, Landmark, BadgeCheck,
  } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import { fetchPlotDetail, listingImageUrl, plotShareUrl } from '$lib/api';
  import { initMap, addPolygon } from '$lib/map';
  import { showToast } from '$lib/notify';

  let plotId: number;
  let data: any = null;
  let loading = true;
  let errorMsg = '';
  let mapInstance: any = null;
  let currentImage = 0;
  let currentUser: any = null;

  $: plot = data?.plot ?? null;
  $: listing = data?.listing ?? null;
  $: images = listing?.images ?? [];
  $: galleryImages = images.length > 0
    ? images.map((i: any) => listingImageUrl(i.image_path))
    : [];

  onMount(async () => {
    plotId = parseInt($page.params.id);
    // Current user (optional — page is public)
    try {
      const token = localStorage.getItem('token');
      if (token) {
        const res = await fetch('http://localhost:5000/api/user/me', {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (res.ok) currentUser = await res.json();
      }
    } catch { /* public view */ }

    try {
      data = await fetchPlotDetail(plotId);
      if (plot?.points?.length >= 3) await renderMap();
    } catch (e: any) {
      errorMsg = e.message || 'Failed to load plot';
    } finally {
      loading = false;
    }
  });

  async function renderMap() {
    const el = document.getElementById('plot-detail-map');
    if (!el) return;
    mapInstance = await initMap(el);
    addPolygon(mapInstance, plot.points, plot.id, plot.plot_name || 'Plot boundary');
    const lats = plot.points.map((p: any) => p.lat);
    const lngs = plot.points.map((p: any) => p.lng);
    mapInstance.fitBounds(
      [
        [Math.min(...lats), Math.min(...lngs)],
        [Math.max(...lats), Math.max(...lngs)],
      ],
      { padding: [30, 30], maxZoom: 17 },
    );
  }

  function formatPrice(v: any): string {
    if (v == null || v === '') return 'Price on request';
    return `MK ${Number(v).toLocaleString()}${listing?.listing_type === 'lease' ? ' / month' : ''}`;
  }

  function formatDate(d: string): string {
    if (!d) return '—';
    return new Date(d).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
  }

  function historyLabel(h: any): string {
    switch (h.change_type) {
      case 'created': return 'Registered in the land registry';
      case 'status_change': return `Status changed: ${h.previous_status ?? '—'} → ${h.new_status ?? '—'}`;
      case 'official_edit': return 'Updated by land official';
      default: return h.change_type;
    }
  }

  async function share() {
    const url = `${location.origin}/plots/${plotId}`;
    if (navigator.share) {
      try {
        await navigator.share({ title: plot.plot_name || 'Land listing', url });
        return;
      } catch { /* fall through to clipboard */ }
    }
    await navigator.clipboard.writeText(url);
    showToast('success', 'Link copied to clipboard');
  }

  function contactSeller() {
    if (!currentUser) {
      showToast('info', 'Please log in to contact the owner');
      goto('/login');
      return;
    }
    // Contact goes through the buyer-interest approval flow (contact sharing)
    goto('/marketplace');
  }
</script>

<svelte:head>
  <title>{plot ? `${plot.plot_name || listing?.title || 'Plot'} — LandLock` : 'Plot — LandLock'}</title>
  <meta property="og:title" content={plot?.plot_name || listing?.title || 'Land listing on LandLock'} />
  <meta property="og:description" content={listing ? `${formatPrice(listing.asking_price)} — ${listing.location ?? ''}` : 'Verified land listing on LandLock'} />
</svelte:head>

<Navbar userType={currentUser ? 'citizen' : 'citizen'} activeLink="/marketplace" userName={currentUser?.full_name || ''} showNotification={!!currentUser} />

<div class="detail-page">
  {#if loading}
    <div class="loading-state"><div class="spinner"></div><p>Loading plot details…</p></div>
  {:else if errorMsg || !plot}
    <div class="error-state">
      <ShieldAlert size={40} />
      <h2>{errorMsg || 'Plot not found'}</h2>
      <p>This plot may have been removed or is not publicly visible.</p>
      <button class="btn-primary" on:click={() => goto('/marketplace')}>Back to Marketplace</button>
    </div>
  {:else}
    <div class="container">
      <button class="back-link" on:click={() => history.back()}>
        <ArrowLeft size={16} /> Back
      </button>

      <!-- FR-1.1 Gallery + FR-1.7 share -->
      <div class="gallery" role="region" aria-label="Plot photos">
        {#if galleryImages.length > 0}
          <img class="gallery-main" src={galleryImages[currentImage]} alt="Plot photo {currentImage + 1}" />
          {#if galleryImages.length > 1}
            <div class="gallery-thumbs">
              {#each galleryImages as src, i}
                <button class="thumb" class:active={i === currentImage} on:click={() => currentImage = i}>
                  <img {src} alt="Thumbnail {i + 1}" />
                </button>
              {/each}
            </div>
          {/if}
        {:else}
          <div class="gallery-placeholder"><Images size={40} /><p>No photos yet</p></div>
        {/if}
        <div class="gallery-badges">
          <span class="badge type">{listing?.listing_type === 'lease' ? '🔑 For Lease' : '🏷️ For Sale'}</span>
          {#if plot.status === 'approved'}
            <span class="badge verified"><ShieldCheck size={13} /> Registry Verified</span>
          {:else}
            <span class="badge pending">{plot.status === 'pending' ? 'Verification Pending' : plot.status}</span>
          {/if}
        </div>
      </div>

      <div class="content-grid">
        <div class="main-col">
          <div class="title-row">
            <div>
              <h1>{listing?.title || plot.plot_name || 'Land Plot'}</h1>
              <p class="location"><MapPin size={15} /> {listing?.location || [plot.village, plot.traditional_authority, plot.district].filter(Boolean).join(', ') || 'Malawi'}</p>
            </div>
            <button class="share-btn" on:click={share} aria-label="Share listing"><Share2 size={17} /> Share</button>
          </div>

          <div class="price-block">
            <span class="price">{formatPrice(listing?.asking_price)}</span>
            {#if listing?.size_description}<span class="size-note">{listing.size_description}</span>{/if}
          </div>

          <!-- FR-1.2 Map -->
          {#if plot.points?.length >= 3}
            <section class="panel">
              <h2><Landmark size={17} /> Verified Boundary</h2>
              <div id="plot-detail-map" class="map-box"></div>
              <p class="map-note">Boundary as registered with LandLock. District: {plot.district ?? '—'} · TA: {plot.traditional_authority ?? '—'} · Village: {plot.village ?? '—'}</p>
            </section>
          {/if}

          {#if listing?.description || plot.description || plot.landmark_description}
            <section class="panel">
              <h2>About this plot</h2>
              <p class="description">{listing?.description || plot.description || plot.landmark_description}</p>
            </section>
          {/if}

          <!-- FR-1.4 Price/status history -->
          {#if plot.history?.length > 0}
            <section class="panel">
              <h2><Clock size={17} /> History</h2>
              <ul class="history-list">
                {#each plot.history as h}
                  <li>
                    <span class="history-dot"></span>
                    <div>
                      <p class="history-label">{historyLabel(h)}</p>
                      <p class="history-date">{formatDate(h.created_at)}</p>
                    </div>
                  </li>
                {/each}
              </ul>
            </section>
          {/if}
        </div>

        <aside class="side-col">
          <!-- FR-1.3 Verification panel -->
          <section class="panel verify-panel">
            <h2><ShieldCheck size={17} /> Verification</h2>
            <ul class="verify-list">
              <li class:ok={plot.status === 'approved'}>
                {#if plot.status === 'approved'}<BadgeCheck size={16} />{:else}<ShieldAlert size={16} />{/if}
                Registry status: <strong>{plot.status}</strong>
              </li>
              <li class:ok={plot.verification?.authority_verified}>
                {#if plot.verification?.authority_verified}<BadgeCheck size={16} />{:else}<ShieldAlert size={16} />{/if}
                Authority document {plot.verification?.authority_verified ? 'verified' : 'not verified'}
              </li>
              <li class:ok={plot.owner?.identity_status === 'verified'}>
                {#if plot.owner?.identity_status === 'verified'}<BadgeCheck size={16} />{:else}<ShieldAlert size={16} />{/if}
                Owner identity {plot.owner?.identity_status ?? 'unknown'}
              </li>
            </ul>
          </section>

          <!-- FR-1.5 Owner contact block -->
          <section class="panel owner-panel">
            <div class="owner-avatar">{(plot.owner?.full_name || '?').charAt(0).toUpperCase()}</div>
            <p class="owner-name">{plot.owner?.full_name}</p>
            <p class="owner-since">Member since {formatDate(plot.owner?.member_since)}</p>
            <div class="owner-actions">
              <button class="btn-primary" on:click={contactSeller}><MessageSquare size={15} /> Contact Owner</button>
              <a class="btn-whatsapp" href={plotShareUrl(plotId, listing?.title ?? plot.plot_name, listing?.asking_price)} target="_blank" rel="noopener">
                Share via WhatsApp
              </a>
            </div>
            <p class="contact-note">Contact details are only shared after the owner approves your interest — protecting both parties.</p>
          </section>
        </aside>
      </div>

      <!-- FR-1.6 Similar plots -->
      {#if data.similar?.length > 0}
        <section class="similar">
          <h2>Similar plots nearby</h2>
          <div class="similar-grid">
            {#each data.similar as s}
              <a class="similar-card" href="/plots/{s.plot_id}">
                {#if s.image}
                  <img src={listingImageUrl(s.image)} alt={s.title} />
                {:else}
                  <div class="similar-placeholder"><Images size={22} /></div>
                {/if}
                <div class="similar-info">
                  <p class="similar-title">{s.title}</p>
                  <p class="similar-price">{formatPrice(s.asking_price)}</p>
                  <p class="similar-loc"><MapPin size={12} /> {s.location}</p>
                </div>
              </a>
            {/each}
          </div>
        </section>
      {/if}
    </div>
  {/if}
</div>

<style>
  .detail-page { min-height: 100vh; padding-bottom: 4rem; background: #f8fafc; }
  .container { max-width: 1150px; margin: 0 auto; padding: 1.25rem 1.5rem; }

  .loading-state, .error-state {
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    min-height: 60vh; gap: 0.75rem; color: #475569; text-align: center;
  }
  .spinner {
    width: 2.25rem; height: 2.25rem; border: 3px solid #e2e8f0;
    border-top-color: #007a3d; border-radius: 50%; animation: spin 0.9s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }

  .back-link {
    display: inline-flex; align-items: center; gap: 0.4rem; background: none; border: 0;
    color: #475569; font: inherit; font-weight: 600; cursor: pointer; margin-bottom: 0.9rem;
  }
  .back-link:hover { color: #0f172a; }

  /* Gallery */
  .gallery { position: relative; border-radius: 16px; overflow: hidden; background: #e2e8f0; }
  .gallery-main { width: 100%; height: 420px; object-fit: cover; display: block; }
  .gallery-placeholder {
    height: 300px; display: grid; place-items: center; align-content: center; gap: 0.5rem;
    color: #94a3b8;
  }
  .gallery-thumbs { display: flex; gap: 0.5rem; padding: 0.6rem; overflow-x: auto; background: #fff; }
  .thumb { border: 2px solid transparent; border-radius: 8px; padding: 0; background: none; cursor: pointer; }
  .thumb.active { border-color: #007a3d; }
  .thumb img { width: 76px; height: 56px; object-fit: cover; border-radius: 6px; display: block; }
  .gallery-badges { position: absolute; top: 0.9rem; left: 0.9rem; display: flex; gap: 0.5rem; }
  .badge {
    padding: 0.3rem 0.7rem; border-radius: 999px; font-size: 0.78rem; font-weight: 700;
    background: rgba(255,255,255,0.92); box-shadow: 0 2px 8px rgba(15,23,42,0.15);
    display: inline-flex; align-items: center; gap: 0.3rem;
  }
  .badge.verified { color: #14532d; }
  .badge.pending { color: #92400e; }

  /* Layout */
  .content-grid { display: grid; grid-template-columns: 1fr 340px; gap: 1.4rem; margin-top: 1.4rem; }
  @media (max-width: 900px) { .content-grid { grid-template-columns: 1fr; } }

  .title-row { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; }
  .title-row h1 { margin: 0 0 0.3rem; font-size: 1.6rem; color: #0f172a; }
  .location { display: flex; align-items: center; gap: 0.35rem; color: #64748b; margin: 0; }
  .share-btn {
    display: inline-flex; align-items: center; gap: 0.4rem; padding: 0.5rem 0.9rem;
    border-radius: 8px; border: 1px solid #cbd5e1; background: #fff; cursor: pointer;
    font-weight: 600; color: #334155; font-family: inherit;
  }
  .share-btn:hover { background: #f1f5f9; }

  .price-block { display: flex; align-items: baseline; gap: 0.8rem; margin: 1rem 0 1.4rem; }
  .price { font-size: 1.55rem; font-weight: 800; color: #007a3d; }
  .size-note { color: #64748b; font-size: 0.9rem; }

  .panel {
    background: #fff; border: 1px solid #e2e8f0; border-radius: 14px;
    padding: 1.15rem 1.25rem; margin-bottom: 1.2rem;
  }
  .panel h2 {
    display: flex; align-items: center; gap: 0.45rem; margin: 0 0 0.8rem;
    font-size: 1.02rem; color: #0f172a;
  }
  .map-box { height: 320px; border-radius: 10px; overflow: hidden; z-index: 0; }
  .map-note { color: #64748b; font-size: 0.8rem; margin: 0.6rem 0 0; }
  .description { color: #334155; line-height: 1.65; margin: 0; white-space: pre-line; }

  /* History */
  .history-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.8rem; }
  .history-list li { display: flex; gap: 0.7rem; align-items: flex-start; }
  .history-dot { width: 9px; height: 9px; border-radius: 50%; background: #007a3d; margin-top: 6px; flex: 0 0 auto; }
  .history-label { margin: 0; font-weight: 600; color: #0f172a; font-size: 0.88rem; }
  .history-date { margin: 0; color: #94a3b8; font-size: 0.78rem; }

  /* Verification */
  .verify-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 0.65rem; }
  .verify-list li { display: flex; align-items: center; gap: 0.5rem; color: #b45309; font-size: 0.88rem; }
  .verify-list li.ok { color: #166534; }

  /* Owner */
  .owner-panel { text-align: center; }
  .owner-avatar {
    width: 56px; height: 56px; border-radius: 50%; background: #007a3d; color: #fff;
    display: grid; place-items: center; font-size: 1.4rem; font-weight: 800; margin: 0 auto 0.6rem;
  }
  .owner-name { margin: 0; font-weight: 700; color: #0f172a; }
  .owner-since { margin: 0.15rem 0 0.9rem; color: #94a3b8; font-size: 0.8rem; }
  .owner-actions { display: flex; flex-direction: column; gap: 0.55rem; }
  .btn-primary {
    display: inline-flex; align-items: center; justify-content: center; gap: 0.45rem;
    padding: 0.65rem 1rem; border-radius: 9px; border: 0; background: #007a3d; color: #fff;
    font-weight: 700; font-family: inherit; cursor: pointer; text-decoration: none;
  }
  .btn-primary:hover { background: #006531; }
  .btn-whatsapp {
    display: inline-flex; align-items: center; justify-content: center; gap: 0.45rem;
    padding: 0.65rem 1rem; border-radius: 9px; border: 1px solid #cbd5e1; background: #fff;
    color: #334155; font-weight: 600; text-decoration: none; font-size: 0.88rem;
  }
  .btn-whatsapp:hover { background: #f1f5f9; }
  .contact-note { margin: 0.85rem 0 0; color: #94a3b8; font-size: 0.76rem; line-height: 1.5; }

  /* Similar */
  .similar { margin-top: 2rem; }
  .similar h2 { font-size: 1.2rem; color: #0f172a; }
  .similar-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 1rem; }
  .similar-card {
    background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; overflow: hidden;
    text-decoration: none; transition: box-shadow 0.15s, transform 0.15s;
  }
  .similar-card:hover { box-shadow: 0 10px 24px rgba(15,23,42,0.12); transform: translateY(-2px); }
  .similar-card img, .similar-placeholder {
    width: 100%; height: 140px; object-fit: cover; display: grid; place-items: center;
    color: #94a3b8; background: #f1f5f9;
  }
  .similar-info { padding: 0.75rem 0.85rem; }
  .similar-title { margin: 0 0 0.2rem; font-weight: 700; color: #0f172a; font-size: 0.9rem; }
  .similar-price { margin: 0 0 0.2rem; color: #007a3d; font-weight: 700; font-size: 0.9rem; }
  .similar-loc { margin: 0; color: #94a3b8; font-size: 0.78rem; display: flex; align-items: center; gap: 0.3rem; }
</style>
