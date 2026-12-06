<script>
  // Public plot detail page (FR-1). Replaces the marketplace modal as the
  // canonical view of a listing.
  import { onMount, onDestroy } from 'svelte';
  import { goto, invalidateAll } from '$app/navigation';
  import { page } from '$app/stores';
  import {
    MapPin, Ruler, ChevronLeft, ChevronRight, ShieldCheck, ShieldAlert, Share2,
    Link as LinkIcon, MessageCircle, Phone, BadgeCheck, FileCheck, Landmark, Clock, ArrowLeft,
    CalendarDays, Plus, X, ImagePlus, TrendingUp, Info, HandCoins, Flag, Handshake, Briefcase
  } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import FavoriteButton from '$lib/components/FavoriteButton.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import OfferPanel from '$lib/components/OfferPanel.svelte';
  import Stars from '$lib/components/Stars.svelte';
  import { reportReasons, reportListing } from '$lib/trust.js';
  import { makeOffer, myOffers, LIVE_OFFER } from '$lib/offers.js';
  import { showToast } from '$lib/notify';
  import {
    sendContactForm, requestVisit, cancelVisit, formatSlot, minSlotValue, suggestedSlot
  } from '$lib/leads.js';
  import {
    mediaUrl, formatPrice, formatArea, formatDate, loadFavoriteIds, fetchContactState,
    verificationLink, isSignedIn, uploadListingPhotos
  } from '$lib/marketplace.js';

  let { data } = $props();
  let info = $derived(data.data);
  let plot = $derived(info.available ? info.plot : null);
  let listing = $derived(info.available ? info.listing : null);
  // On a company listing the buyer deals with the company, not the land owner
  let side = $derived(listing?.face ? listing.face.org.name : 'the owner');
  let Side = $derived(listing?.face ? listing.face.org.name : 'The owner');
  let images = $derived(listing?.images ?? []);
  let listingPhotoCount = $derived(images.filter((img) => img.source !== 'registration').length);
  let maxPhotos = $derived(listing?.max_listing_photos ?? 5);

  let currentUser = $state(null);
  let contact = $state({ state: 'loading' });
  // ── Contact form (name/phone/email prefilled from the profile) ──
  let form = $state({
    contact_name: '',
    contact_phone: '',
    contact_email: '',
    message: 'Hello, I am interested in this plot. Is it still available?',
    wants_visit: false
  });
  let visitSlots = $state([suggestedSlot(2), suggestedSlot(3)]);
  let visitNote = $state('');
  let sendingInterest = $state(false);
  let formError = $state('');
  let showVisitForm = $state(false);

  // ── Report this listing (FR-7.6) ──
  let showReport = $state(false);
  let reasons = $state([]);
  let report = $state({ reason: '', details: '' });
  let reporting = $state(false);
  let reported = $state(false);

  async function openReport() {
    if (!isSignedIn()) return goto('/login');
    showReport = true;
    if (!reasons.length) reasons = await reportReasons().catch(() => []);
  }

  async function sendReport(e) {
    e.preventDefault();
    if (!report.reason) return showToast('error', 'Pick a reason');
    reporting = true;
    try {
      await reportListing(listing.id, report.reason, report.details.trim());
      reported = true;
      showReport = false;
      showToast('success', 'Thanks. An admin will look at this listing.');
    } catch (err) {
      if (err.status === 409) { reported = true; showReport = false; }
      showToast(err.status === 409 ? 'info' : 'error', err.message);
    } finally {
      reporting = false;
    }
  }

  // ── Offers (FR-6) ──
  let myOffer = $state(null);
  let showOfferForm = $state(false);
  let offerForm = $state({ amount: '', completion_date: '', conditions: '' });
  let sendingOffer = $state(false);
  let offerLive = $derived(!!myOffer && LIVE_OFFER.includes(myOffer.status));
  let canOffer = $derived(listing?.listing_type === 'sale' && !['own_listing', 'loading'].includes(contact.state));

  async function loadMyOffer(listingId) {
    myOffer = null;
    if (!isSignedIn() || !listingId) return;
    try {
      const mine = await myOffers('buyer');
      myOffer = mine.filter((o) => o.listing_id === listingId).sort((a, b) => b.id - a.id)[0] || null;
    } catch { /* offers unavailable */ }
  }

  function openOfferForm() {
    offerForm = { amount: String(Math.round(listing.asking_price || 0) || ''), completion_date: '', conditions: '' };
    showOfferForm = true;
  }

  function offerAt(pct) {
    offerForm.amount = String(Math.round(((listing.asking_price || 0) * (100 - pct)) / 100 / 1000) * 1000);
  }

  async function sendOffer(e) {
    e.preventDefault();
    const amount = Number(String(offerForm.amount).replace(/[^\d.]/g, ''));
    if (!amount) return showToast('error', 'Enter your offer in MK');
    sendingOffer = true;
    try {
      myOffer = await makeOffer(listing.id, { ...offerForm, amount });
      showOfferForm = false;
      showToast('success', `Offer sent. ${Side} has been told.`);
      refreshContact();
    } catch (err) {
      showToast('error', err.message);
    } finally {
      sendingOffer = false;
    }
  }
  let sendingVisit = $state(false);

  // ── Gallery ──
  let slide = $state(0);
  let touchStartX = 0;
  function go(delta) {
    if (images.length < 2) return;
    slide = (slide + delta + images.length) % images.length;
  }
  function onTouchStart(e) { touchStartX = e.changedTouches[0].clientX; }
  function onTouchEnd(e) {
    const dx = e.changedTouches[0].clientX - touchStartX;
    if (Math.abs(dx) > 40) go(dx < 0 ? 1 : -1);
  }
  function onKey(e) {
    if (e.key === 'ArrowLeft') go(-1);
    if (e.key === 'ArrowRight') go(1);
  }

  // ── Owner photo upload ──
  let isOwner = $derived(contact.state === 'own_listing');
  let uploading = $state(false);
  let fileInput = $state(null);

  async function onPhotosPicked(e) {
    const files = [...(e.currentTarget.files ?? [])];
    e.currentTarget.value = '';
    if (!files.length) return;
    const room = maxPhotos - listingPhotoCount;
    if (room <= 0) { showToast('error', `You can add up to ${maxPhotos} photos.`); return; }
    uploading = true;
    try {
      const result = await uploadListingPhotos(listing.id, files.slice(0, room));
      showToast('success', `${result.count} photo${result.count === 1 ? '' : 's'} added.`);
      if (files.length > room) showToast('info', `Only ${room} more fit, so the rest were skipped.`, 4000);
      await invalidateAll();
      slide = 0;
    } catch (err) {
      showToast('error', err.message);
    } finally {
      uploading = false;
    }
  }

  // ── Map ──
  let mapEl = $state(null);
  let map = null;

  async function drawMap() {
    if (!mapEl || !plot?.boundary?.length) return;
    await import('leaflet/dist/leaflet.css');
    const leaflet = await import('leaflet');
    const L = leaflet.default || leaflet;
    if (map) { map.remove(); map = null; }
    map = L.map(mapEl, { scrollWheelZoom: false });
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19
    }).addTo(map);

    const styles = {
      district: { color: '#64748b', weight: 1.5, dashArray: '6 6', fillOpacity: 0.03 },
      traditional_authority: { color: '#0ea5e9', weight: 1.5, dashArray: '4 4', fillOpacity: 0.04 },
      ta: { color: '#0ea5e9', weight: 1.5, dashArray: '4 4', fillOpacity: 0.04 },
      village: { color: '#f59e0b', weight: 1.5, dashArray: '3 3', fillOpacity: 0.05 }
    };
    for (const area of info.context_areas ?? []) {
      const style = styles[area.area_type] ?? styles.district;
      L.polygon(area.boundary.map((p) => [p.lat, p.lng]), { ...style, interactive: true })
        .bindTooltip(`${area.area_name} (${(area.area_type || 'area').replace('_', ' ')})`, { sticky: true })
        .addTo(map);
    }
    const shape = L.polygon(plot.boundary.map((p) => [p.lat, p.lng]), {
      color: '#007A3D', weight: 3, fillColor: '#22c55e', fillOpacity: 0.3
    }).addTo(map);
    shape.bindTooltip('Registered boundary', { sticky: true });
    map.fitBounds(shape.getBounds(), { padding: [30, 30], maxZoom: 18 });
    setTimeout(() => map && map.invalidateSize(), 150);
  }

  onMount(async () => {
    try {
      const token = localStorage.getItem('token');
      if (token) {
        const res = await fetch('http://localhost:5000/api/user/me', {
          headers: { Authorization: `Bearer ${token}` }
        });
        if (res.ok) {
          currentUser = await res.json();
          form.contact_name ||= currentUser.full_name || '';
          form.contact_phone ||= currentUser.phone || '';
          form.contact_email ||= currentUser.email || '';
        }
      }
    } catch { /* visitor */ }
  });

  // Re-run when navigating between plots without leaving the page component.
  $effect(() => {
    const id = data.plotId;
    slide = 0;
    if (!info.available) return;
    loadFavoriteIds();
    refreshContact(id);
    loadMyOffer(info.listing?.id);
    drawMap();
  });

  onDestroy(() => { if (map) map.remove(); });

  async function refreshContact(id = data.plotId) {
    contact = { state: 'loading' };
    try {
      contact = await fetchContactState(id);
    } catch {
      contact = { state: 'error' };
    }
  }

  function cleanSlots() {
    return visitSlots.map((s) => (s || '').trim()).filter(Boolean);
  }

  function addSlot() {
    if (visitSlots.length < 3) visitSlots = [...visitSlots, suggestedSlot(visitSlots.length + 2)];
  }

  function removeSlot(i) {
    visitSlots = visitSlots.filter((_, j) => j !== i);
  }

  async function sendInterest(e) {
    e?.preventDefault();
    if (sendingInterest) return;
    formError = '';
    if (!form.contact_name.trim() || !form.contact_phone.trim()) {
      formError = 'Please add your name and phone number.';
      return;
    }
    if (form.wants_visit && cleanSlots().length === 0) {
      formError = 'Pick at least one time you could visit, or untick the visit box.';
      return;
    }
    sendingInterest = true;
    try {
      await sendContactForm(listing.id, {
        ...form,
        message: form.message.trim(),
        visit_slots: form.wants_visit ? cleanSlots() : [],
        visit_note: form.wants_visit ? visitNote.trim() : ''
      });
      showToast('success', `Message sent. ${Side} has been notified.`);
      await refreshContact();
    } catch (err) {
      formError = err.message || 'Could not send your message';
      if (err.data?.interest_id) await refreshContact();
    } finally {
      sendingInterest = false;
    }
  }

  async function sendVisitRequest() {
    if (sendingVisit) return;
    const slots = cleanSlots();
    if (!slots.length) { showToast('error', 'Pick at least one time.'); return; }
    sendingVisit = true;
    try {
      await requestVisit(contact.interest_id, slots, visitNote.trim());
      showToast('success', `Visit request sent to ${side}.`);
      showVisitForm = false;
      await refreshContact();
    } catch (err) {
      showToast('error', err.message || 'Could not send the visit request');
    } finally {
      sendingVisit = false;
    }
  }

  async function cancelMyVisit(visitId) {
    try {
      await cancelVisit(visitId);
      showToast('success', `Visit cancelled. ${Side} has been told.`);
      await refreshContact();
    } catch (err) {
      showToast('error', err.message || 'Could not cancel the visit');
    }
  }

  // ── Share (FR-1.7) ──
  let pageUrl = $derived($page.url.origin + `/plots/${data.plotId}`);

  async function copy(text, okMessage) {
    try {
      await navigator.clipboard.writeText(text);
      showToast('success', okMessage, 2500);
    } catch {
      showToast('info', text, 10000);
    }
  }

  function whatsappShare() {
    const text = `${listing.title}: ${formatPrice(listing.asking_price)} on LandLock ${pageUrl}`;
    window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank', 'noopener');
  }

  function whatsappNumber(phone) {
    const digits = (phone || '').replace(/\D/g, '');
    return digits.startsWith('0') ? '265' + digits.slice(1) : digits;
  }

  // ── Labels ──
  const reasonText = {
    not_found: 'We could not find this plot.',
    not_verified: 'This plot is not currently verified in the land registry, so it is not on the market.',
    not_listed: 'This plot is not on the market right now. It may have been sold or withdrawn by the owner.',
    state_land: 'This is state-held land and is never offered on the marketplace.',
    unreachable: 'We could not reach LandLock right now. Check your connection and try again.'
  };

  const historyLabels = {
    registered: 'Registered in LandLock',
    approved: 'Approved by the land registry',
    listed: 'Listed',
    delisted: 'Withdrawn from the market',
    sold: 'Ownership transferred (sold)',
    leased: 'Leased',
    price_changed: 'Price changed'
  };

  // LandLock Estimate: from registered sales nearby (backend utils/valuation.py)
  let est = $derived(info.available ? info.estimate : null);
  let stats = $derived(info.available ? info.listing_stats : null);
  let gap = $derived(est?.value && listing?.listing_type === 'sale' && listing?.asking_price
    ? Math.round(((listing.asking_price - est.value) / est.value) * 100) : null);
  // Where the estimate and the asking price sit on the range bar (0 to 100)
  let barMin = $derived(est?.value ? Math.min(est.low, listing?.asking_price || est.low) * 0.95 : 0);
  let barMax = $derived(est?.value ? Math.max(est.high, listing?.asking_price || est.high) * 1.05 : 1);
  function barPos(v) { return Math.max(0, Math.min(100, ((v - barMin) / (barMax - barMin)) * 100)); }
  const confidenceText = {
    high: 'High confidence: many recorded sales in this area',
    medium: 'Medium confidence: a few recorded sales in this district',
    low: 'Low confidence: few recorded sales, so asking prices were used too'
  };
  function gapText(g) {
    if (g === null) return '';
    if (Math.abs(g) <= 5) return 'Asking price is in line with the estimate';
    return `Asking price is ${Math.abs(g)}% ${g > 0 ? 'above' : 'below'} the estimate`;
  }
  function daysText(d) {
    if (d === null || d === undefined) return '';
    if (d === 0) return 'Listed today';
    if (d < 60) return `${d} day${d === 1 ? '' : 's'} on LandLock`;
    return `${Math.round(d / 30)} months on LandLock`;
  }
  function distText(m) {
    if (m === null || m === undefined) return '';
    return m < 1000 ? `${m} m away` : `${(m / 1000).toFixed(1)} km away`;
  }

  function chiefLabel(v) {
    return {
      approved: 'Chief consent letter verified',
      submitted: 'Chief consent letter submitted, awaiting check',
      missing: 'No chief consent letter on file',
      not_applicable: 'City land (no chief approval needed)'
    }[v.chief_approval] ?? v.chief_approval;
  }

  let metaDescription = $derived(
    info.available
      ? `${formatPrice(listing.asking_price)} · ${listing.listing_type === 'lease' ? 'For lease' : 'For sale'}` +
        `${plot.location ? ' · ' + plot.location : ''}` +
        `${plot.area_m2 ? ' · ' + formatArea(plot.area_m2) : ''}. ` +
        (listing.description || 'Verified land on LandLock.').slice(0, 140)
      : 'This plot is not available on LandLock.'
  );
