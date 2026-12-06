<script lang="ts">
  import { onMount } from 'svelte';
  import { MapPin, Search, Filter, BellPlus, BedDouble, Building2, Landmark, List, Map as MapIcon, X } from 'lucide-svelte';
  import MarketMap from '$lib/components/MarketMap.svelte';
  import { replaceState } from '$app/navigation';
  import { searchRentals, publicWaitlists, joinWaitlist, UNIT_TYPES, typeLabel, money, unitWord, buildingTypeLabel } from '$lib/rentals.js';
  import { ListOrdered } from 'lucide-svelte';
  import { goto } from '$app/navigation';
  import { createSavedSearch } from '$lib/leads.js';
  import { showToast } from '$lib/notify';
  import { fetchListings, listingImageUrl } from '$lib/api.js';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import FavoriteButton from '$lib/components/FavoriteButton.svelte';
  import { loadFavoriteIds } from '$lib/marketplace.js';

  let listings: any[] = [];
  let filteredListings: any[] = [];
  let isLoading = true;
  let error: string | null = null;
  let currentUser: any = null;

  // Filters
  let activeFilter: 'all' | 'sale' | 'lease' | 'rent' = 'all';
  // Units to rent inside buildings (flats, rooms, shops ...)
  let rentals: any[] = [];
  let filteredRentals: any[] = [];
  let unitType = '';
  let waitlists: any[] = [];
  let joinType: Record<number, string> = {};
  let joining = 0;
  let minBeds = '';
  let searchQuery = '';
  let district = '';
  let minPrice = '';
  let maxPrice = '';
  let savingSearch = false;
  let saveSms = false;
  let showSaveBox = false;
  // Search (FR-2): sort, size, map view, drawn area, paging. All of it lives
  // in the address, so a search can be shared and survives the back button.
  const PAGE = 12;
  const SORTS = [
    { value: 'newest', label: 'Newest' },
    { value: 'price_asc', label: 'Price: low to high' },
    { value: 'price_desc', label: 'Price: high to low' },
    { value: 'size_desc', label: 'Size: largest first' },
    { value: 'size_asc', label: 'Size: smallest first' }
  ];
  let sortBy = 'newest';
  let minArea = '';
  let maxArea = '';
  let view: 'list' | 'map' = 'list';
  let area: number[][] | null = null;
  let limit = PAGE;
  let hoverId: number | null = null;
  let ready = false;

  $: districts = [...new Set([...listings.map((l) => l.location), ...rentals.map((r) => r.district)].filter((d) => d && d !== 'N/A'))].sort();
  $: renting = activeFilter === 'rent';
  // "All" mixes land listings with homes, flats and shops to rent, newest first,
  // and alternates the two so neither kind buries the other.
  const newest = (a: any, b: any) => ((a.created_at || '') < (b.created_at || '') ? 1 : (a.created_at || '') > (b.created_at || '') ? -1 : 0);
  // Newest mixes land with rentals; price and size sorts compare like with
  // like, so rentals (priced per month) come after the land in their own order.
  $: plotItems = filteredListings.map((l) => ({ key: `l${l.id}`, listing: l, rental: null }));
  $: rentalItems = activeFilter === 'all' ? rentalGroups.map((g) => ({ key: `b${g.building_id}`, listing: null, rental: g })) : [];
  $: mixed = sortBy === 'newest' ? interleave(plotItems, rentalItems) : [...plotItems, ...rentalItems];
  $: visible = mixed.slice(0, limit);
  $: resultCount = renting ? rentalGroups.length : view === 'map' ? filteredListings.length : mixed.length;
  $: sortedGroups = sortGroups(rentalGroups, sortBy);
  $: visibleGroups = sortedGroups.slice(0, limit);
  $: mapListings = filteredListings.filter((l) => l.center || l.boundary?.length);

  function sortRows(rows: any[], by: string) {
    const num = (v: any) => (v === null || v === undefined || v === '' ? null : Number(v));
    const cmp = (a: number | null, b: number | null, dir: number) => (a === null ? 1 : b === null ? -1 : (a - b) * dir);
    const out = [...rows];
    if (by === 'price_asc') out.sort((a, b) => cmp(num(a.asking_price), num(b.asking_price), 1));
    else if (by === 'price_desc') out.sort((a, b) => cmp(num(a.asking_price), num(b.asking_price), -1));
    else if (by === 'size_desc') out.sort((a, b) => cmp(num(a.area_m2), num(b.area_m2), -1));
    else if (by === 'size_asc') out.sort((a, b) => cmp(num(a.area_m2), num(b.area_m2), 1));
    else out.sort(newest);
    return out;
  }

  function sortGroups(groups: any[], by: string) {
    if (by === 'price_asc') return [...groups].sort((a, b) => a.rentMin - b.rentMin);
    if (by === 'price_desc') return [...groups].sort((a, b) => b.rentMin - a.rentMin);
    return groups;
  }

  /** Is the point inside the drawn shape? (ray casting) */
  function inside(pt: { lat: number; lng: number } | null, poly: number[][]) {
    if (!pt) return false;
    let hit = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const [yi, xi] = poly[i];
      const [yj, xj] = poly[j];
      if ((yi > pt.lat) !== (yj > pt.lat) && pt.lng < ((xj - xi) * (pt.lat - yi)) / (yj - yi) + xi) hit = !hit;
    }
    return hit;
  }

  function writeQuery() {
    const q = new URLSearchParams();
    if (searchQuery.trim()) q.set('query', searchQuery.trim());
    if (activeFilter !== 'all') q.set('listing_type', activeFilter);
    if (district) q.set('district', district);
    if (minPrice !== '' && minPrice !== null) q.set('min_price', String(minPrice));
    if (maxPrice !== '' && maxPrice !== null) q.set('max_price', String(maxPrice));
    if (minArea !== '' && minArea !== null) q.set('min_area_m2', String(minArea));
    if (maxArea !== '' && maxArea !== null) q.set('max_area_m2', String(maxArea));
    if (unitType) q.set('unit_type', unitType);
    if (minBeds) q.set('min_bedrooms', minBeds);
    if (sortBy !== 'newest') q.set('sort', sortBy);
    if (view === 'map') q.set('view', 'map');
    if (area) q.set('area', area.map(([a, b]) => `${a},${b}`).join(';'));
    const next = `${window.location.pathname}${q.toString() ? `?${q}` : ''}`;
    if (next !== `${window.location.pathname}${window.location.search}`) {
      try { replaceState(next, {}); } catch { history.replaceState(history.state, '', next); }
    }
  }

  // A building with several units (flats, offices, shops, warehouse bays)
  // shows once, with how many are left, instead of one card per unit.
  $: rentalGroups = groupByBuilding(filteredRentals);
  $: rentPlaces = new Set(rentals.map((r) => r.building_id)).size;
  function groupByBuilding(list: any[]) {
    const byId = new Map<number, any>();
    for (const r of list) {
      let g = byId.get(r.building_id);
      if (!g) {
        g = { building_id: r.building_id, building_label: r.building_label, structure_type: r.structure_type, location: r.location,
              government: r.government, cover_image: r.cover_image, total: r.building_units || 1, units: [], created_at: '' };
        byId.set(r.building_id, g);
      }
      g.units.push(r);
      if ((r.created_at || '') > g.created_at) g.created_at = r.created_at || '';
    }
    return [...byId.values()].map((g) => {
      const rents = g.units.map((u: any) => Number(u.monthly_rent));
      const beds = g.units.map((u: any) => u.bedrooms).filter((n: any) => n);
      const kinds = [...new Set(g.units.map((u: any) => u.unit_type))];
      return { ...g, kinds, rentMin: Math.min(...rents), rentMax: Math.max(...rents),
               bedsMin: beds.length ? Math.min(...beds) : null, bedsMax: beds.length ? Math.max(...beds) : null,
               single: g.total <= 1 && g.units.length === 1 };
    }).sort(newest);
  }
  $: narrowed = !!(searchQuery || unitType || minBeds || minPrice !== '' || maxPrice !== '' || minArea !== '' || maxArea !== '' || area);
  function interleave(a: any[], b: any[]) {
    const out = [];
    for (let i = 0; i < Math.max(a.length, b.length); i++) {
      if (i < a.length) out.push(a[i]);
      if (i < b.length) out.push(b[i]);
    }
    return out;
  }
  $: hasFilters = activeFilter !== 'all' || !!searchQuery || !!district || minPrice !== '' || maxPrice !== '' || !!unitType || !!minBeds || minArea !== '' || maxArea !== '' || !!area;

  function readQuery() {
    const q = new URLSearchParams(window.location.search);
    searchQuery = q.get('query') || '';
    district = q.get('district') || '';
    minPrice = q.get('min_price') || '';
    maxPrice = q.get('max_price') || '';
    const t = q.get('listing_type');
    activeFilter = t === 'sale' || t === 'lease' || t === 'rent' ? t : 'all';
    unitType = q.get('unit_type') || '';
    minBeds = q.get('min_bedrooms') || '';
    minArea = q.get('min_area_m2') || '';
    maxArea = q.get('max_area_m2') || '';
    const s = q.get('sort');
    sortBy = SORTS.some((o) => o.value === s) ? (s as string) : 'newest';
    view = q.get('view') === 'map' ? 'map' : 'list';
    const shape = (q.get('area') || '').split(';').map((p) => p.split(',').map(Number)).filter((p) => p.length === 2 && p.every((n) => Number.isFinite(n)));
    area = shape.length >= 3 ? shape : null;
  }

  function currentFilters() {
    return {
      query: searchQuery.trim(),
      listing_type: activeFilter,
      district,
      min_price: minPrice === '' ? null : Number(minPrice),
      max_price: maxPrice === '' ? null : Number(maxPrice),
      min_area_m2: minArea === '' ? null : Number(minArea),
      max_area_m2: maxArea === '' ? null : Number(maxArea)
    };
  }

  async function saveSearch() {
    if (!currentUser) {
      showToast('info', 'Log in to save searches and get alerts.');
      goto('/login');
      return;
    }
    savingSearch = true;
    try {
      const saved = await createSavedSearch(currentFilters(), { alert_in_app: true, alert_sms: saveSms });
      showToast('success', `Saved "${saved.name}". We'll alert you about new listings and price drops.`, 4000);
      showSaveBox = false;
    } catch (err: any) {
      showToast(err.status === 409 ? 'info' : 'error', err.message);
    } finally {
      savingSearch = false;
    }
  }

  function clearFilters() {
    searchQuery = '';
    district = '';
    minPrice = '';
    maxPrice = '';
    unitType = '';
    minBeds = '';
    minArea = '';
    maxArea = '';
    area = null;
    setFilter(renting ? 'rent' : 'all');
  }

  onMount(async () => {
    // Check if user is logged in for the Navbar
    try {
      const token = localStorage.getItem('token');
      if (token) {
        const res = await fetch('http://localhost:5000/api/user/me', {
          headers: { 'Authorization': `Bearer ${token}` }
        });
        if (res.ok) currentUser = await res.json();
      }
    } catch { /* silent */ }

    readQuery();
    ready = true;
    await Promise.all([loadData(), loadFavoriteIds()]);
  });

  async function loadData() {
    isLoading = true;
    error = null;
    try {
      [listings, rentals, waitlists] = await Promise.all([fetchListings(), searchRentals().catch(() => []), publicWaitlists().catch(() => [])]);
      applyFilters();
    } catch (err: any) {
      error = err.message;
    } finally {
      isLoading = false;
    }
  }

  function applyFilters() {
    const q = searchQuery.toLowerCase();
    limit = PAGE;
    filteredRentals = rentals.filter((r) => {
      if (area) return false; // rentals have no boundary to test against a drawn area
      if (unitType && r.unit_type !== unitType) return false;
      if (minBeds && (r.bedrooms || 0) < Number(minBeds)) return false;
      if (district && (r.district || '').toLowerCase() !== district.toLowerCase()) return false;
      if (minPrice !== '' && r.monthly_rent < Number(minPrice)) return false;
      if (maxPrice !== '' && r.monthly_rent > Number(maxPrice)) return false;
      if (q && ![r.label, r.building_label, r.location].some((v) => (v || '').toLowerCase().includes(q))) return false;
      return true;
    });
    filteredListings = listings.filter(l => {
      // Type filter ("lease" also covers rentals)
      if (activeFilter === 'sale' && l.listing_type !== 'sale') return false;
      if (activeFilter === 'lease' && !['lease', 'rent'].includes(l.listing_type)) return false;
      if (district && (l.location || '').toLowerCase() !== district.toLowerCase()) return false;
      const price = l.asking_price == null ? null : Number(l.asking_price);
      if (minPrice !== '' && (price === null || price < Number(minPrice))) return false;
      if (maxPrice !== '' && (price === null || price > Number(maxPrice))) return false;
      // Search filter
      if (searchQuery) {
        const q = searchQuery.toLowerCase();
        const matchesTitle = l.title?.toLowerCase().includes(q);
        const matchesLocation = l.location?.toLowerCase().includes(q);
        if (!matchesTitle && !matchesLocation) return false;
      }
      const size = l.area_m2 == null ? null : Number(l.area_m2);
      if (minArea !== '' && minArea !== null && (size === null || size < Number(minArea))) return false;
      if (maxArea !== '' && maxArea !== null && (size === null || size > Number(maxArea))) return false;
      if (area && !inside(l.center, area)) return false;
      return true;
    });
    filteredListings = sortRows(filteredListings, sortBy);
  }

  async function join(w: any) {
    if (!currentUser) {
      showToast('info', 'Log in to join a waiting list.');
      goto('/login');
      return;
    }
    joining = w.id;
    try {
      const entry = await joinWaitlist(w.id, { unit_type: joinType[w.id] || '' });
      showToast('success', entry.status === 'offered' ? 'A unit was free, and it is offered to you now. See My rentals.' : `You are number ${entry.position} in line for ${w.label}.`);
      waitlists = await publicWaitlists().catch(() => waitlists);
    } catch (err: any) {
      showToast(err.message.includes('already') ? 'info' : 'error', err.message);
    } finally {
      joining = 0;
    }
  }

  function setFilter(filter: 'all' | 'sale' | 'lease' | 'rent') {
    activeFilter = filter;
    applyFilters();
  }

  $: {
    // Re-apply filters when any filter changes
    if (searchQuery !== undefined && district !== undefined && minPrice !== undefined && maxPrice !== undefined && unitType !== undefined && minBeds !== undefined && minArea !== undefined && maxArea !== undefined && sortBy && area !== undefined) {
      applyFilters();
    }
  }
  $: if (ready) { searchQuery; activeFilter; district; minPrice; maxPrice; minArea; maxArea; unitType; minBeds; sortBy; view; area; writeQuery(); }
  $: if (renting && view === 'map') view = 'list';

  function formatPrice(val: any): string {
    if (!val) return 'Price on request';
    return `MK ${Number(val).toLocaleString()}`;
  }

  function formatDate(ds: string): string {
    if (!ds) return '—';
    return new Date(ds).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' });
  }

  function coverImage(listing: any): string | null {
    if (listing.images && listing.images.length > 0) {
      return listingImageUrl(listing.images[0].image_path);
    }
    return null;
  }

