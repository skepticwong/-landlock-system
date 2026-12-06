<script>
  // Public seller profile (FR-7.1): who they are on LandLock, what they have
  // for sale, how quickly they answer, and what buyers said after a sale.
  import { onMount } from 'svelte';
  import { page } from '$app/stores';
  import { BadgeCheck, ShieldAlert, MessageCircle, Handshake, CalendarDays, MapPin } from 'lucide-svelte';
  import Navbar from '$lib/components/Navbar.svelte';
  import Skeleton from '$lib/components/Skeleton.svelte';
  import Stars from '$lib/components/Stars.svelte';
  import { getSeller } from '$lib/trust.js';
  import { formatPrice, mediaUrl } from '$lib/marketplace.js';

  let seller = $state(null);
  let error = $state('');
  let loading = $state(true);

  async function load(id) {
    loading = true;
    error = '';
    try {
      seller = await getSeller(id);
    } catch (err) {
      error = err.status === 404 ? 'This person has nothing on LandLock yet.' : err.message;
    } finally {
      loading = false;
    }
  }

  onMount(() => load($page.params.id));

  const since = (iso) => (iso ? new Date(iso).toLocaleDateString('en-GB', { month: 'long', year: 'numeric' }) : '');
  const day = (iso) => (iso ? new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '');
</script>

<svelte:head><title>{seller ? `${seller.name} - LandLock` : 'Seller - LandLock'}</title></svelte:head>

<Navbar userType="citizen" activeLink="/marketplace" />