</script>

{#snippet slotPicker()}
  <div class="slot-picker">
    <p class="hint">Suggest up to 3 times that suit you. {Side} confirms one.</p>
    {#each visitSlots as _, i (i)}
      <div class="slot-row">
        <input type="datetime-local" min={minSlotValue()} bind:value={visitSlots[i]} aria-label={`Visit option ${i + 1}`} />
        {#if visitSlots.length > 1}
          <button type="button" class="icon-btn" onclick={() => removeSlot(i)} aria-label="Remove this time"><X size={14} /></button>
        {/if}
      </div>
    {/each}
    {#if visitSlots.length < 3}
      <button type="button" class="link-btn" onclick={addSlot}><Plus size={14} /> Add another time</button>
    {/if}
    <input class="visit-note" placeholder={`Anything ${side} should know? (optional)`} bind:value={visitNote} maxlength="500" />
  </div>
{/snippet}

<svelte:head>
  {#if info.available}
    <title>{listing.title} · {formatPrice(listing.asking_price)} · LandLock</title>
    <meta name="description" content={metaDescription} />
    <meta property="og:type" content="website" />
    <meta property="og:site_name" content="LandLock" />
    <meta property="og:title" content={`${listing.title} · ${formatPrice(listing.asking_price)}`} />
    <meta property="og:description" content={metaDescription} />
    <meta property="og:url" content={pageUrl} />
    {#if images.length}
      <meta property="og:image" content={mediaUrl(images[0].image_path)} />
      <meta name="twitter:card" content="summary_large_image" />
    {:else}
      <meta name="twitter:card" content="summary" />
    {/if}
    <link rel="canonical" href={pageUrl} />
  {:else}
    <title>Plot not available · LandLock</title>
    <meta name="robots" content="noindex" />
  {/if}
</svelte:head>

<svelte:window onkeydown={onKey} />

<Navbar userType="citizen" activeLink="/marketplace" userName={currentUser?.full_name || ''} showNotification={!!currentUser} />

<div class="plot-page">
  <div class="container">
    <a class="back" href="/marketplace"><ArrowLeft size={16} /> Back to marketplace</a>
  </div>

  {#if !info.available}
    <div class="container">
      <div class="unavailable">
        <ShieldAlert size={40} />
        <h1>This plot is not available</h1>
        <p>{reasonText[info.reason] ?? reasonText.not_listed}</p>
        <div class="unavailable-actions">
          <a class="btn primary" href="/marketplace">Browse available plots</a>
          {#if info.reason === 'unreachable'}
            <button class="btn" onclick={() => location.reload()}>Try again</button>
          {/if}
        </div>
      </div>
    </div>
  {:else}
    <div class="container">
      <!-- Gallery (FR-1.1) -->
      <section class="gallery" aria-label="Photos">
        {#if images.length}
          <div class="slides" ontouchstart={onTouchStart} ontouchend={onTouchEnd}>
            <img src={mediaUrl(images[slide].image_path)} alt={`${listing.title}, photo ${slide + 1} of ${images.length}`} />
            {#if images.length > 1}
              <button class="nav prev" aria-label="Previous photo" onclick={() => go(-1)}><ChevronLeft size={22} /></button>
              <button class="nav next" aria-label="Next photo" onclick={() => go(1)}><ChevronRight size={22} /></button>
              <span class="counter">{slide + 1} / {images.length}</span>
            {/if}
            {#if images[slide]?.source === 'registration'}
              <span class="source-tag">Photo taken at registration</span>
            {/if}
            {#if isOwner && listingPhotoCount < maxPhotos}
              <button class="add-photos" disabled={uploading} onclick={() => fileInput?.click()}>
                <ImagePlus size={16} /> {uploading ? 'Uploading…' : 'Add photos'}
              </button>
            {/if}
          </div>
          {#if images.length > 1}
            <div class="thumbs">
              {#each images as img, i (img.id)}
                <button class="thumb" class:active={i === slide} aria-label={`Show photo ${i + 1}`} onclick={() => (slide = i)}>
                  <img src={mediaUrl(img.image_path)} alt="" loading="lazy" />
                </button>
              {/each}
            </div>
          {/if}
        {:else}
          <div class="slides empty">
            <MapPin size={36} />
            {#if isOwner}
              <span>Buyers are far more likely to get in touch when they can see the land.</span>
              <button class="btn primary" disabled={uploading} onclick={() => fileInput?.click()}>
                <ImagePlus size={16} /> {uploading ? 'Uploading…' : 'Add photos'}
              </button>
            {:else}
              <span>No photos yet. See the boundary on the map below.</span>
            {/if}
          </div>
        {/if}
        <input bind:this={fileInput} type="file" accept="image/png,image/jpeg,image/gif,image/webp" multiple hidden onchange={onPhotosPicked} />
      </section>

      <div class="layout">
        <main class="main">
          <header class="title-block">
            <div class="badges">
              <span class="badge {listing.listing_type}">{listing.listing_type === 'lease' ? 'For lease' : 'For sale'}</span>
              {#if info.verification.registry_verified}
                <span class="badge ok"><ShieldCheck size={14} /> Registry verified</span>
              {:else}
                <span class="badge ok"><ShieldCheck size={14} /> Registry approved</span>
              {/if}
              {#if info.seller.identity_verified}
                <span class="badge ok"><BadgeCheck size={14} /> ID-verified owner</span>
              {/if}
            </div>
            <h1>{listing.title}</h1>
            {#if plot.location}
              <p class="location"><MapPin size={16} /> {plot.location}</p>
            {/if}
          </header>

          <section class="facts">
            {#if plot.area_m2}
              <div class="fact"><Ruler size={18} /><div><span>Area</span><strong>{formatArea(plot.area_m2)}</strong></div></div>
            {/if}
            {#if plot.land_use}
              <div class="fact"><Landmark size={18} /><div><span>Land use</span><strong class="cap">{plot.land_use}</strong></div></div>
            {/if}
            <div class="fact"><FileCheck size={18} /><div><span>Land type</span><strong>{plot.land_authority === 'city' ? 'City leasehold' : 'Customary (chief)'}</strong></div></div>
            <div class="fact"><Clock size={18} /><div><span>Listed</span><strong>{formatDate(listing.created_at)}</strong></div></div>
          </section>

          <section class="card">
            <h2>About this plot</h2>
            <p class="description">{listing.description || 'The seller has not added a description yet.'}</p>
            {#if plot.landmark_description}
              <p class="landmark"><strong>How to find it:</strong> {plot.landmark_description}</p>
            {/if}
            <dl class="attrs">
              {#if plot.district}<dt>District</dt><dd>{plot.district}</dd>{/if}
              {#if plot.traditional_authority}<dt>Traditional Authority</dt><dd>{plot.traditional_authority}</dd>{/if}
              {#if plot.village}<dt>Village</dt><dd>{plot.village}</dd>{/if}
              {#if plot.estimated_size}<dt>Declared size</dt><dd>{plot.estimated_size} {plot.size_unit || ''}</dd>{/if}
              <dt>Plot number</dt><dd>MLW-{plot.id}</dd>
            </dl>
          </section>

          {#if listing.structure}
            <section class="card">
              <h2>{listing.structure.label || 'Building on this plot'}</h2>
              <dl class="attrs">
                {#if listing.structure.structure_type}<dt>Type</dt><dd class="cap">{listing.structure.structure_type}</dd>{/if}
                {#if listing.structure.bedrooms}<dt>Bedrooms</dt><dd>{listing.structure.bedrooms}</dd>{/if}
                {#if listing.structure.bathrooms}<dt>Bathrooms</dt><dd>{listing.structure.bathrooms}</dd>{/if}
                {#if listing.structure.floor_area}<dt>Floor area</dt><dd>{listing.structure.floor_area} {listing.structure.floor_area_unit || 'sqm'}</dd>{/if}
                {#if listing.rent_period}<dt>Rent period</dt><dd class="cap">{listing.rent_period}</dd>{/if}
                {#if listing.deposit}<dt>Deposit</dt><dd>{formatPrice(listing.deposit)}</dd>{/if}
                {#if listing.min_lease_months}<dt>Minimum lease</dt><dd>{listing.min_lease_months} months</dd>{/if}
                {#if listing.available_from}<dt>Available from</dt><dd>{formatDate(listing.available_from)}</dd>{/if}
              </dl>
              {#if listing.structure.description}<p class="description">{listing.structure.description}</p>{/if}
              {#if Array.isArray(listing.structure.amenities) && listing.structure.amenities.length}
                <p class="landmark"><strong>Amenities:</strong> {listing.structure.amenities.join(', ')}</p>
              {/if}
              {#if Array.isArray(listing.utilities_included) && listing.utilities_included.length}
                <p class="landmark"><strong>Utilities included:</strong> {listing.utilities_included.join(', ')}</p>
              {/if}
            </section>
          {/if}

          <!-- Map (FR-1.2) -->
          <section class="card">
            <h2>Boundary and area</h2>
            <div class="map" bind:this={mapEl} aria-label="Map of the plot boundary"></div>
            <p class="legend">
              <span class="swatch plot"></span> Registered boundary
              {#if (info.context_areas ?? []).length}
                <span class="swatch area"></span> District / TA / village areas
              {/if}
            </p>
          </section>

          <!-- LandLock Estimate and recent sales nearby -->
          <section class="card value-card" id="value">
            <h2><TrendingUp size={18} /> What this plot is worth</h2>
            {#if est?.value}
              <div class="est-head">
                <div>
                  <span class="est-label">LandLock Estimate</span>
                  <strong class="est-value">{formatPrice(est.value)}</strong>
                  <span class="est-range">Likely between {formatPrice(est.low)} and {formatPrice(est.high)}</span>
                </div>
                <span class="conf {est.confidence}">{est.confidence} confidence</span>
              </div>
              <div class="bar" aria-hidden="true">
                <span class="band" style="left: {barPos(est.low)}%; width: {barPos(est.high) - barPos(est.low)}%"></span>
                <span class="mark est" style="left: {barPos(est.value)}%"></span>
                {#if listing.listing_type === 'sale' && listing.asking_price}
                  <span class="mark ask" style="left: {barPos(listing.asking_price)}%"><em>Asking</em></span>
                {/if}
              </div>
              {#if gap !== null}<p class="gap" class:over={gap > 5} class:under={gap < -5}>{gapText(gap)}.</p>{/if}
              <p class="est-how">
                <Info size={14} />
                <span>
                  Based on {est.sales_used} registered sale{est.sales_used === 1 ? '' : 's'} in {plot.district}{#if est.asking_used} and {est.asking_used} plot{est.asking_used === 1 ? '' : 's'} on sale now{/if},
                  at about {formatPrice(est.per_m2)} per m² for this plot's {formatArea(est.area_m2)}. {confidenceText[est.confidence]}.
                  A guide only, not an official valuation.
                </span>
              </p>
            {:else}
              <p class="muted">
                {#if est?.reason === 'no_size'}
                  We can't estimate this plot yet because its size isn't recorded.
                {:else}
                  Not enough registered sales in {plot.district} yet to estimate this plot. An estimate appears once at least 3 nearby sales are recorded on LandLock.
                {/if}
              </p>
            {/if}

            {#if info.nearby_sales?.length}
              <h3 class="sub-h">Recent sales nearby</h3>
              <ul class="sales">
                {#each info.nearby_sales as s, i (`${s.sold_at}-${s.plot_id}-${i}`)}
                  <li>
                    <div class="s-main">
                      <strong>{formatPrice(s.price)}</strong>
                      <span>{s.place}{s.area_m2 ? ` · ${formatArea(s.area_m2)}` : ''}{s.distance_m !== null ? ` · ${distText(s.distance_m)}` : ''}</span>
                    </div>
                    <div class="s-side">
                      {#if s.per_m2}<span class="ppm">{formatPrice(s.per_m2)}/m²</span>{/if}
                      <span class="when">Sold {formatDate(s.sold_at)}</span>
                    </div>
                  </li>
                {/each}
              </ul>
              <p class="tiny">Only sales witnessed and registered on LandLock are shown. Names are never shared.</p>
            {/if}
          </section>

          <!-- Price history (FR-1.4) -->
          <section class="card">
            <h2>Price and ownership history</h2>
            {#if info.price_history.length}
              <ol class="timeline">
                {#each info.price_history as event, i (i)}
                  <li class="ev {event.type}">
                    <div class="ev-date">{formatDate(event.date)}</div>
                    <div class="ev-body">
                      <strong>{historyLabels[event.type] ?? event.type}</strong>
                      {#if event.price !== undefined && event.price !== null}
                        <span class="ev-price">{formatPrice(event.price)}</span>
                      {/if}
                      {#if event.price_change}
                        <span class="ev-change" class:down={event.price_change < 0}>
                          {event.price_change < 0 ? '▼' : '▲'} {formatPrice(Math.abs(event.price_change))}
                        </span>
                      {/if}
                    </div>
                  </li>
                {/each}
              </ol>
            {:else}
              <p class="muted">No history recorded yet.</p>
            {/if}
          </section>
        </main>

        <aside class="side">
          <!-- Price + contact (FR-1.5) -->
          <section class="card price-card">
            <div class="price">
              {formatPrice(listing.asking_price)}
              {#if listing.listing_type === 'lease'}<span class="per">/ month</span>{/if}
            </div>
            {#if listing.under_offer && !offerLive}
              <p class="under-offer"><HandCoins size={14} /> Under offer. {isOwner ? 'See it in your leads inbox.' : `You can still make an offer, unless ${side} has accepted one.`}</p>
            {/if}
            {#if est?.value && listing.listing_type === 'sale'}
              <a class="est-mini" href="#value">
                <span>LandLock Estimate <b>{formatPrice(est.value)}</b></span>
                {#if gap !== null}<span class="gap-chip" class:over={gap > 5} class:under={gap < -5}>{Math.abs(gap) <= 5 ? 'Fair price' : `${Math.abs(gap)}% ${gap > 0 ? 'above' : 'below'}`}</span>{/if}
              </a>
            {/if}
            {#if stats}
              <p class="listing-stats">
                <Clock size={13} /><span>{daysText(stats.days_listed)}{stats.price_drops ? ` · price cut ${stats.price_drops === 1 ? 'once' : `${stats.price_drops} times`}, down ${formatPrice(stats.dropped_by)}` : ''}</span>
              </p>
            {/if}
            <div class="price-actions">
              <FavoriteButton listingId={listing.id} variant="labelled" />
              <button class="btn" onclick={() => copy(pageUrl, 'Link copied.')}><Share2 size={16} /> Share</button>
            </div>

            {#if listing?.face}
              <a class="seller" href={`/companies/${listing.face.org.id}`}>
                <div class="avatar org"><Briefcase size={20} /></div>
                <div>
                  <div class="seller-name">{listing.face.org.name} <BadgeCheck size={14} class="org-ok" /></div>
                  {#if listing.face.agent_name}<div class="seller-meta">Agent: {listing.face.agent_name}</div>{/if}
                  <div class="seller-meta">Verified company · handles enquiries and offers</div>
                </div>
              </a>
              <a class="org-line" href={`/sellers/${info.seller.id}`}>Land owner: <strong>{info.seller.name}</strong>{#if info.seller.rating?.count}{' · '}<Stars value={info.seller.rating.average} size={12} />{/if}</a>
            {:else}
            <a class="seller" href={`/sellers/${info.seller.id}`}>
              <div class="avatar">{(info.seller.name || '?').charAt(0).toUpperCase()}</div>
              <div>
                <div class="seller-name">{info.seller.name}</div>
                {#if info.seller.rating?.count}
                  <div class="seller-rating"><Stars value={info.seller.rating.average} size={13} /> {info.seller.rating.average} · {info.seller.rating.count} rating{info.seller.rating.count === 1 ? '' : 's'}</div>
                {/if}
                <div class="seller-meta">
                  {info.seller.identity_verified ? 'ID verified' : 'ID not verified'}
                  {#if info.seller.member_since}· member since {formatDate(info.seller.member_since)}{/if}
                </div>
              </div>
            </a>
            {/if}
            {#if listing.org && !listing.face}
              <a class="org-line" href={`/companies/${listing.org.id}`}><Briefcase size={14} /> Listed with <strong>{listing.org.name}</strong>{#if listing.org.verified}<BadgeCheck size={14} />{/if}</a>
            {/if}

            {#if canOffer && isSignedIn()}
              <div class="offer-box">
                {#if myOffer && offerLive}
                  <OfferPanel offer={myOffer} onchange={(o) => { myOffer = o; refreshContact(); }} />
                {:else if showOfferForm}
                  <form class="offer-form" onsubmit={sendOffer}>
                    <h3>Make an offer</h3>
                    <label for="o-amount">Your offer</label>
                    <div class="money"><b>MK</b><input id="o-amount" inputmode="numeric" bind:value={offerForm.amount} required /></div>
                    <div class="chips">
                      <button type="button" class="chip" onclick={() => offerAt(0)}>Asking price</button>
                      <button type="button" class="chip" onclick={() => offerAt(5)}>5% less</button>
                      <button type="button" class="chip" onclick={() => offerAt(10)}>10% less</button>
                    </div>
                    <label for="o-date">Pay and complete by (optional)</label>
                    <input id="o-date" type="date" min={new Date().toISOString().slice(0, 10)} bind:value={offerForm.completion_date} />
                    <label for="o-cond">Conditions (optional)</label>
                    <textarea id="o-cond" rows="2" maxlength="500" bind:value={offerForm.conditions} placeholder="e.g. Pay in two parts; survey first"></textarea>
                    <p class="muted small">{Side} can accept, decline or answer with another price. Nothing is paid until the sale is approved on LandLock.</p>
                    <div class="contact-links">
                      <button class="btn primary" disabled={sendingOffer}>{sendingOffer ? 'Sending…' : 'Send offer'}</button>
                      <button type="button" class="btn" onclick={() => (showOfferForm = false)}>Cancel</button>
                    </div>
                  </form>
                {:else}
                  {#if myOffer}<p class="muted small">Your last offer ({formatPrice(myOffer.amount)}) was {myOffer.status_label.toLowerCase()}.</p>{/if}
                  <button class="btn primary full" onclick={openOfferForm}><HandCoins size={16} /> {myOffer ? 'Make a new offer' : 'Make an offer'}</button>
                {/if}
              </div>
            {/if}

            <div class="contact">
              {#if contact.state === 'loading'}
                <Skeleton width="85%" height="0.95rem" />
                <Skeleton height="2.75rem" radius="10px" />
              {:else if contact.state === 'signed_out' || !isSignedIn()}
                <p>Log in to contact {side}. Their phone number is shared only if they agree.</p>
                <button class="btn primary full" onclick={() => goto('/login')}>Log in to contact</button>
              {:else if contact.state === 'own_listing'}
                <p>{contact.managing ? `You answer enquiries on this listing${listing?.face ? ` for ${listing.face.org.name}` : ''}.` : 'This is your listing.'}</p>
                <a class="btn full" href="/leads">Open your leads inbox</a>
              {:else if contact.state === 'none'}
                <form class="contact-form" onsubmit={sendInterest}>
                  <h3>Contact {side}</h3>
                  <label for="c-name">Your name</label>
                  <input id="c-name" bind:value={form.contact_name} maxlength="120" autocomplete="name" required />
                  <div class="two">
                    <div>
                      <label for="c-phone">Phone</label>
                      <input id="c-phone" type="tel" bind:value={form.contact_phone} autocomplete="tel" required />
                    </div>
                    <div>
                      <label for="c-email">Email <span class="opt">(optional)</span></label>
                      <input id="c-email" type="email" bind:value={form.contact_email} autocomplete="email" />
                    </div>
                  </div>
                  <label for="interest-msg">Message</label>
                  <textarea id="interest-msg" rows="3" bind:value={form.message} maxlength="1000"></textarea>
                  <label class="check">
                    <input type="checkbox" bind:checked={form.wants_visit} />
                    I'd like to visit the plot
                  </label>
                  {#if form.wants_visit}
                    {@render slotPicker()}
                  {/if}
                  {#if formError}<p class="form-error">{formError}</p>{/if}
                  <button class="btn primary full" type="submit" disabled={sendingInterest}>
                    {sendingInterest ? 'Sending…' : 'Send message'}
                  </button>
                  <p class="hint">{Side} sees your name, phone and message. Their phone number is shared with you only if they accept.</p>
                </form>
              {:else if ['pending_consent', 'contact_shared', 'rejected'].includes(contact.state)}
                <div class="lead-state">
                  <span class="lead-pill {contact.lead_status}">{contact.lead_label || 'Sent'}</span>
                  {#if contact.requested_at}<span class="muted">Sent {formatDate(contact.requested_at)}</span>{/if}
                </div>

                {#if contact.state === 'pending_consent'}
                  <p><strong>Message sent.</strong> You'll be notified when {side} replies.</p>
                {:else if contact.state === 'contact_shared'}
                  <p>{Side} shared their contact details with you.</p>
                  <div class="contact-links">
                    <a class="btn primary" href={`/chat/${contact.interest_id}`}><MessageCircle size={16} /> Chat</a>
                    {#if contact.seller_phone}
                      <a class="btn" href={`tel:${contact.seller_phone}`}><Phone size={16} /> Call</a>
                      <a class="btn" href={`https://wa.me/${whatsappNumber(contact.seller_phone)}`} target="_blank" rel="noopener">WhatsApp</a>
                    {/if}
                  </div>
                {:else}
                  <p>{Side} is not taking this enquiry further.</p>
                {/if}

                {#if contact.state !== 'rejected' && !['sold', 'closed'].includes(contact.lead_status)}
                  <div class="visit-box">
                    <div class="visit-title"><CalendarDays size={16} /> Site visit</div>
                    {#if contact.open_visit?.status === 'confirmed'}
                      <p><strong>Confirmed:</strong> {formatSlot(contact.open_visit.confirmed_slot)}</p>
                      {#if contact.open_visit.seller_note}<p class="muted">{listing?.face ? listing.face.org.name : 'Owner'}: {contact.open_visit.seller_note}</p>{/if}
                      <p class="hint">We'll remind you the day before.</p>
                      <button class="btn small" onclick={() => cancelMyVisit(contact.open_visit.id)}>Cancel visit</button>
                    {:else if contact.open_visit?.status === 'requested'}
                      <p>Waiting for {side} to pick one of:</p>
                      <ul class="slot-list">
                        {#each contact.open_visit.proposed_slots as slot (slot)}<li>{formatSlot(slot)}</li>{/each}
                      </ul>
                      <button class="btn small" onclick={() => cancelMyVisit(contact.open_visit.id)}>Withdraw request</button>
                    {:else if showVisitForm}
                      {#if contact.last_visit?.status === 'declined'}
                        <p class="muted">{Side} couldn't make your last times{contact.last_visit.seller_note ? `: ${contact.last_visit.seller_note}` : '.'}</p>
                      {/if}
                      {@render slotPicker()}
                      <div class="contact-links">
                        <button class="btn primary" disabled={sendingVisit} onclick={sendVisitRequest}>
                          {sendingVisit ? 'Sending…' : 'Send visit request'}
                        </button>
                        <button class="btn" onclick={() => (showVisitForm = false)}>Cancel</button>
                      </div>
                    {:else}
                      {#if contact.last_visit?.status === 'declined'}
                        <p class="muted">{Side} asked for different times{contact.last_visit.seller_note ? `: ${contact.last_visit.seller_note}` : '.'}</p>
                      {/if}
                      <button class="btn full" onclick={() => (showVisitForm = true)}><CalendarDays size={16} /> Request a visit</button>
                    {/if}
                  </div>
                {/if}
              {:else}
                <p class="muted">Contact options are unavailable right now.</p>
              {/if}
            </div>
          </section>

          {#if isOwner && !contact.managing}
            <a class="helper-link" href={`/helpers?plot=${plot?.id}`}><Handshake size={15} /> Ask someone to sell or answer buyers for you</a>
          {/if}
          {#if !isOwner}
            <div class="report">
              {#if reported}
                <p class="muted small"><Flag size={13} /> You reported this listing. An admin will look at it.</p>
              {:else if showReport}
                <form class="card report-form" onsubmit={sendReport}>
                  <h3><Flag size={16} /> Report this listing</h3>
                  {#each reasons as r (r.value)}
                    <label class="radio"><input type="radio" name="reason" value={r.value} bind:group={report.reason} /> {r.label}</label>
                  {/each}
                  <textarea rows="2" maxlength="1000" bind:value={report.details} placeholder={report.reason === 'other' ? 'Tell us what is wrong' : 'Anything else the admin should know (optional)'}></textarea>
                  <p class="muted small">The owner is not told who reported it.</p>
                  <div class="contact-links">
                    <button class="btn primary" disabled={reporting}>{reporting ? 'Sending…' : 'Send report'}</button>
                    <button type="button" class="btn" onclick={() => (showReport = false)}>Cancel</button>
                  </div>
                </form>
              {:else}
                <button class="link-btn" onclick={openReport}><Flag size={13} /> Report this listing</button>
              {/if}
            </div>
          {/if}

          <!-- Verification (FR-1.3) -->
          <section class="card" id="verification">
            <h2>Verification</h2>
            <ul class="checks">
              <li class="yes"><ShieldCheck size={16} />
                {info.verification.registry_verified ? 'Verified in the land registry' : 'Approved by a land official'}
                {#if info.verification.approved_at}<small>{formatDate(info.verification.approved_at)}</small>{/if}
              </li>
              <li class:yes={info.verification.chief_approval === 'approved' || info.verification.chief_approval === 'not_applicable'}>
                <Landmark size={16} /> {chiefLabel(info.verification)}
              </li>
              <li class:yes={info.verification.authority_document.verified}>
                <FileCheck size={16} />
                {info.verification.authority_document.verified
                  ? 'Authority document verified'
                  : info.verification.authority_document.on_file ? 'Authority document not yet verified' : 'No authority document on file'}
              </li>
              <li class:yes={info.verification.owner_identity_verified}>
                <BadgeCheck size={16} /> {info.verification.owner_identity_verified ? "Owner's national ID verified" : "Owner's ID not verified"}
              </li>
            </ul>
          </section>

          <!-- Share (FR-1.7) -->
          <section class="card">
            <h2>Share</h2>
            <div class="share">
              <button class="btn" onclick={() => copy(pageUrl, 'Link copied.')}><LinkIcon size={16} /> Copy link</button>
              <button class="btn" onclick={whatsappShare}><MessageCircle size={16} /> WhatsApp</button>
              <button class="btn" onclick={() => copy(verificationLink(plot.id, info.verification_code), 'Verification link copied.')}>
                <ShieldCheck size={16} /> Copy verification link
              </button>
            </div>
            <p class="hint">A verification link shows anyone the plot's registry status today, and says so if the owner or status has changed since you shared it.</p>
          </section>
        </aside>
      </div>

      <!-- Similar plots (FR-1.6) -->
      {#if info.similar.length}
        <section class="similar">
          <h2>Similar plots nearby</h2>
          <div class="similar-grid">
            {#each info.similar as card (card.listing_id)}
              <a class="sim-card" href={`/plots/${card.plot_id}`}>
                <div class="sim-cover">
                  {#if card.cover_image}
                    <img src={mediaUrl(card.cover_image)} alt="" loading="lazy" />
                  {:else}
                    <MapPin size={28} />
                  {/if}
                  <div class="sim-fav"><FavoriteButton listingId={card.listing_id} size={18} /></div>
                </div>
                <div class="sim-body">
                  <strong>{formatPrice(card.asking_price)}</strong>
                  <span class="sim-title">{card.title}</span>
                  <span class="muted">
                    {[card.location, formatArea(card.area_m2), card.distance_m != null ? `${(card.distance_m / 1000).toFixed(1)} km away` : null].filter(Boolean).join(' · ')}
                  </span>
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
  .plot-page { min-height: 100vh; background: var(--surface-canvas); padding-bottom: 4rem; color: var(--text-heading); font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }
  .plot-page :global(*) { box-sizing: border-box; }
  .plot-page h1, .plot-page h2, .plot-page p, .plot-page ol, .plot-page ul, .plot-page dl { margin-top: 0; }
  .container { max-width: 1200px; margin: 0 auto; padding: 0 1.5rem; }
  .back { display: inline-flex; align-items: center; gap: 6px; margin: 1.25rem 0 1rem; color: var(--text-secondary); font-size: 0.875rem; font-weight: 600; text-decoration: none; }
  .back:hover { color: var(--color-primary); }

  .btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0.625rem 1rem; border-radius: var(--radius-pill); border: 1px solid var(--border); background: var(--surface-card); color: var(--text-heading); font-weight: 600; font-size: 0.9375rem; cursor: pointer; text-decoration: none; }
  .btn:hover { border-color: var(--border-strong); }
  .btn.primary { background: var(--color-primary); border-color: var(--color-primary); color: var(--text-on-primary); }
  .btn.primary:hover { background: var(--color-primary-hover); }
  .btn:disabled { opacity: 0.6; cursor: wait; }
  .btn.full { width: 100%; }

  .unavailable { background: var(--surface-card); border: 1px solid var(--border); border-radius: 16px; padding: 3rem 1.5rem; text-align: center; color: var(--text-secondary); display: flex; flex-direction: column; align-items: center; gap: 0.75rem; }
  .unavailable h1 { color: var(--text-heading); font-size: 1.5rem; }
  .unavailable-actions { display: flex; gap: 0.75rem; margin-top: 0.5rem; flex-wrap: wrap; justify-content: center; }

  .gallery { margin-bottom: 1.5rem; }
  .slides { position: relative; aspect-ratio: 16 / 9; max-height: 520px; width: 100%; border-radius: 16px; overflow: hidden; background: var(--surface-strong); touch-action: pan-y; }
  .slides img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .slides.empty { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 0.5rem; color: var(--text-tertiary); aspect-ratio: 21 / 6; }
  .nav { position: absolute; top: 50%; transform: translateY(-50%); width: 40px; height: 40px; border-radius: 50%; border: none; background: color-mix(in srgb, var(--surface-card) 90%, transparent); color: var(--text-heading); display: flex; align-items: center; justify-content: center; cursor: pointer; box-shadow: 0 2px 8px rgba(0,0,0,0.15); }
  .nav.prev { left: 12px; }
  .nav.next { right: 12px; }
  .counter { position: absolute; bottom: 12px; right: 12px; background: rgba(0,0,0,0.6); color: var(--text-on-primary); border-radius: 20px; padding: 4px 10px; font-size: 0.8125rem; }
  .source-tag { position: absolute; bottom: 12px; left: 12px; background: rgba(0,0,0,0.6); color: var(--text-on-primary); border-radius: var(--radius-pill); padding: 4px 10px; font-size: 0.75rem; }
  .add-photos { position: absolute; top: 12px; right: 12px; display: inline-flex; align-items: center; gap: 6px; border: none; background: color-mix(in srgb, var(--surface-card) 95%, transparent); color: var(--text-heading); border-radius: var(--radius-pill); padding: 8px 14px; font-weight: 600; font-size: 0.875rem; cursor: pointer; box-shadow: 0 2px 8px rgba(0,0,0,0.15); }
  .add-photos:hover { color: var(--color-primary); }
  .add-photos:disabled { opacity: 0.7; cursor: wait; }
  .thumbs { display: flex; gap: 0.5rem; margin-top: 0.5rem; overflow-x: auto; }
  .thumb { flex: 0 0 72px; height: 54px; border-radius: 8px; overflow: hidden; border: 2px solid transparent; padding: 0; cursor: pointer; background: var(--surface-strong); }
  .thumb.active { border-color: var(--color-primary); }
  .thumb img { width: 100%; height: 100%; object-fit: cover; }

  .layout { display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 1.5rem; align-items: start; }
  .side { position: sticky; top: 1rem; display: flex; flex-direction: column; gap: 1rem; }
  .main { display: flex; flex-direction: column; gap: 1rem; }

  .card { background: var(--surface-card); border: none; border-radius: var(--radius-card); padding: 1.25rem;
    box-shadow: var(--shadow-card);
  }
  .card h2 { font-size: 1.0625rem; font-weight: 700; margin-bottom: 0.75rem; }

  .title-block h1 { font-size: 1.875rem; font-weight: 800; line-height: 1.25; margin: 0.5rem 0; }
  .location { display: flex; align-items: center; gap: 6px; color: var(--text-secondary); }
  .badges { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .badge { display: inline-flex; align-items: center; gap: 4px; font-size: 0.75rem; font-weight: 700; padding: 4px 10px; border-radius: 20px; background: var(--color-success-soft); color: var(--color-success-text); }
  .badge.lease { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .badge.ok { background: var(--color-success-soft); color: var(--color-success-text); }

  .facts { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 0.75rem; }
  .fact { display: flex; gap: 0.625rem; align-items: center; background: var(--surface-card); border: none; border-radius: var(--radius-card); padding: 0.75rem; color: var(--color-primary);
    box-shadow: var(--shadow-card);
  }
  .fact span { display: block; font-size: 0.75rem; color: var(--text-tertiary); }
  .fact strong { display: block; color: var(--text-heading); font-size: 0.9375rem; }
  .fact strong.cap { text-transform: capitalize; }

  .description { color: var(--text-body); line-height: 1.6; white-space: pre-wrap; }
  .landmark { margin-top: 0.75rem; color: var(--text-body); }
  .attrs { display: grid; grid-template-columns: max-content 1fr; gap: 0.375rem 1rem; margin-top: 1rem; font-size: 0.9375rem; }
  .attrs dt { color: var(--text-tertiary); }
  .attrs dd { margin: 0; font-weight: 600; }
  .attrs dd.cap { text-transform: capitalize; }

  .map { height: 360px; border-radius: 12px; overflow: hidden; background: var(--surface-strong); z-index: 0; }
  .legend { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; font-size: 0.8125rem; color: var(--text-tertiary); margin-top: 0.5rem; }
  .swatch { display: inline-block; width: 14px; height: 10px; border-radius: 2px; }
  .swatch.plot { background: rgba(34,197,94,0.4); border: 2px solid var(--color-primary); }
  .swatch.area { border: 2px dashed var(--text-tertiary); margin-left: 0.5rem; }

  .value-card h2 { display: flex; align-items: center; gap: 0.4rem; }
  .est-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 0.75rem; flex-wrap: wrap; }
  .est-head > div { display: flex; flex-direction: column; gap: 2px; }
  .est-label { font-size: 0.8rem; font-weight: 700; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.04em; }
  .est-value { font-size: 1.9rem; font-weight: 800; color: var(--text-heading); line-height: 1.15; }
  .est-range { font-size: 0.875rem; color: var(--text-muted); }
  .conf { font-size: 0.75rem; font-weight: 700; padding: 0.3rem 0.7rem; border-radius: 999px; text-transform: capitalize; white-space: nowrap; }
  .conf.high { background: var(--color-primary-soft); color: var(--color-primary); }
  .conf.medium { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .conf.low { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .bar { position: relative; height: 10px; border-radius: 999px; background: var(--surface-sunken); margin: 1.6rem 0 0.6rem; }
  .bar .band { position: absolute; top: 0; bottom: 0; border-radius: 999px; background: var(--color-primary-soft); }
  .bar .mark { position: absolute; top: 50%; width: 14px; height: 14px; border-radius: 50%; transform: translate(-50%, -50%); border: 3px solid var(--surface-card); }
  .bar .mark.est { background: var(--color-primary); }
  .bar .mark.ask { background: var(--color-amber); }
  .bar .mark.ask em { position: absolute; bottom: 16px; left: 50%; transform: translateX(-50%); font-style: normal; font-size: 0.7rem; font-weight: 700; color: var(--color-amber-text); white-space: nowrap; }
  .gap { margin: 0.25rem 0 0; font-size: 0.875rem; font-weight: 600; color: var(--color-primary); }
  .gap.over { color: var(--color-amber-text); }
  .gap.under { color: var(--color-blue-text); }
  .est-how { display: flex; gap: 6px; align-items: flex-start; margin: 0.75rem 0 0; padding: 0.65rem 0.8rem; border-radius: 12px; background: var(--surface-muted); font-size: 0.8rem; line-height: 1.45; color: var(--text-body); }
  .est-how :global(svg) { flex-shrink: 0; margin-top: 2px; }
  .sub-h { margin: 1.25rem 0 0.5rem; font-size: 0.95rem; font-weight: 700; color: var(--text-heading); }
  .sales { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
  .sales li { display: flex; justify-content: space-between; gap: 0.75rem; padding: 0.6rem 0; border-top: 1px solid var(--border-subtle); }
  .sales li:first-child { border-top: none; }
  .s-main, .s-side { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .s-main strong { color: var(--text-heading); }
  .s-main span, .when { font-size: 0.8rem; color: var(--text-muted); overflow-wrap: anywhere; }
  .s-side { align-items: flex-end; text-align: right; flex-shrink: 0; }
  .ppm { font-size: 0.8rem; font-weight: 700; color: var(--text-heading); }
  .tiny { margin: 0.5rem 0 0; font-size: 0.75rem; color: var(--text-muted); }
  .est-mini { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; margin-top: 0.6rem; padding: 0.55rem 0.75rem; border-radius: 12px; background: var(--surface-muted); font-size: 0.85rem; color: var(--text-body); text-decoration: none; }
  .est-mini b { color: var(--text-heading); }
  .gap-chip { font-size: 0.72rem; font-weight: 700; padding: 0.2rem 0.55rem; border-radius: 999px; background: var(--color-primary-soft); color: var(--color-primary); }
  .gap-chip.over { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .gap-chip.under { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .listing-stats :global(svg) { flex-shrink: 0; margin-top: 2px; }
  .gap-chip { white-space: nowrap; }
  .listing-stats { display: flex; align-items: flex-start; gap: 5px; margin: 0.5rem 0 0; font-size: 0.8rem; color: var(--text-muted); }
  .timeline { list-style: none; border-left: 2px solid var(--border); margin-left: 0.5rem; padding-left: 1rem; display: flex; flex-direction: column; gap: 0.875rem; }
  .ev { position: relative; }
  .ev::before { content: ''; position: absolute; left: calc(-1rem - 7px); top: 4px; width: 12px; height: 12px; border-radius: 50%; background: var(--surface-stronger); border: 2px solid var(--surface-card); }
  .ev.listed::before { background: var(--color-primary); }
  .ev.sold::before, .ev.leased::before { background: var(--color-blue-text); }
  .ev.delisted::before { background: var(--color-amber); }
  .ev-date { font-size: 0.75rem; color: var(--text-tertiary); }
  .ev-body { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: baseline; }
  .ev-price { font-weight: 700; color: var(--color-primary); }
  .ev-change { font-size: 0.8125rem; font-weight: 600; color: var(--color-error-text); }
  .ev-change.down { color: var(--color-success-text); }

  .price-card .price { font-size: 2rem; font-weight: 800; color: var(--color-primary); }
  .per { font-size: 0.875rem; color: var(--text-tertiary); font-weight: 500; }
  .price-actions { display: flex; gap: 0.5rem; margin: 0.75rem 0 1rem; }
  .under-offer { display: flex; align-items: center; gap: 6px; margin: 0.25rem 0 0; padding: 0.4rem 0.7rem; border-radius: 10px; background: var(--color-amber-soft); color: var(--color-amber-text); font-size: 0.8125rem; font-weight: 600; }
  .offer-box { display: flex; flex-direction: column; gap: 0.5rem; }
  .offer-form { display: flex; flex-direction: column; gap: 0.4rem; }
  .offer-form h3 { margin: 0 0 0.2rem; font-size: 1rem; color: var(--text-heading); }
  .offer-form label { font-size: 0.8rem; font-weight: 600; color: var(--text-muted); margin-top: 0.2rem; }
  .offer-form input[type='date'], .offer-form textarea { border: 1px solid var(--border); border-radius: 12px; padding: 0.55rem 0.75rem; font: inherit; background: var(--surface-card); color: var(--text-heading); min-width: 0; }
  .offer-form .money { display: flex; align-items: center; border: 1px solid var(--border); border-radius: 12px; background: var(--surface-card); overflow: hidden; }
  .offer-form .money:focus-within { border-color: var(--color-primary); box-shadow: 0 0 0 3px var(--color-primary-soft); }
  .offer-form .money b { padding: 0 0.6rem 0 0.8rem; color: var(--text-muted); font-size: 0.85rem; }
  .offer-form .money input { flex: 1; min-width: 0; border: none; padding: 0.65rem 0.75rem 0.65rem 0; font: inherit; font-size: 1.1rem; font-weight: 800; background: transparent; color: var(--text-heading); outline: none; }
  .chips { display: flex; gap: 0.35rem; flex-wrap: wrap; }
  .chip { border: none; background: var(--surface-sunken); color: var(--text-heading); border-radius: 999px; padding: 0.3rem 0.7rem; font: inherit; font-size: 0.78rem; font-weight: 600; cursor: pointer; }
  .chip:hover { background: var(--surface-hover); }
  .small { font-size: 0.8rem; margin: 0; }
  a.seller { text-decoration: none; color: inherit; }
  a.seller:hover { outline: 2px solid var(--color-primary-soft); }
  .seller-rating { display: flex; align-items: center; gap: 4px; font-size: 0.78rem; color: var(--text-muted); }
  .report { display: flex; justify-content: center; }
  .link-btn { display: inline-flex; align-items: center; gap: 5px; border: none; background: none; color: var(--text-muted); font: inherit; font-size: 0.82rem; cursor: pointer; padding: 0.25rem; text-decoration: underline; }
  .link-btn:hover { color: var(--color-error-text); }
  .report-form { display: flex; flex-direction: column; gap: 0.45rem; width: 100%; }
  .report-form h3 { display: flex; align-items: center; gap: 6px; margin: 0 0 0.25rem; font-size: 1rem; color: var(--text-heading); }
  .radio { display: flex; align-items: center; gap: 8px; font-size: 0.875rem; color: var(--text-body); }
  .report-form textarea { border: 1px solid var(--border); border-radius: 12px; padding: 0.55rem 0.75rem; font: inherit; background: var(--surface-card); color: var(--text-heading); }
  .seller { display: flex; gap: 0.75rem; align-items: center; padding: 0.75rem; background: var(--surface-subtle); border-radius: 12px; margin-bottom: 0.75rem; }
  :global(.org-ok) { color: var(--color-primary); vertical-align: -2px; }
  .avatar { width: 44px; height: 44px; border-radius: 50%; background: var(--color-primary); color: var(--text-on-primary); display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 1.125rem; flex-shrink: 0; }
  .avatar.org { border-radius: 14px; background: var(--color-primary-soft); color: var(--color-primary); }
  .seller-name { font-weight: 700; }
  .seller-meta { font-size: 0.8125rem; color: var(--text-tertiary); }
  .org-line { display: flex; align-items: center; gap: 5px; margin: -0.35rem 0 0.75rem; font-size: 0.85rem; color: var(--text-muted); text-decoration: none; flex-wrap: wrap; }
  .org-line strong { color: var(--text-heading); }
  .org-line :global(svg:last-child) { color: var(--color-primary); }
  .helper-link { display: inline-flex; align-items: center; gap: 6px; margin-top: 0.75rem; font-size: 0.88rem; font-weight: 600; color: var(--color-primary); text-decoration: none; }
  .contact { margin-top: 1rem; display: flex; flex-direction: column; gap: 0.625rem; font-size: 0.9375rem; color: var(--text-body); }
  .contact label { font-size: 0.8125rem; font-weight: 600; color: var(--text-secondary); }
  .contact textarea { width: 100%; border: 1px solid var(--border); border-radius: 10px; padding: 0.625rem; font: inherit; resize: vertical; }
  .contact-links { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .contact-form { display: flex; flex-direction: column; gap: 0.5rem; }
  .contact-form h3 { font-size: 1rem; font-weight: 700; color: var(--text-heading); margin-bottom: 0.25rem; }
  .contact-form input:not([type='checkbox']), .slot-picker input { width: 100%; border: 1px solid var(--border); border-radius: 10px; padding: 0.5rem 0.625rem; font: inherit; font-size: 0.9375rem; background: var(--surface-card); }
  .contact-form input:focus, .contact textarea:focus, .slot-picker input:focus { outline: 2px solid var(--color-success-border); border-color: var(--color-primary); }
  .two { display: grid; grid-template-columns: 1fr 1fr; gap: 0.5rem; }
  .two > div { display: flex; flex-direction: column; gap: 0.25rem; min-width: 0; }
  .opt { font-weight: 400; color: var(--text-subtle); }
  .check { display: flex; align-items: center; gap: 0.5rem; font-size: 0.9375rem !important; font-weight: 600; color: var(--text-heading) !important; cursor: pointer; margin-top: 0.25rem; }
  .check input { width: 16px; height: 16px; accent-color: var(--color-primary); }
  .form-error { color: var(--color-error-text); font-size: 0.875rem; background: var(--color-error-soft); border-radius: 8px; padding: 0.5rem 0.625rem; }
  .slot-picker { display: flex; flex-direction: column; gap: 0.4rem; background: var(--surface-subtle); border-radius: 10px; padding: 0.625rem; }
  .slot-row { display: flex; gap: 0.375rem; align-items: center; }
  .icon-btn { border: 1px solid var(--border); background: var(--surface-card); border-radius: 8px; width: 32px; height: 32px; display: inline-flex; align-items: center; justify-content: center; cursor: pointer; color: var(--text-tertiary); flex-shrink: 0; }
  .link-btn { align-self: flex-start; border: none; background: none; color: var(--color-primary); font-weight: 600; font-size: 0.875rem; display: inline-flex; align-items: center; gap: 4px; cursor: pointer; padding: 0.125rem 0; }
  .lead-state { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
  .lead-pill { font-size: 0.75rem; font-weight: 700; padding: 3px 10px; border-radius: 20px; background: var(--color-amber-soft); color: var(--color-error-text); }
  .lead-pill.contacted { background: var(--color-blue-soft); color: #0e7490; }
  .lead-pill.visit_booked { background: var(--color-purple-soft); color: var(--color-purple); }
  .lead-pill.offer { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .lead-pill.sold { background: var(--color-success-soft); color: var(--color-success-text); }
  .lead-pill.closed { background: var(--surface-sunken); color: var(--text-secondary); }
  .visit-box { border-top: 1px solid var(--border); padding-top: 0.75rem; margin-top: 0.25rem; display: flex; flex-direction: column; gap: 0.5rem; }
  .visit-title { display: flex; align-items: center; gap: 6px; font-weight: 700; color: var(--text-heading); }
  .slot-list { margin: 0 0 0 1.1rem; list-style: disc; color: var(--text-body); }
  .btn.small { padding: 0.375rem 0.75rem; font-size: 0.8125rem; align-self: flex-start; }
  @media (max-width: 420px) { .two { grid-template-columns: 1fr; } }
  .hint { font-size: 0.8125rem; color: var(--text-tertiary); }
  .muted { color: var(--text-tertiary); font-size: 0.875rem; }

  .checks { list-style: none; display: flex; flex-direction: column; gap: 0.625rem; font-size: 0.9375rem; }
  .checks li { display: flex; align-items: center; gap: 0.5rem; color: var(--color-amber-text); flex-wrap: wrap; }
  .checks li.yes { color: var(--color-success-text); }
  .checks small { color: var(--text-tertiary); margin-left: auto; }
  .share { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 0.5rem; }

  .similar { margin-top: 2rem; }
  .similar h2 { font-size: 1.25rem; font-weight: 800; margin-bottom: 1rem; }
  .similar-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 1rem; }
  .sim-card { background: var(--surface-card); border: none; border-radius: var(--radius-card); overflow: hidden; text-decoration: none; color: inherit; display: flex; flex-direction: column;
    box-shadow: var(--shadow-card);
  }
  .sim-card:hover { border-color: #007A3D66; }
  .sim-cover { position: relative; height: 140px; background: var(--surface-sunken); display: flex; align-items: center; justify-content: center; color: var(--text-subtle); }
  .sim-cover img { width: 100%; height: 100%; object-fit: cover; }
  .sim-fav { position: absolute; top: 8px; right: 8px; }
  .sim-body { padding: 0.75rem; display: flex; flex-direction: column; gap: 2px; }
  .sim-body strong { color: var(--color-primary); font-size: 1.0625rem; }
  .sim-title { font-weight: 600; }

  @media (max-width: 960px) {
    .layout { grid-template-columns: 1fr; }
    .side { position: static; }
  }
  @media (max-width: 600px) {
    .container { padding: 0 1rem; }
    .title-block h1 { font-size: 1.5rem; }
    .slides { aspect-ratio: 4 / 3; border-radius: 12px; }
    .map { height: 280px; }
  }
</style>