</script>

<svelte:head>
  <title>Marketplace — Land, Homes &amp; Rentals | LandLock</title>
</svelte:head>

{#snippet rentalCard(r)}
<a class="listing-card" href={`/rentals/${r.id}`}>
  {#if r.unit_photo || r.cover_image}
    <div class="listing-cover"><img src={listingImageUrl(r.unit_photo || r.cover_image)} alt={r.building_label} /></div>
  {:else}
    <div class="listing-cover no-photo">
      {#if r.government}<Landmark size={40} />{:else}<Building2 size={40} />{/if}
      <span>{typeLabel(r.unit_type)}</span>
    </div>
  {/if}
  <div class="listing-body">
    <div class="listing-top">
      <span class="listing-type-badge rent">🔑 To Rent · {typeLabel(r.unit_type)}</span>
    </div>
    <h3 class="listing-title">{r.label} · {r.building_label}</h3>
    {#if r.location}
      <div class="listing-meta"><MapPin size={14} /><span>{r.location}</span></div>
    {/if}
    {#if r.bedrooms || r.size_sqm}
      <div class="listing-meta">
        {#if r.bedrooms}<BedDouble size={14} /><span>{r.bedrooms} bed{r.bathrooms ? ` · ${r.bathrooms} bath` : ''}</span>{/if}
        {#if r.size_sqm}<span>{r.bedrooms ? ' · ' : ''}{r.size_sqm} m²</span>{/if}
      </div>
    {/if}
    <div class="listing-price">{money(r.monthly_rent)} <span class="lease-duration">/ month</span></div>
  </div>
</a>
{/snippet}

{#snippet buildingCard(g)}
{#if g.single}
  {@render rentalCard(g.units[0])}
{:else}
<a class="listing-card" href={`/rentals/building/${g.building_id}`}>
  {#if g.cover_image}
    <div class="listing-cover"><img src={listingImageUrl(g.cover_image)} alt={g.building_label} /><span class="left-pill">{g.units.length} of {g.total} left</span></div>
  {:else}
    <div class="listing-cover no-photo">{#if g.government}<Landmark size={40} />{:else}<Building2 size={40} />{/if}</div>
  {/if}
  <div class="listing-body">
    <div class="listing-top">
      <span class="listing-type-badge rent">🔑 To Rent · {buildingTypeLabel(g.structure_type)}</span>
    </div>
    <h3 class="listing-title">{g.building_label}</h3>
    {#if g.location}
      <div class="listing-meta"><MapPin size={14} /><span>{g.location}</span></div>
    {/if}
    <div class="listing-meta left-line">
      <Building2 size={14} />
      <span><strong>{g.units.length}</strong> {narrowed ? `${unitWord(g.kinds, g.units.length)} match` : `of ${g.total} ${unitWord(g.kinds, g.total)} left`}{#if g.bedsMin}{' · '}{g.bedsMin === g.bedsMax ? g.bedsMin : `${g.bedsMin}–${g.bedsMax}`} bed{/if}</span>
    </div>
    {#if g.kinds.length > 1}
      <div class="kind-tags">{#each g.kinds as k}<span>{typeLabel(k)}</span>{/each}</div>
    {/if}
    <div class="listing-price">{#if g.rentMin !== g.rentMax}<span class="from">from</span> {/if}{money(g.rentMin)} <span class="lease-duration">/ month</span></div>
  </div>
</a>
{/if}
{/snippet}

{#snippet plotCard(listing)}
<div class="card-wrap">
<a class="listing-card" href={`/plots/${listing.plot_id}`}>
  {#if coverImage(listing)}
    <div class="listing-cover">
      <img src={coverImage(listing)} alt={listing.title} />
      <div class="photo-count">
        <svg width="12" height="12" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M4 3a2 2 0 00-2 2v10a2 2 0 002 2h12a2 2 0 002-2V5a2 2 0 00-2-2H4zm12 12H4l4-8 3 6 2-4 3 6z" clip-rule="evenodd"/></svg>
        {listing.images.length}
      </div>
    </div>
  {:else}
    <div class="listing-cover no-photo">
      <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/></svg>
      <span>No photos</span>
    </div>
  {/if}

  <div class="listing-body">
    <div class="listing-top">
      <span class="listing-type-badge {listing.listing_type}">
        {listing.listing_type === 'sale' ? '🏷️ For Sale' : '🔑 For Lease'}
      </span>
      {#if listing.under_offer}<span class="listing-type-badge under-offer">Under offer</span>{/if}
    </div>

    <h3 class="listing-title">{listing.title}</h3>

    {#if listing.location}
      <div class="listing-meta">
        <MapPin size={14} />
        <span>{listing.location}</span>
      </div>
    {/if}

    <div class="listing-price">
      {formatPrice(listing.asking_price)}
      {#if listing.listing_type === 'lease'}
        <span class="lease-duration">/ month</span>
      {/if}
    </div>

    <div class="listing-footer">
      <span class="listing-date">Listed {formatDate(listing.created_at)}</span>
      {#if listing.org}<span class="listing-org" title={listing.org.name}>{listing.org.name}</span>{/if}
    </div>
  </div>
</a>
<div class="card-fav"><FavoriteButton listingId={listing.id} /></div>
</div>
{/snippet}

<Navbar userType={currentUser ? "citizen" : "citizen"} activeLink="/marketplace" userName={currentUser?.full_name || ''} showNotification={!!currentUser} />

<div class="marketplace-page">
  <div class="header-section">
    <div class="container">
      <h1>Marketplace</h1>
      <p class="subtitle">Land, houses, flats, rooms, shops and offices to buy or rent across Malawi. Every listing is checked against the land register.</p>

      <div class="filters-wrap">
        <div class="search-box">
          <Search size={18} class="search-icon" />
          <input
            type="text"
            placeholder="Search by place, building or title..."
            bind:value={searchQuery}
          />
        </div>
        <div class="type-filters">
          <button class="filter-btn {activeFilter === 'all' ? 'active' : ''}" on:click={() => setFilter('all')}>All</button>
          <button class="filter-btn {activeFilter === 'sale' ? 'active' : ''}" on:click={() => setFilter('sale')}>Buy</button>
          <button class="filter-btn {activeFilter === 'rent' ? 'active' : ''}" on:click={() => setFilter('rent')}>Rent{#if rentPlaces}<span class="count">{rentPlaces}</span>{/if}</button>
          <button class="filter-btn {activeFilter === 'lease' ? 'active' : ''}" on:click={() => setFilter('lease')}>Lease land</button>
        </div>
      </div>

      <div class="more-filters">
        <select bind:value={district} aria-label="District">
          <option value="">All districts</option>
          {#each districts as d (d)}<option value={d}>{d}</option>{/each}
        </select>
        {#if renting}
          <select bind:value={unitType} aria-label="Kind of unit">
            <option value="">Any kind of unit</option>
            {#each UNIT_TYPES as t (t.value)}<option value={t.value}>{t.label}</option>{/each}
          </select>
          <select bind:value={minBeds} aria-label="Bedrooms">
            <option value="">Any bedrooms</option>
            {#each [1, 2, 3, 4] as n}<option value={String(n)}>{n}+ bedrooms</option>{/each}
          </select>
        {/if}
        <input type="number" min="0" step="1000" placeholder={renting ? 'Min rent / month' : 'Min price (MK)'} bind:value={minPrice} aria-label="Minimum price" />
        <input type="number" min="0" step="1000" placeholder={renting ? 'Max rent / month' : 'Max price (MK)'} bind:value={maxPrice} aria-label="Maximum price" />
        {#if !renting}
          <input class="size" type="number" min="0" step="100" placeholder="Min m²" bind:value={minArea} aria-label="Minimum size in square metres" />
          <input class="size" type="number" min="0" step="100" placeholder="Max m²" bind:value={maxArea} aria-label="Maximum size in square metres" />
        {/if}
        <select bind:value={sortBy} aria-label="Sort by">
          {#each SORTS.filter((o) => !renting || !o.value.startsWith('size')) as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
        </select>
        {#if !renting}
          <div class="view-toggle" role="tablist" aria-label="Show results as">
            <button role="tab" aria-selected={view === 'list'} class:on={view === 'list'} on:click={() => (view = 'list')}><List size={15} /> List</button>
            <button role="tab" aria-selected={view === 'map'} class:on={view === 'map'} on:click={() => (view = 'map')}><MapIcon size={15} /> Map</button>
          </div>
        <button class="save-search-btn" on:click={() => (showSaveBox = !showSaveBox)}>
          <BellPlus size={16} /> Save search
        </button>
        {/if}
      </div>
      {#if showSaveBox && !renting}
        <div class="save-box">
          <span>Get alerts for new listings and price drops matching these filters.</span>
          <label><input type="checkbox" bind:checked={saveSms} /> Also by SMS</label>
          <button class="btn-primary small" disabled={savingSearch} on:click={saveSearch}>{savingSearch ? 'Saving…' : 'Save & alert me'}</button>
          {#if currentUser}<a href="/saved#searches">Your saved searches</a>{/if}
        </div>
      {/if}
    </div>
  </div>

  <main class="container content">
    {#if !isLoading && !error}
      <div class="result-bar">
        <span><strong>{resultCount}</strong> {resultCount === 1 ? 'result' : 'results'}{#if view === 'map' && !renting}{' on the map'}{/if}{#if sortBy !== 'newest'}{' · '}{SORTS.find((o) => o.value === sortBy)?.label}{/if}</span>
        {#if area}<button class="chip-x" on:click={() => (area = null)}>Drawn area <X size={13} /></button>{/if}
        {#if minArea !== '' || maxArea !== ''}<button class="chip-x" on:click={() => { minArea = ''; maxArea = ''; }}>Size {minArea || 0}–{maxArea || 'any'} m² <X size={13} /></button>{/if}
        {#if district}<button class="chip-x" on:click={() => (district = '')}>{district} <X size={13} /></button>{/if}
        {#if minPrice !== '' || maxPrice !== ''}<button class="chip-x" on:click={() => { minPrice = ''; maxPrice = ''; }}>Price <X size={13} /></button>{/if}
      </div>
    {/if}
    {#if isLoading}
      <div class="listings-grid" aria-busy="true" aria-label="Loading listings">
        {#each Array(6) as _}
          <div class="listing-card skeleton-card">
            <Skeleton height="200px" radius="0" />
            <div class="listing-body">
              <Skeleton width="80px" height="1.25rem" radius="999px" />
              <Skeleton width="75%" height="1.1rem" style="margin-top: 0.9rem;" />
              <Skeleton width="45%" height="0.9rem" style="margin-top: 0.6rem;" />
              <Skeleton width="55%" height="1.5rem" style="margin-top: 1.2rem;" />
            </div>
          </div>
        {/each}
      </div>
    {:else if error}
      <div class="error-state">
        <p>{error}</p>
        <button class="btn-primary" on:click={loadData}>Retry</button>
      </div>
    {:else if renting}
      {#if filteredRentals.length === 0}
        <div class="empty-state">
          <div class="empty-icon"><Building2 size={32} /></div>
          <h3>No units to rent found</h3>
          <p>{rentals.length ? 'Nothing matches these filters.' : 'No flats, rooms or shops are up for rent yet.'}</p>
          {#if hasFilters && rentals.length}<button class="btn-secondary" on:click={clearFilters}>Clear Filters</button>{/if}
        </div>
      {:else}
        <div class="listings-grid">
          {#each visibleGroups as g (g.building_id)}
            {@render buildingCard(g)}
          {/each}
        </div>
        {#if sortedGroups.length > limit}
          <div class="more"><button class="btn-secondary" on:click={() => (limit += PAGE)}>Show {Math.min(PAGE, sortedGroups.length - limit)} more of {sortedGroups.length - limit} left</button></div>
        {/if}
      {/if}
      {#if waitlists.length}
        <section class="waitlists">
          <h2><ListOrdered size={20} /> Waiting lists</h2>
          <p>Busy markets and buildings keep a line. When a unit frees up, the first person in line gets 48 hours to take it.</p>
          <div class="wl-grid">
            {#each waitlists as w (w.id)}
              <div class="wl">
                <strong>{w.label}</strong>
                <span class="wl-meta"><MapPin size={13} /> {w.location}</span>
                <span class="wl-meta">{w.units} units · {w.vacant} free now · {w.waiting} waiting</span>
                <div class="wl-join">
                  <select bind:value={joinType[w.id]} aria-label="Kind of unit for {w.label}">
                    <option value="">Any unit</option>
                    {#each w.unit_types as t}<option value={t}>{typeLabel(t)}</option>{/each}
                  </select>
                  <button class="btn-primary small" disabled={joining === w.id} on:click={() => join(w)}>{joining === w.id ? 'Joining…' : 'Join the line'}</button>
                </div>
              </div>
            {/each}
          </div>
        </section>
      {/if}
    {:else if view === 'map'}
      <div class="map-split">
        <div class="map-col">
          <MarketMap listings={mapListings} {area} {hoverId} onarea={(a) => (area = a)} onhover={(id) => (hoverId = id)} />
        </div>
        <div class="map-list">
          {#if filteredListings.length === 0}
            <div class="empty-state small">
              <h3>No plots here</h3>
              <p>{area ? 'Nothing listed inside the area you drew.' : 'Nothing matches these filters.'}</p>
              {#if area}<button class="btn-secondary" on:click={() => (area = null)}>Clear the area</button>{/if}
              {#if hasFilters}<button class="btn-secondary" on:click={() => (showSaveBox = true)}>Alert me when one is listed</button>{/if}
            </div>
          {:else}
            {#each filteredListings as l (l.id)}
              <a class="mini" class:hot={hoverId === l.id} href={`/plots/${l.plot_id}`} on:mouseenter={() => (hoverId = l.id)} on:mouseleave={() => (hoverId = null)}>
                {#if coverImage(l)}<img src={coverImage(l)} alt="" />{:else}<span class="ph"><MapPin size={18} /></span>{/if}
                <span class="mini-body">
                  <strong>{formatPrice(l.asking_price)}{l.listing_type === 'lease' ? ' / month' : ''}</strong>
                  <span>{l.title}</span>
                  <small>{l.location}{l.area_m2 ? ` · ${Math.round(l.area_m2).toLocaleString()} m²` : ''}{l.under_offer ? ' · Under offer' : ''}</small>
                </span>
              </a>
            {/each}
          {/if}
        </div>
      </div>
    {:else if mixed.length === 0}
      <div class="empty-state">
        <div class="empty-icon">
          <Filter size={32} />
        </div>
        <h3>No listings match</h3>
        <p>{listings.length ? 'Try loosening one of these:' : 'Nothing is listed yet.'}</p>
        {#if hasFilters}
          <div class="suggest">
            {#if minPrice !== '' || maxPrice !== ''}<button class="btn-secondary" on:click={() => { minPrice = ''; maxPrice = ''; }}>Any price</button>{/if}
            {#if minArea !== '' || maxArea !== ''}<button class="btn-secondary" on:click={() => { minArea = ''; maxArea = ''; }}>Any size</button>{/if}
            {#if district}<button class="btn-secondary" on:click={() => (district = '')}>All districts</button>{/if}
            {#if searchQuery}<button class="btn-secondary" on:click={() => (searchQuery = '')}>Remove “{searchQuery}”</button>{/if}
            {#if area}<button class="btn-secondary" on:click={() => (area = null)}>Clear the drawn area</button>{/if}
            <button class="btn-secondary" on:click={clearFilters}>Clear everything</button>
          </div>
          <button class="btn-primary small" on:click={() => (showSaveBox = true)}>Alert me when one is listed</button>
        {/if}
      </div>
    {:else}
      <div class="listings-grid">
        {#each visible as item (item.key)}
          {#if item.rental}{@render buildingCard(item.rental)}{:else}{@render plotCard(item.listing)}{/if}
        {/each}
      </div>
      {#if mixed.length > limit}
        <div class="more"><button class="btn-secondary" on:click={() => (limit += PAGE)}>Show {Math.min(PAGE, mixed.length - limit)} more of {mixed.length - limit} left</button></div>
      {/if}
    {/if}
  </main>
</div>

<style>
  .more-filters input.size { width: 120px; }
  .more-filters input { max-width: 150px; }
  .view-toggle { display: inline-flex; background: var(--surface-sunken); border-radius: 999px; padding: 3px; }
  .view-toggle button { display: inline-flex; align-items: center; gap: 5px; border: none; background: transparent; color: var(--text-muted); font: inherit; font-size: 0.875rem; font-weight: 600; padding: 0.4rem 0.8rem; border-radius: 999px; cursor: pointer; }
  .view-toggle button.on { background: var(--surface-card); color: var(--text-heading); box-shadow: var(--shadow-card); }
  .result-bar { display: flex; align-items: center; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 1rem; color: var(--text-muted); font-size: 0.9rem; }
  .result-bar strong { color: var(--text-heading); }
  .chip-x { display: inline-flex; align-items: center; gap: 4px; border: none; background: var(--surface-sunken); color: var(--text-heading); border-radius: 999px; padding: 0.25rem 0.65rem; font: inherit; font-size: 0.8rem; font-weight: 600; cursor: pointer; }
  .chip-x:hover { background: var(--surface-hover); }
  .more { display: flex; justify-content: center; margin-top: 2rem; }
  .suggest { display: flex; flex-wrap: wrap; justify-content: center; gap: 0.5rem; margin: 0.5rem 0 1rem; }
  .map-split { display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 1rem; height: min(72vh, 720px); }
  .map-col { min-width: 0; height: 100%; }
  .map-list { overflow-y: auto; display: flex; flex-direction: column; gap: 0.6rem; padding: 2px; }
  .mini { display: flex; gap: 0.75rem; padding: 0.6rem; border-radius: 16px; background: var(--surface-card); box-shadow: var(--shadow-card); text-decoration: none; color: var(--text-body); border: 2px solid transparent; }
  .mini.hot, .mini:hover { border-color: var(--color-primary); }
  .mini img, .mini .ph { width: 84px; height: 72px; border-radius: 12px; object-fit: cover; flex-shrink: 0; background: var(--surface-sunken); display: flex; align-items: center; justify-content: center; color: var(--text-muted); }
  .mini-body { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .mini-body strong { color: var(--color-primary); font-size: 1rem; }
  .mini-body span { font-weight: 600; color: var(--text-heading); font-size: 0.9rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .mini-body small { color: var(--text-muted); font-size: 0.78rem; }
  .empty-state.small { padding: 1.5rem 1rem; }
  @media (max-width: 860px) {
    .map-split { grid-template-columns: 1fr; height: auto; }
    .map-col { height: 60vh; }
    .map-list { overflow: visible; }
  }
  .left-pill { position: absolute; left: 10px; bottom: 10px; background: rgba(0, 0, 0, 0.65); color: #fff; font-size: 0.75rem; font-weight: 700; padding: 0.25rem 0.6rem; border-radius: 999px; }
  .left-line strong { color: var(--color-primary); }
  .kind-tags { display: flex; flex-wrap: wrap; gap: 0.3rem; margin-top: 0.4rem; }
  .kind-tags span { font-size: 0.72rem; font-weight: 600; padding: 0.15rem 0.55rem; border-radius: 999px; background: var(--surface-sunken); color: var(--text-heading); }
  .listing-price .from { font-size: 0.8rem; font-weight: 600; color: var(--text-muted); }
  .more-filters { display: flex; flex-wrap: wrap; gap: 0.625rem; margin-top: 0.875rem; align-items: center; }
  .more-filters select, .more-filters input { border: 1px solid var(--border); border-radius: 10px; padding: 0.55rem 0.75rem; font: inherit; font-size: 0.9375rem; background: var(--surface-card); color: var(--text-heading); min-width: 0; }
  .more-filters input { width: 160px; }
  .save-search-btn { display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--color-primary); color: var(--color-primary); background: var(--surface-card); border-radius: var(--radius-pill); padding: 0.55rem 0.875rem; font: inherit; font-weight: 600; cursor: pointer; margin-left: auto; }
  .save-search-btn:hover { background: var(--color-success-soft); }
  .save-box { display: flex; flex-wrap: wrap; gap: 0.75rem; align-items: center; margin-top: 0.75rem; padding: 0.75rem 1rem; background: var(--color-success-soft); border: 1px solid var(--color-success-border); border-radius: 12px; font-size: 0.9375rem; color: var(--color-success-text); }
  .save-box label { display: inline-flex; gap: 6px; align-items: center; }
  .save-box a { color: var(--color-primary); font-weight: 600; }
  .btn-primary.small { padding: 0.45rem 0.875rem; font-size: 0.875rem; }
  .waitlists { margin-top: 2.5rem; }
  .waitlists h2 { display: flex; align-items: center; gap: 0.5rem; font-size: 1.25rem; color: var(--text-heading); }
  .waitlists > p { margin: 0.3rem 0 1rem; color: var(--text-muted); }
  .wl-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr)); gap: 1rem; }
  .wl { display: flex; flex-direction: column; gap: 4px; padding: 1.1rem; border-radius: var(--radius-card); background: var(--surface-card); box-shadow: var(--shadow-card); }
  .wl strong { color: var(--text-heading); font-size: 1.05rem; }
  .wl-meta { display: flex; align-items: center; gap: 4px; font-size: 0.85rem; color: var(--text-muted); }
  .wl-join { display: flex; gap: 0.5rem; margin-top: 0.6rem; }
  .wl-join select { flex: 1; min-width: 0; border: 1px solid var(--border); border-radius: 999px; padding: 0.45rem 0.75rem; background: var(--surface-card); color: var(--text-heading); font: inherit; font-size: 0.875rem; }
  .filter-btn .count { margin-left: 6px; padding: 0 7px; border-radius: 999px; background: var(--color-success-soft); color: var(--color-success-text); font-size: 0.75rem; }
  .filter-btn.active .count { background: rgba(255, 255, 255, 0.25); color: inherit; }
  @media (max-width: 640px) {
    .more-filters input, .more-filters select { flex: 1 1 140px; width: auto; }
    .save-search-btn { margin-left: 0; flex: 1 1 100%; justify-content: center; }
  }

  :global(*) { box-sizing: border-box; margin: 0; padding: 0; }
  :global(body) {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    background: var(--surface-canvas);
    color: var(--text-heading);
  }

  .marketplace-page {
    min-height: 100vh;
    padding-bottom: 4rem;
  }

  .container {
    max-width: 1200px;
    margin: 0 auto;
    padding: 0 2rem;
  }

  /* ── Header Section ── */
  .header-section {
    background: transparent;
    padding: 3rem 0;
    margin-bottom: 2rem;
  }

  .header-section h1 {
    font-size: 2.5rem;
    font-weight: 800;
    color: var(--text-heading);
    margin-bottom: 0.5rem;
    letter-spacing: -0.5px;
  }

  .header-section .subtitle {
    color: var(--text-tertiary);
    font-size: 1.125rem;
    margin-bottom: 2rem;
    max-width: 600px;
  }

  .filters-wrap {
    display: flex;
    gap: 1rem;
    flex-wrap: wrap;
    align-items: center;
  }

  .search-box {
    position: relative;
    flex: 1;
    min-width: 300px;
  }

  .search-box input {
    width: 100%;
    padding: 0.875rem 1rem 0.875rem 2.5rem;
    border: 1px solid var(--border);
    border-radius: 12px;
    font-size: 0.9375rem;
    outline: none;
    transition: all 0.2s;
    background: var(--surface-subtle);
  }
  .search-box input:focus {
    background: var(--surface-card);
    border-color: var(--color-primary);
    box-shadow: 0 0 0 3px rgba(0,122,61,0.1);
  }

  .search-box :global(.search-icon) {
    position: absolute;
    left: 1rem;
    top: 50%;
    transform: translateY(-50%);
    color: var(--text-subtle);
  }

  .type-filters {
    display: flex;
    background: var(--surface-sunken);
    padding: 0.375rem;
    border-radius: 12px;
  }

  .filter-btn {
    padding: 0.625rem 1.25rem;
    border: none;
    background: transparent;
    border-radius: 8px;
    font-weight: 600;
    font-size: 0.875rem;
    color: var(--text-tertiary);
    cursor: pointer;
    transition: all 0.2s;
  }
  .filter-btn.active {
    background: var(--surface-card);
    color: var(--text-heading);
    box-shadow: 0 1px 3px rgba(0,0,0,0.1);
  }

  /* ── Listings Grid ── */
  .listings-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
    gap: 2rem;
  }

  .listing-card {
    background: var(--surface-card);
    border-radius: var(--radius-card);
    border: none;
    overflow: hidden;
    transition: all 0.25s;
    display: flex;
    flex-direction: column;
    text-align: left;
    cursor: pointer;
    padding: 0;
    box-shadow: var(--shadow-card);
  }

  .card-wrap { position: relative; }
  .card-fav { position: absolute; top: 12px; right: 12px; z-index: 2; }
  .listing-card { text-decoration: none; color: inherit; height: 100%; }

  .listing-card:hover {
    border-color: #007A3D40;
    box-shadow: 0 12px 40px rgba(0,122,61,0.08);
    transform: translateY(-4px);
  }

  .listing-cover {
    position: relative;
    height: 200px;
    background: var(--surface-sunken);
    overflow: hidden;
  }
  .listing-cover img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    transition: transform 0.3s;
  }
  .listing-card:hover .listing-cover img { transform: scale(1.05); }

  .listing-cover.no-photo {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 0.5rem;
    color: var(--text-subtle);
    font-size: 0.875rem;
  }

  .photo-count {
    position: absolute;
    bottom: 12px;
    right: 12px;
    background: rgba(0,0,0,0.6);
    color: var(--text-on-primary);
    border-radius: 20px;
    padding: 4px 10px;
    font-size: 0.8125rem;
    font-weight: 500;
    display: flex;
    align-items: center;
    gap: 6px;
    backdrop-filter: blur(4px);
  }

  .listing-body {
    padding: 1.5rem;
    display: flex;
    flex-direction: column;
    flex: 1;
  }

  .listing-top {
    margin-bottom: 0.75rem;
  }

  .listing-type-badge {
    display: inline-block;
    font-size: 0.75rem;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 20px;
    background: var(--color-success-soft);
    color: var(--color-success-text);
  }
  .listing-type-badge.under-offer {
    margin-left: 4px;
    background: var(--color-amber-soft);
    color: var(--color-amber-text);
  }
  .listing-type-badge.lease,
  .listing-type-badge.rent {
    background: var(--color-blue-soft);
    color: var(--color-blue-text);
  }

  .listing-title {
    font-size: 1.125rem;
    font-weight: 700;
    color: var(--text-heading);
    margin-bottom: 0.75rem;
    line-height: 1.4;
  }

  .listing-meta {
    display: flex;
    align-items: center;
    gap: 6px;
    color: var(--text-tertiary);
    font-size: 0.875rem;
    margin-bottom: 4px;
  }

  .listing-price {
    font-size: 1.5rem;
    font-weight: 800;
    color: var(--color-primary);
    margin-top: 1rem;
    display: flex;
    align-items: baseline;
    gap: 4px;
  }
  .lease-duration {
    font-size: 0.875rem;
    color: var(--text-tertiary);
    font-weight: 500;
  }

  .listing-footer {
    margin-top: auto;
    padding-top: 1rem;
    border-top: 1px solid var(--border-subtle);
    margin-top: 1.25rem;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
  }

  .listing-date {
    font-size: 0.8125rem;
    color: var(--text-subtle);
  }

  /* ── Utilities ── */
  .spinner {
    width: 24px; height: 24px;
    border: 3px solid var(--border); border-top-color: var(--color-primary);
    border-radius: 50%;
    animation: spin 1s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }

  .loading-state, .error-state, .empty-state {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 6rem 2rem;
    text-align: center;
    color: var(--text-tertiary);
  }

  .btn-primary {
    background: var(--color-primary); color: var(--text-on-primary);
    border: none; border-radius: var(--radius-pill);
    padding: 0.5rem 1rem; font-weight: 600; cursor: pointer;
  }
  .btn-secondary {
    background: var(--surface-card); color: var(--text-heading);
    border: 1px solid var(--border); border-radius: var(--radius-pill);
    padding: 0.5rem 1rem; font-weight: 600; cursor: pointer;
  }

  @media (max-width: 600px) {
    .container { padding: 0 1rem; }
    .header-section h1 { font-size: 2rem; }
    .filters-wrap { flex-direction: column; align-items: stretch; }
    .type-filters { display: flex; }
    .filter-btn { flex: 1; text-align: center; white-space: nowrap; padding-left: 0.35rem; padding-right: 0.35rem; font-size: 0.85rem; }
    .filter-btn .count { margin-left: 3px; padding: 0 5px; }
  }
  .listing-org { font-size: 0.75rem; font-weight: 700; color: var(--color-primary); max-width: 55%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