<div class="page">
  <div class="wrap">
    {#if loading}
      <div class="card head"><Skeleton circle height="72px" /><div class="grow"><Skeleton width="40%" height="1.4rem" /><Skeleton width="60%" height="0.9rem" style="margin-top:10px" /></div></div>
    {:else if error}
      <div class="card empty"><p>{error}</p><a class="pbtn" href="/marketplace">Back to the marketplace</a></div>
    {:else}
      <section class="card head">
        <div class="avatar">{seller.name.charAt(0).toUpperCase()}</div>
        <div class="grow">
          <h1>{seller.name}</h1>
          <p class="badges">
            {#if seller.identity_verified}
              <span class="badge ok"><BadgeCheck size={14} /> National ID verified</span>
            {:else}
              <span class="badge"><ShieldAlert size={14} /> ID not verified yet</span>
            {/if}
            <span class="badge"><CalendarDays size={14} /> On LandLock since {since(seller.member_since)}</span>
          </p>
        </div>
      </section>

      <section class="stats">
        <div class="card stat">
          <strong>{seller.rating.average ?? '—'}</strong>
          {#if seller.rating.count}<Stars value={seller.rating.average} />{/if}
          <span>{seller.rating.count ? `${seller.rating.count} rating${seller.rating.count === 1 ? '' : 's'}` : 'No ratings yet'}</span>
        </div>
        <div class="card stat">
          <strong><Handshake size={20} /> {seller.sales_completed}</strong>
          <span>{seller.sales_completed === 1 ? 'sale' : 'sales'} completed on LandLock</span>
        </div>
        <div class="card stat">
          <strong><MessageCircle size={20} /> {seller.response_rate === null ? '—' : `${seller.response_rate}%`}</strong>
          <span>{seller.response_rate === null ? 'Too few enquiries to say' : 'of enquiries answered'}</span>
        </div>
      </section>

      <section>
        <h2>For sale and lease ({seller.listings.length})</h2>
        {#if seller.listings.length}
          <div class="grid">
            {#each seller.listings as l (l.listing_id)}
              <a class="card listing" href={`/plots/${l.plot_id}`}>
                {#if l.cover}<img src={mediaUrl(l.cover)} alt="" />{:else}<span class="ph"><MapPin size={22} /></span>{/if}
                <span class="body">
                  <span class="type">{l.listing_type === 'sale' ? 'For sale' : 'For lease'}</span>
                  <strong>{l.title}</strong>
                  <small>{l.location}{l.area_m2 ? ` · ${l.area_m2.toLocaleString()} m²` : ''}</small>
                  <b>{formatPrice(l.asking_price)}{l.listing_type === 'lease' ? ' / month' : ''}</b>
                </span>
              </a>
            {/each}
          </div>
        {:else}
          <p class="muted">Nothing listed right now.</p>
        {/if}
      </section>

      <section>
        <h2>What buyers said</h2>
        {#if seller.reviews.length}
          <div class="card reviews">
            {#each seller.reviews as r, i (i)}
              <div class="review">
                <div class="rtop"><Stars value={r.rating} /> <span>{r.buyer} · {day(r.created_at)}</span></div>
                {#if r.text}<p>{r.text}</p>{/if}
              </div>
            {/each}
          </div>
        {:else}
          <p class="muted">Buyers can rate a seller once a sale through LandLock is completed. No ratings yet.</p>
        {/if}
      </section>
    {/if}
  </div>
</div>

<style>
  :global(body:has(.page)) { background: var(--surface-canvas); }
  .page { min-height: 100vh; background: var(--surface-canvas); color: var(--text-primary); }
  .wrap { max-width: 980px; margin: 0 auto; padding: 1.5rem 1.5rem 5rem; display: flex; flex-direction: column; gap: 1.25rem; }
  .card { background: var(--surface-card); border-radius: var(--radius-card); box-shadow: var(--shadow-card); padding: 1.25rem; min-width: 0; }
  .head { display: flex; align-items: center; gap: 1rem; }
  .grow { flex: 1; min-width: 0; }
  .avatar { width: 72px; height: 72px; border-radius: 50%; background: var(--color-primary); color: var(--text-on-primary); display: flex; align-items: center; justify-content: center; font-size: 1.8rem; font-weight: 800; flex-shrink: 0; }
  h1 { margin: 0; font-size: 1.6rem; font-weight: 800; color: var(--text-heading); overflow-wrap: anywhere; }
  h2 { margin: 0 0 0.75rem; font-size: 1.1rem; color: var(--text-heading); }
  .badges { display: flex; flex-wrap: wrap; gap: 0.4rem; margin: 0.5rem 0 0; }
  .badge { display: inline-flex; align-items: center; gap: 5px; padding: 0.25rem 0.65rem; border-radius: 999px; background: var(--surface-sunken); color: var(--text-body); font-size: 0.8rem; font-weight: 600; }
  .badge.ok { background: var(--color-success-soft); color: var(--color-success-text); }
  .stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1rem; }
  .stat { display: flex; flex-direction: column; gap: 4px; }
  .stat strong { display: flex; align-items: center; gap: 6px; font-size: 1.6rem; font-weight: 800; color: var(--text-heading); }
  .stat span { color: var(--text-muted); font-size: 0.85rem; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(280px, 100%), 1fr)); gap: 1rem; }
  .listing { display: flex; flex-direction: column; padding: 0; overflow: hidden; text-decoration: none; color: var(--text-body); }
  .listing img, .listing .ph { width: 100%; height: 160px; object-fit: cover; background: var(--surface-sunken); display: flex; align-items: center; justify-content: center; color: var(--text-muted); }
  .listing .body { display: flex; flex-direction: column; gap: 3px; padding: 0.9rem 1rem 1rem; }
  .listing .type { font-size: 0.72rem; font-weight: 700; color: var(--color-success-text); text-transform: uppercase; letter-spacing: 0.04em; }
  .listing strong { color: var(--text-heading); }
  .listing small { color: var(--text-muted); }
  .listing b { color: var(--color-primary); font-size: 1.1rem; margin-top: 4px; }
  .listing:hover { outline: 2px solid var(--color-primary-soft); }
  .reviews { display: flex; flex-direction: column; padding: 0.25rem 1.25rem; }
  .review { padding: 0.9rem 0; border-top: 1px solid var(--border-subtle); }
  .review:first-child { border-top: none; }
  .rtop { display: flex; align-items: center; gap: 0.6rem; font-size: 0.82rem; color: var(--text-muted); }
  .review p { margin: 0.35rem 0 0; color: var(--text-body); }
  .muted { color: var(--text-muted); margin: 0; }
  .empty { text-align: center; }
  .pbtn { display: inline-flex; padding: 0.6rem 1.1rem; border-radius: 999px; background: var(--color-primary); color: var(--text-on-primary); text-decoration: none; font-weight: 600; }
  @media (max-width: 640px) {
    .wrap { padding: 1rem 1rem 6rem; }
    .stats { grid-template-columns: 1fr; }
    .stat { flex-direction: row; align-items: center; flex-wrap: wrap; gap: 0.5rem; }
    .stat strong { font-size: 1.3rem; }
  }
</style>
