<script>
  // Saved plots (FR-3.3): every favorited listing, with sales, withdrawals
  // and price changes since the user last looked highlighted.
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { Heart, MapPin, AlertCircle, TrendingDown, TrendingUp, BellRing, Trash2, Search } from 'lucide-svelte';
  import { showToast } from '$lib/notify';
  import { fetchSavedSearches, updateSavedSearch, deleteSavedSearch, filtersToQuery } from '$lib/leads.js';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import FavoriteButton from '$lib/components/FavoriteButton.svelte';
  import {
    fetchFavorites, markFavoritesSeen, loadFavoriteIds, favoriteIds, mediaUrl,
    formatPrice, formatArea, formatDate, isSignedIn
  } from '$lib/marketplace.js';

  let items = $state([]);
  let loading = $state(true);
  let error = $state(null);
  let currentUser = $state(null);
  let searches = $state([]);

  // Hide cards as soon as the user un-hearts them here.
  let visible = $derived(items.filter((card) => $favoriteIds.has(card.listing_id)));
  let changedCount = $derived(visible.filter((card) => card.changes.length).length);

  onMount(async () => {
    if (!isSignedIn()) {
      goto('/login');
      return;
    }
    try {
      const res = await fetch('http://localhost:5000/api/user/me', {
        headers: { Authorization: `Bearer ${localStorage.getItem('token')}` }
      });
      if (res.ok) currentUser = await res.json();
    } catch { /* ignore */ }
    await load();
  });

  async function load() {
    loading = true;
    error = null;
    try {
      [items, searches] = await Promise.all([fetchFavorites(), fetchSavedSearches().catch(() => [])]);
      await loadFavoriteIds(true);
    } catch (err) {
      error = err.message;
    } finally {
      loading = false;
    }
  }

  async function toggleAlert(search, key) {
    try {
      const updated = await updateSavedSearch(search.id, { [key]: !search[key] });
      searches = searches.map((s) => (s.id === search.id ? updated : s));
    } catch (err) {
      showToast('error', err.message);
    }
  }

  async function removeSearch(search) {
    try {
      await deleteSavedSearch(search.id);
      searches = searches.filter((s) => s.id !== search.id);
      showToast('success', 'Saved search deleted.', 2500);
    } catch (err) {
      showToast('error', err.message);
    }
  }

  async function dismissChanges() {
    await markFavoritesSeen();
    items = items.map((card) => ({ ...card, changes: [] }));
  }

  function statusText(to) {
    return {
      sold: 'Sold',
      cancelled: 'Withdrawn by the seller',
      unavailable: 'No longer verified',
      active: 'Back on the market'
    }[to] ?? to;
  }
</script>

<svelte:head>
  <title>Saved plots · LandLock</title>
</svelte:head>

<Navbar userType="citizen" activeLink="/saved" userName={currentUser?.full_name || ''} showNotification={!!currentUser} />

<div class="saved-page">
  <div class="container">
    <header>
      <h1>Saved</h1>
      <p class="sub">Your saved searches, and plots you've hearted. We highlight anything that changed since you last looked.</p>
    </header>

    {#if !loading && !error}
      <section class="searches" id="searches">
        <div class="searches-head">
          <h2><BellRing size={18} /> Saved searches</h2>
          <a class="btn small" href="/marketplace"><Search size={14} /> New search</a>
        </div>
        {#if searches.length === 0}
          <p class="muted">Save a search on the marketplace to be alerted about new listings and price drops.</p>
        {:else}
          <ul class="search-list">
            {#each searches as s (s.id)}
              <li>
                <div class="s-main">
                  <a class="s-name" href={`/marketplace?${filtersToQuery(s.filters)}`}>{s.name}</a>
                  <span class="muted">{s.description !== s.name ? `${s.description} · ` : ''}{s.match_count} {s.match_count === 1 ? 'match' : 'matches'} now</span>
                </div>
                <div class="s-actions">
                  <label><input type="checkbox" checked={s.alert_in_app} onchange={() => toggleAlert(s, 'alert_in_app')} /> In-app</label>
                  <label><input type="checkbox" checked={s.alert_sms} onchange={() => toggleAlert(s, 'alert_sms')} /> SMS</label>
                  <button class="icon" title="Delete saved search" aria-label="Delete saved search" onclick={() => removeSearch(s)}><Trash2 size={16} /></button>
                </div>
              </li>
            {/each}
          </ul>
        {/if}
      </section>
    {/if}

    {#if loading}
      <div class="grid" aria-busy="true" aria-label="Loading saved plots">
        {#each Array(4) as _}
          <div class="card">
            <Skeleton height="160px" radius="0" />
            <div class="body">
              <Skeleton width="50%" height="1.1rem" />
              <Skeleton width="80%" height="0.95rem" style="margin-top: 0.4rem;" />
              <Skeleton width="60%" height="0.8rem" style="margin-top: 0.4rem;" />
            </div>
          </div>
        {/each}
      </div>
    {:else if error}
      <div class="state">
        <AlertCircle size={28} />
        <p>{error}</p>
        <button class="btn" onclick={load}>Try again</button>
      </div>
    {:else if visible.length === 0}
      <div class="state">
        <Heart size={32} />
        <h2>No saved plots yet</h2>
        <p>Tap the heart on any listing to keep it here.</p>
        <a class="btn primary" href="/marketplace">Browse the marketplace</a>
      </div>
    {:else}
      {#if changedCount}
        <div class="banner">
          <span><strong>{changedCount}</strong> saved {changedCount === 1 ? 'plot has' : 'plots have'} changed.</span>
          <button class="btn small" onclick={dismissChanges}>Mark as seen</button>
        </div>
      {/if}

      <div class="grid">
        {#each visible as card (card.listing_id)}
          <article class="card" class:changed={card.changes.length} class:gone={!card.available}>
            <a class="cover" href={`/plots/${card.plot_id}`}>
              {#if card.cover_image}
                <img src={mediaUrl(card.cover_image)} alt="" loading="lazy" />
              {:else}
                <MapPin size={28} />
              {/if}
              {#if !card.available}
                <span class="ribbon">{statusText(card.listing_status === 'active' ? 'unavailable' : card.listing_status)}</span>
              {/if}
            </a>
            <div class="fav"><FavoriteButton listingId={card.listing_id} size={18} /></div>
            <a class="body" href={`/plots/${card.plot_id}`}>
              <strong class="price">{formatPrice(card.asking_price)}</strong>
              <span class="title">{card.title}</span>
              <span class="muted">{[card.location, formatArea(card.area_m2)].filter(Boolean).join(' · ')}</span>

              {#each card.changes as change, i (i)}
                {#if change.type === 'price'}
                  <span class="change" class:down={change.to < change.from}>
                    {#if change.to < change.from}<TrendingDown size={14} />{:else}<TrendingUp size={14} />{/if}
                    Price {change.to < change.from ? 'dropped' : 'rose'} from {formatPrice(change.from)}
                  </span>
                {:else}
                  <span class="change status">{statusText(change.to)}</span>
                {/if}
              {/each}

              {#if card.relisted_listing_id}
                <span class="change relisted">Back on the market under a new listing</span>
              {/if}
              <span class="saved-on">Saved {formatDate(card.favorited_at)}</span>
            </a>
          </article>
        {/each}
      </div>
    {/if}
  </div>
</div>

<style>
  .saved-page { min-height: 100vh; background: var(--surface-canvas); padding: 2rem 0 4rem; color: var(--text-heading); font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }
  .saved-page :global(*) { box-sizing: border-box; }
  .container { max-width: 1200px; margin: 0 auto; padding: 0 1.5rem; }
  header h1 { font-size: 2rem; font-weight: 800; }
  .sub { color: var(--text-tertiary); margin: 0.25rem 0 1.5rem; }
  .muted { color: var(--text-tertiary); font-size: 0.875rem; }
  .btn { display: inline-flex; align-items: center; gap: 6px; padding: 0.625rem 1rem; border-radius: var(--radius-pill); border: 1px solid var(--border); background: var(--surface-card); color: var(--text-heading); font-weight: 600; cursor: pointer; text-decoration: none; }
  .btn.primary { background: var(--color-primary); border-color: var(--color-primary); color: var(--text-on-primary); }
  .btn.small { padding: 0.375rem 0.75rem; font-size: 0.8125rem; }
  .state { background: var(--surface-card); border: none; border-radius: var(--radius-card); padding: 3rem 1.5rem; display: flex; flex-direction: column; align-items: center; gap: 0.75rem; text-align: center; color: var(--text-secondary);
    box-shadow: var(--shadow-card);
  }
  .state h2 { color: var(--text-heading); font-size: 1.25rem; }
  .banner { display: flex; justify-content: space-between; align-items: center; gap: 1rem; flex-wrap: wrap; background: var(--color-amber-soft); border: 1px solid var(--color-amber-border); color: var(--color-amber-text); border-radius: 12px; padding: 0.75rem 1rem; margin-bottom: 1rem; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 1rem; }
  .card { position: relative; background: var(--surface-card); border: none; border-radius: var(--radius-card); overflow: hidden; display: flex; flex-direction: column;
    box-shadow: var(--shadow-card);
  }
  .card.changed { border-color: var(--color-amber); box-shadow: 0 0 0 2px var(--color-amber-border); }
  .card.gone .cover img { filter: grayscale(0.8); opacity: 0.7; }
  .cover { position: relative; height: 160px; background: var(--surface-sunken); display: flex; align-items: center; justify-content: center; color: var(--text-subtle); }
  .cover img { width: 100%; height: 100%; object-fit: cover; }
  .ribbon { position: absolute; left: 10px; bottom: 10px; background: var(--surface-inverse); color: var(--text-on-primary); font-size: 0.75rem; font-weight: 700; padding: 4px 10px; border-radius: 20px; }
  .fav { position: absolute; top: 10px; right: 10px; }
  .body { padding: 0.875rem; display: flex; flex-direction: column; gap: 4px; text-decoration: none; color: inherit; }
  .price { color: var(--color-primary); font-size: 1.125rem; }
  .title { font-weight: 600; }
  .change { display: inline-flex; align-items: center; gap: 4px; align-self: flex-start; font-size: 0.8125rem; font-weight: 600; padding: 3px 8px; border-radius: 8px; background: var(--color-error-soft); color: var(--color-error-text); }
  .change.down { background: var(--color-success-soft); color: var(--color-success-text); }
  .change.status { background: var(--color-amber-soft); color: var(--color-amber-text); }
  .change.relisted { background: var(--color-blue-soft); color: var(--color-blue-text); }
  .saved-on { font-size: 0.75rem; color: var(--text-subtle); margin-top: 4px; }
  .searches { background: var(--surface-card); border: 1px solid var(--border); border-radius: 14px; padding: 1rem 1.125rem; margin-bottom: 1.5rem; }
  .searches-head { display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; margin-bottom: 0.5rem; }
  .searches h2 { font-size: 1.0625rem; font-weight: 700; display: flex; align-items: center; gap: 6px; }
  .search-list { list-style: none; display: flex; flex-direction: column; margin: 0; padding: 0; }
  .search-list li { display: flex; justify-content: space-between; align-items: center; gap: 0.75rem; flex-wrap: wrap; padding: 0.625rem 0; border-top: 1px solid var(--border-subtle); }
  .s-main { display: flex; flex-direction: column; min-width: 0; }
  .s-name { font-weight: 700; color: var(--text-heading); text-decoration: none; }
  .s-name:hover { color: var(--color-primary); }
  .s-actions { display: flex; align-items: center; gap: 0.875rem; font-size: 0.875rem; color: var(--text-body); }
  .s-actions label { display: inline-flex; align-items: center; gap: 4px; cursor: pointer; }
  .s-actions input { accent-color: var(--color-primary); }
  .icon { border: 1px solid var(--border); background: var(--surface-card); border-radius: 8px; width: 32px; height: 32px; display: inline-flex; align-items: center; justify-content: center; color: var(--color-error-text); cursor: pointer; }
  @media (max-width: 600px) {
    .container { padding: 0 1rem; }
    header h1 { font-size: 1.5rem; }
  }
</style>
